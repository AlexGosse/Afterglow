/*
	Wii Menu with GameCube controller support.

	Reads the original Wii Menu from internal memory, adds the GameCube add-on to
	the copy in RAM, and starts it. Internal memory is only ever opened for
	reading. The only file written is the report on the SD card.

	Add-on: github.com/Zeldocto/gc-wiimenu-cursor. Start-up steps and loader based
	on Priiloader, Copyright (C) DacoTaco. GNU GPL version 2.
*/
#include <gccore.h>
#include <ogc/machine/processor.h>
#include <fat.h>
#include <sdcard/wiisd_io.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/stat.h>
#include "IOS.hpp"
#include "sha1.h"
#include "patches_gen.h"
#include "loader_bin.h"

extern "C" {
	s32 __STM_Close(void);
	void __IPC_Reinitialize(void);
	s32 __IOS_ShutdownSubsystems(void);
}

#define DIR_TITLE "/title/00000001/00000002/content/"
#define APP_DIR "sd:/apps/wiimenu-gc"
#define MENU_TITLE 0x0000000100000002ULL

typedef void (*loader_t)(void *binary, void *patches, u32 count, u8 type);

static char report[4096];
static int rlen;

static void say(const char *f, ...)
{
	va_list a;
	va_start(a, f);
	int n = vsnprintf(report + rlen, sizeof(report) - rlen, f, a);
	va_end(a);
	if (n > 0) {
		printf("%s", report + rlen);
		rlen += n;
		if (rlen > (int)sizeof(report) - 1) rlen = sizeof(report) - 1;
	}
}

static bool have_sd;

static void save_report(void)
{
	if (!have_sd) return;
	mkdir(APP_DIR, 0777);
	FILE *f = fopen(APP_DIR "/report.txt", "wb");
	if (!f) return;
	fwrite(report, 1, rlen, f);
	fclose(f);
}

/* All big buffers live in MEM2, clear of where the Wii Menu is placed. */
static void *mem2(u32 size)
{
	u32 lo = ((u32)SYS_GetArena2Lo() + 31) & ~31;
	u32 end = lo + ((size + 63) & ~31);
	if (end > (u32)SYS_GetArena2Hi()) return NULL;
	SYS_SetArena2Lo((void *)end);
	return (void *)lo;
}

static u8 *read_nand(const char *path, u32 *size)
{
	static char name[64] ATTRIBUTE_ALIGN(32);
	static fstats st ATTRIBUTE_ALIGN(32);
	strcpy(name, path);
	s32 fd = ISFS_Open(name, ISFS_OPEN_READ);
	if (fd < 0) { *size = fd; return NULL; }
	u8 *buf = NULL;
	s32 r = ISFS_GetFileStats(fd, &st);
	if (r >= 0 && st.file_length) {
		buf = (u8 *)mem2(st.file_length);
		if (buf) {
			r = ISFS_Read(fd, buf, st.file_length);
			if (r != (s32)st.file_length) buf = NULL;
		}
	}
	ISFS_Close(fd);
	*size = buf ? st.file_length : (u32)r;
	return buf;
}

static bool nand_exists(const char *path)
{
	static char name[64] ATTRIBUTE_ALIGN(32);
	strcpy(name, path);
	s32 fd = ISFS_Open(name, ISFS_OPEN_READ);
	if (fd < 0) return false;
	ISFS_Close(fd);
	return true;
}

static bool pressed_continue(void)
{
	for (;;) {
		VIDEO_WaitVSync();
		PAD_ScanPads();
		u32 d = 0;
		for (int i = 0; i < 4; i++) d |= PAD_ButtonsDown(i);
		if ((d & PAD_BUTTON_A) || SYS_ResetButtonDown()) return true;
		if (d & PAD_BUTTON_B) return false;
	}
}

static void normal_menu(void)
{
	save_report();
	printf("\n  A or RESET: open the Wii Menu without it.   B: go back.\n");
	if (pressed_continue())
		SYS_ResetSystem(SYS_RETURNTOMENU, 0, 0);
	exit(0);
}

static void screen(void)
{
	VIDEO_Init();
	PAD_Init();
	GXRModeObj *m = VIDEO_GetPreferredMode(NULL);
	void *fb = MEM_K0_TO_K1(SYS_AllocateFramebuffer(m));
	console_init(fb, 20, 20, m->fbWidth, m->xfbHeight, m->fbWidth * VI_DISPLAY_PIX_SZ);
	VIDEO_Configure(m);
	VIDEO_SetNextFramebuffer(fb);
	VIDEO_SetBlack(false);
	VIDEO_Flush();
	VIDEO_WaitVSync();
	if (m->viTVMode & VI_NON_INTERLACE) VIDEO_WaitVSync();
	printf("\n\n  Wii Menu + GameCube controller\n\n");
}

#ifdef EMULATOR
__asm__(".section .stub,\"ax\"\n lis 3,0\n ori 3,3,0x4000\n mtctr 3\n bctr\n .text");
#endif

int main(void)
{
	char path[64];
	u32 tmd_size, tik_size, cert_size, dol_size;

	screen();
	have_sd = fatMountSimple("sd", &__io_wiisd);
	/* The first start only shows what was found; later starts go straight in. */
	bool first = true;
	if (have_sd) {
		FILE *f = fopen(APP_DIR "/ready.txt", "rb");
		if (f) { first = false; fclose(f); }
	}

	if (read32(0x0d800064) != 0xFFFFFFFF) {
		say("  Stopped: started without full hardware access.\n"
		    "  Start it from the Homebrew Channel.\n");
		normal_menu();
	}
	s8 np = PatchIOS({ NandAccessPatcher });
	say("  Running on IOS%d, read access: %d\n", (int)IOS_GetVersion(), np);
	s32 r = ISFS_Initialize();
	if (r < 0) { say("  Stopped: internal memory not readable (%d)\n", r); normal_menu(); }

	u8 *stmd = read_nand(DIR_TITLE "title.tmd", &tmd_size);
	u8 *stik = read_nand("/ticket/00000001/00000002.tik", &tik_size);
	u8 *cert = read_nand("/sys/cert.sys", &cert_size);
	if (!stmd || !stik || !cert) {
		say("  Stopped: could not read the menu's files (%d %d %d)\n",
		    (int)tmd_size, (int)tik_size, (int)cert_size);
		normal_menu();
	}
	tmd *t = (tmd *)SIGNATURE_PAYLOAD((signed_blob *)stmd);
	u8 ios = (u8)t->sys_version;
	if (t->boot_index >= t->num_contents) { say("  Stopped: odd menu record\n"); normal_menu(); }
	u32 cid = t->contents[t->boot_index].cid;
	say("  Wii Menu version number: %d, uses IOS%d\n", t->title_version, ios);

	/* Priiloader keeps the original menu under a name starting with 1 */
	snprintf(path, sizeof(path), DIR_TITLE "%08x.app", (unsigned)(0x10000000 | cid));
	bool prii = nand_exists(path);
	if (!prii) snprintf(path, sizeof(path), DIR_TITLE "%08x.app", (unsigned)cid);
	say("  Priiloader installed: %s\n", prii ? "yes" : "no");
	u8 *dol = read_nand(path, &dol_size);
	if (!dol) { say("  Stopped: could not read the menu (%d)\n", (int)dol_size); normal_menu(); }

	u8 h[20];
	calc_sha1(dol, dol_size, h);
	say("  Menu fingerprint: ");
	for (int i = 0; i < 20; i++) say("%02x", h[i]);
	say("\n");

	int pick = -1, bad = 0;
	for (u32 i = 0; i < sizeof(menus) / sizeof(menus[0]); i++)
		if (!memcmp(h, menus[i].sha1, 20)) pick = i;
	if (pick >= 0) {
		say("  Match: original menu 4.3%s\n", menus[pick].version == 512 ? "J" :
		    menus[pick].version == 513 ? "U" : "E");
	} else {
		/* an altered 4.3U is fine if every part the add-on relies on is untouched */
		const u32 n = sizeof(parts_513) / sizeof(parts_513[0]);
		for (u32 i = 0; i < n; i++) {
			if (parts_513[i].offset + parts_513[i].size > dol_size) { bad++; continue; }
			calc_sha1(dol + parts_513[i].offset, parts_513[i].size, h);
			if (memcmp(h, parts_513[i].sha1, 20)) bad++;
		}
		say("  Altered menu: %d of %d needed parts match 4.3U\n", (int)n - bad, (int)n);
		if (!bad)
			for (u32 i = 0; i < sizeof(menus) / sizeof(menus[0]); i++)
				if (menus[i].version == 513) pick = i;
	}
	if (pick < 0) {
		say("  Not supported: this menu isn't one the add-on was made for.\n");
		normal_menu();
	}

	u8 *patches = (u8 *)mem2(menus[pick].size);
	u8 *ldr = (u8 *)mem2(loader_bin_size);
	if (!patches || !ldr) { say("  Stopped: out of memory\n"); normal_menu(); }
	memcpy(patches, menus[pick].patches, menus[pick].size);
	u32 count = 0;
	for (u32 p = 0; p < menus[pick].size; count++)
		p += 8 + *(u32 *)(patches + p + 4);
	memcpy(ldr, loader_bin, loader_bin_size);
	DCFlushRange(dol, dol_size);
	DCFlushRange(patches, menus[pick].size);
	DCFlushRange(ldr, loader_bin_size);
	ICInvalidateRange(ldr, loader_bin_size);

	if (first) {
		say("  Ready.\n");
		save_report();
		printf("\n  Turn Wii Remotes off, then press A (or RESET) to start.  B: go back.\n");
		if (!pressed_continue()) exit(0);
	}
	say("  Starting the menu...\n");
	save_report();
	ISFS_Deinitialize();
	if (have_sd) fatUnmount("sd:/");

	/* the menu's own IOS, keeping hardware access so it can be told who is asking */
#ifdef EMULATOR	/* test build: an emulator has no real IOS code to patch */
	bool ok = true;	/* it starts as the menu's title, so it already has the identity */
#else
	r = ReloadIOS(ios, 1);
	bool ok = r == ios && read32(0x0d800064) == 0xFFFFFFFF;
#endif
	s8 ip = 0;
	s32 id = -1;
#ifdef EMULATOR
	id = 0;
#else
	if (ok) {
		ip = PatchIOS({ FakeSignPatch, FakeSignOldPatch, EsIdentifyPatch });
		static u32 key ATTRIBUTE_ALIGN(32);
		id = ES_Identify((signed_blob *)cert, cert_size, (signed_blob *)stmd,
			SIGNED_TMD_SIZE((signed_blob *)stmd), (signed_blob *)stik, STD_SIGNED_TIK_SIZE, &key);
	}
#endif
	if (!ok || id < 0) {
		have_sd = fatMountSimple("sd", &__io_wiisd);
		say("  Stopped before starting: IOS %d, patches %d, identify %d\n", (int)r, ip, (int)id);
		normal_menu();
	}
	if (first) {
		have_sd = fatMountSimple("sd", &__io_wiisd);
		if (have_sd) {
			FILE *f = fopen(APP_DIR "/ready.txt", "wb");
			if (f) { fputs("Delete this file to see the details screen again.\n", f); fclose(f); }
			fatUnmount("sd:/");
		}
	}

	VIDEO_SetBlack(true);
	VIDEO_Flush();
	VIDEO_WaitVSync();
	__STM_Close();
	__IPC_Reinitialize();
	__IOS_ShutdownSubsystems();
	IRQ_Disable();
	__asm__ volatile("isync");
	((loader_t)ldr)(dol, patches, count, 1 /* the Wii Menu */);
	for (;;) ;
}
