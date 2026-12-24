/*
	Games power-on screen for the Wii. Runs under BootMii's "mini", either from
	the BootMii SD browser or as /bootmii/ppcboot.elf.

	Based on gumboot, ppcskel and mini, Copyright (C) 2008-2017 Haxx Enterprises,
	Andre Heider, Hector Martin, Sven Peter, John Kelley, bLAStY and neagix.
	Licensed under the GNU GPL, version 2; see COPYING.

	It never writes to the SD card or to the Wii's internal memory.
*/
#include "powerpc.h"
#include "string.h"
#include "ipc.h"
#include "mini_ipc.h"
#include "gecko.h"
#include "video_low.h"
#include "fatfs/ff.h"
#include "ui.h"
#include "menu_logic.h"

#define ORIGINAL_MENU "0:/bootmii/ppcorig.elf"
#define SETTINGS_FILE "0:/bootmii/games.cfg"

/* 0 = detect the first FAT partition automatically */
PARTITION VolToPart[FF_VOLUMES] = { {0, 0}, {0, 2}, {0, 3}, {0, 4} };

u8 ui_fb[640 * 480 * 2] __attribute__((aligned(32)));
static u8 cfg[512] __attribute__((aligned(64)));
static FATFS fatfs;

/* Low half of each channel's title ID. WiiFlow is "DWFA"; the Homebrew Channel's
   ID depends on its version, so games.cfg can override both. */
static u32 hbc_title = 0x4c554c5a;
static u32 games_title = 0x44574641;

static int autostart;	/* seconds until Games starts by itself; 0 = wait */

void ui_flush(int y, int h) { sync_after_write(ui_fb + y * 1280, h * 1280); }
void ui_vsync(void) { VIDEO_WaitVSync(); }

#define PADREG(x) (0xCD006400 + (x) * 4)

static void input_init(void)
{
	int c;
	for (c = 0; c < 4; c++)
		write32(PADREG(3 * c), 0x00400300);
	write32(PADREG(12), 0x000701f0);	/* poll all four ports */
	write32(PADREG(14), 0x80000000);

	/* let this side read the POWER button, and drop any old press */
	mask32(0x0d8000fc, 0, 0x41);
	mask32(0x0d80003c, 1 << 10, 0);
	mask32(0x0d800034, 0, 1 << 10);
	mask32(0x0d8000d4, 0, 0x41);
	mask32(0x0d8000cc, 0, 0x41);
	write32(0x0d8000f0, 0x41);
	write32(0x0d800030, 1 << 10);
}

static u32 input_held(void)
{
	u32 held = 0;
	int c;
	for (c = 0; c < 4; c++) {
		u32 data = read32(PADREG(3 * c + 1));
		(void)read32(PADREG(3 * c + 2));
		held |= pad_to_keys(data);
	}
	if (!((read32(0x0c003000) >> 16) & 1))
		held |= KEY_SELECT;		/* RESET */
	if (read32(0x0d8000c8) & 1)
		held |= KEY_CYCLE;		/* POWER */
	return held;
}

static int mount_sd(void) { return f_mount(&fatfs, "0:", 1) == FR_OK; }

static void read_settings(void)
{
	FIL fd;
	UINT got = 0;
	if (f_open(&fd, SETTINGS_FILE, FA_READ) != FR_OK)
		return;
	if (f_read(&fd, cfg, sizeof(cfg) - 1, &got) == FR_OK) {
		cfg[got] = 0;
		parse_title((char *)cfg, "homebrew=", &hbc_title);
		parse_title((char *)cfg, "games=", &games_title);
		autostart = parse_autostart((char *)cfg);
	}
	f_close(&fd);
}

/* Loads the untouched BootMii screen into MEM2, clear of where it will run. */
static int open_original(void)
{
	u8 *buf = (u8 *)0x91000000;
	const u32 max = 0x01000000;
	FIL fd;
	UINT got = 0;
	u32 size;

	if (!mount_sd())
		return CAP_NO_SD;
	if (f_open(&fd, ORIGINAL_MENU, FA_READ) != FR_OK)
		return CAP_NO_ORIGINAL;
	size = f_size(&fd);
	if (size < 52 || size > max || f_read(&fd, buf, size, &got) != FR_OK
			|| got != size || memcmp(buf, "\x7f" "ELF\x01\x02\x01", 7)) {
		f_close(&fd);
		return CAP_FAILED;
	}
	f_close(&fd);
	ipc_powerpc_boot(buf, size);	/* only returns on failure */
	return CAP_FAILED;
}

static int start(int choice)
{
	u32 hi = 0x00010001, lo;
	switch (choice) {
	case 0: lo = games_title; break;
	case 1: hi = 1; lo = 2; break;		/* Wii Menu, which also plays discs */
	case 2: lo = hbc_title; break;
	default: return open_original();
	}
	/* mini answers first, then restarts the console into the title */
	if (boot2_run(hi, lo) == 0xffffffff)
		return CAP_FAILED;
	sleep(15);
	return CAP_FAILED;
}

int main(void)
{
	int sel = 0, below = 1;
	u32 prev;
	u64 began;
	int step = 0;

	exception_init();
	write16(0x0c00500a, (read16(0x0c00500a) & ~0x01f8) | 0x0010);
	write16(0x0c005036, 0);
	write32(0x0c003004, 0);
	ipc_initialize();
	ipc_slowping();
	gecko_init();

	if (mount_sd())
		read_settings();

	/* on the way to Games only a small loading circle shows; any button opens the full screen */
	if (autostart)
		ui_black();
	else
		ui_draw_all(0);
	VIDEO_Init(VIDEO_640X480_NTSCi_YUV16);
	VIDEO_SetFrameBuffer(ui_fb);
	VISetupEncoder();

	input_init();
	usleep(100000);
	prev = input_held();	/* ignore anything already held at power-on */
	began = mftb_usec();

	for (;;) {
		u32 held, pressed;
		int next, go;
		usleep(10000);
		held = input_held();
		pressed = held & ~prev;
		prev = held;
		next = move_choice(sel, pressed, below);
		go = (pressed & KEY_SELECT) && next == sel;
		if (autostart) {
			u64 passed = mftb_usec() - began;
			if (passed >= (u64)step * 100000)
				ui_circle(step++);
			if (pressed) {
				autostart = 0;
				ui_draw_all(sel);
				continue;
			} else if (passed >= (u64)autostart * 1000000) {
				autostart = 0;
				go = 2;
			}
		}
		if (next != sel) {
			ui_change(sel, next);
			sel = next;
			if (sel)
				below = sel;
		} else if (go) {
			int failed;
			if (go == 1)
				ui_fade_out();
			failed = start(sel);
			ui_draw_all(sel);
			ui_caption(failed);
			prev = input_held();
		}
	}
	return 0;
}
