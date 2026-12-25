/* Wi-Fi page for the Wii menu. GPL v2 or later; the app start code follows WiiFlow's homebrew.cpp. */
#include <gccore.h>
#include <ogcsys.h>
#include <wiiuse/wpad.h>
#include <network.h>
#include <fat.h>
#include <sdcard/wiisd_io.h>
#include <malloc.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <errno.h>
#include <sys/stat.h>
#include <ogc/machine/processor.h>
#include "ui.h"
#include "ini.h"
#include "net.h"
#include "look.h"
#include "netup.h"
#include "sound.h"

#define FTP_DIR "sd:/menu_apps/Wi-Fi/ftp/"
#define BOOTER  "sd:/apps/wiiflow/bins/app_booter.bin"
#define CFG     "sd:/wiiflow/settings/gameconfig2.ini"
#define NETFILE "/shared2/sys/net/02/config.dat"
#define NETCOPY "sd:/menu_apps/Wi-Fi/network-settings"
#define EXEC_ADDR   ((u8*)0x92000000)
#define BOOT_ADDR   ((u8*)0x93300000)
#define ARGS_ADDR   ((struct __argv*)0x93300800)

extern void __exception_closeall(void);
static GXRModeObj *mode;
static void *xfb[2];
static View view;
static const char *const online_games[2] = {"RMCE01", "RSBE01"};

static void present(void)
{
	ui_draw(&view);
	look_layer();
	look_frame(1, 1, view.pointer, view.px, view.py);
}

static void note(const char *s, int bad)
{
	snprintf(view.note, sizeof view.note, "%s", s);
	view.note_bad = bad;
	if (bad) sound_play(SOUND_ERROR);
}

/* ---- network, on its own thread so the page never freezes ---- */
static lwp_t net_thread = LWP_THREAD_NULL;
static volatile int net_state, test_state; /* 0 working, 1 ok, 2 failed */
static volatile int job;                   /* 1 connect, 2 test */
static char ip[16], gw[16];

static int do_test(void)
{
	struct hostent *he = net_gethostbyname("example.com");
	struct sockaddr_in to;
	s32 s, r;
	if (!he || !he->h_addr_list[0]) return 0;
	memset(&to, 0, sizeof to);
	to.sin_family = AF_INET;
	to.sin_port = htons(80);
	memcpy(&to.sin_addr, he->h_addr_list[0], 4);
	s = net_socket(AF_INET, SOCK_STREAM, IPPROTO_IP);
	if (s < 0) return 0;
	r = net_connect(s, (struct sockaddr *)&to, sizeof to);
	net_close(s);
	return r >= 0;
}

/* ---- networks in range ---- */
static u8 scan_buf[4096] ATTRIBUTE_ALIGN(32);
static Net nets[MAX_NETS];
static int net_count;
static volatile int scan_state;            /* 1 done, 2 failed */
static volatile int away;                  /* the selected network was not heard */
static u8 config[CONFIG_SIZE] ATTRIBUTE_ALIGN(32), before[CONFIG_SIZE] ATTRIBUTE_ALIGN(32), check[CONFIG_SIZE + 32] ATTRIBUTE_ALIGN(32);
static int config_ok;

static int read_config(u8 *to)
{
	static char path[] ATTRIBUTE_ALIGN(32) = NETFILE;
	s32 fd = ISFS_Open(path, ISFS_OPEN_READ), r;
	if (fd < 0) return 0;
	r = ISFS_Read(fd, check, CONFIG_SIZE + 32);
	ISFS_Close(fd);
	if (r != CONFIG_SIZE || !cfg_valid(check)) return 0;
	memcpy(to, check, CONFIG_SIZE);
	return 1;
}

/* only overwrites the file that is there, and reads it back */
static int write_config(u8 *from)
{
	static char path[] ATTRIBUTE_ALIGN(32) = NETFILE;
	static u8 back[CONFIG_SIZE];
	s32 fd = ISFS_Open(path, ISFS_OPEN_WRITE), r, c;
	if (fd < 0) return 0;
	r = ISFS_Write(fd, from, CONFIG_SIZE);
	c = ISFS_Close(fd);
	return r == CONFIG_SIZE && c >= 0 && read_config(back) && !memcmp(back, from, CONFIG_SIZE);
}

/* The radio belongs to one program at a time; the driver hands out a number for it, which gives it back.
   The driver's calls follow libogc's wd.c by B. Abdelali (zlib licence). */
static ioctlv vec[2] ATTRIBUTE_ALIGN(32);
static u8 lock_buf[32] ATTRIBUTE_ALIGN(32), number[32] ATTRIBUTE_ALIGN(32), reply[32] ATTRIBUTE_ALIGN(32), params[0x60] ATTRIBUTE_ALIGN(32);
static char ncd[] ATTRIBUTE_ALIGN(32) = "/dev/net/ncd/manage", wd[] ATTRIBUTE_ALIGN(32) = "/dev/net/wd/command";

static int radio_take(void)
{
	s32 fd = IOS_Open(ncd, 0), r;
	if (fd < 0) return 0;
	memset(lock_buf, 0, 32);
	vec[0].data = lock_buf; vec[0].len = 32;
	r = IOS_Ioctlv(fd, 1, 0, 1, vec);
	IOS_Close(fd);
	return r >= 0 && *(s32 *)lock_buf >= 0;
}
static int radio_give(const u8 *n)
{
	s32 fd = IOS_Open(ncd, 0), r;
	if (fd < 0) return 0;
	memset(number, 0, 32);
	memcpy(number, n, 4);
	vec[0].data = number; vec[0].len = 4;
	vec[1].data = reply; vec[1].len = 32;
	r = IOS_Ioctlv(fd, 2, 1, 1, vec);
	IOS_Close(fd);
	return r >= 0 && *(s32 *)reply >= 0;
}

static int do_scan(void)
{
	int i, ok = 0;
	s32 fd;
	for (i = 0; !radio_take(); i++) {
		if (i == 10) return 0;
		usleep(300000);
	}
	fd = IOS_Open(wd, 0x10003);
	if (fd >= 0) {
		static Net found[MAX_NETS];
		int n = 0, k;
		for (k = 0; k < 2 && !n; k++) { /* a second round if nothing was heard */
			memset(scan_buf, 0, sizeof scan_buf);
			memset(params, 0, sizeof params);
			params[0] = 0xFF; params[1] = 0xFE;  /* all channels */
			params[3] = 110;                     /* milliseconds each; access points call out about every 102 */
			memset(params + 4, 0xFF, 6);
			vec[0].data = params; vec[0].len = 0x4E;
			vec[1].data = scan_buf; vec[1].len = sizeof scan_buf;
			if (IOS_Ioctlv(fd, 0x100A, 1, 1, vec) >= 0) { ok = 1; n = net_parse(scan_buf, sizeof scan_buf, found, MAX_NETS); }
		}
		memcpy(nets, found, sizeof nets);
		net_count = n;
		IOS_Close(fd);
	}
	if (!radio_give(lock_buf + 4)) radio_give(lock_buf);
	return ok;
}

static void mark_saved(void)
{
	int i;
	for (i = 0; i < net_count; i++) nets[i].slot = config_ok ? cfg_find(config, nets[i].name, nets[i].len) : -1;
}

/* waiting for a network that isn't here takes very long, so listen first; one with a hidden name still gets its try */
static int not_here(void)
{
	int i, sel = config_ok ? cfg_selected(config) : -1;
	const u8 *c = config + 8 + sel * 0x91C;
	if (sel < 0 || (c[0] & 1) || scan_state != 1 || !net_count) return 0;
	for (i = 0; i < net_count; i++) if (nets[i].slot == sel) return 0;
	return 1;
}

static void *net_main(void *arg)
{
	(void)arg;
	if (job == 3 || job == 4) {
		scan_state = do_scan() ? 1 : 2;
		mark_saved();
		away = job == 3 ? not_here() : 0;
		if (job == 3) net_state = 2;
	}
	if (job == 1 || (job == 3 && !away)) {
		char mask[16] = "";
		net_state = 0;
		away = 0;
		net_state = net_up(ip, mask, gw) >= 0 ? 1 : 2;
	} else if (job == 2)
		test_state = do_test() ? 1 : 2;
	job = 0;
	return NULL;
}

static void start_job(int what)
{
	if (job) return;
	if (net_thread != LWP_THREAD_NULL) LWP_JoinThread(net_thread, NULL);
	job = what;
	if (LWP_CreateThread(&net_thread, net_main, NULL, NULL, 32 * 1024, 50) < 0) {
		net_thread = LWP_THREAD_NULL;
		if (what == 1) net_state = 2; else test_state = 2;
		job = 0;
	}
}

static void show_state(void)
{
	if (view.page != PAGE_MAIN) return; /* the keyboard uses the same line */
	view.state = net_state;
	if (net_state == 1) {
		strcpy(view.status, "Connected");
		snprintf(view.detail, sizeof view.detail, "This Wii: %s     Router: %s", ip, gw);
	} else if (net_state == 2) {
		strcpy(view.status, "Not connected");
		strcpy(view.detail, away ? "Your saved network isn't in range. Choose Set up Wi-Fi." : "Choose Set up Wi-Fi, or test the connection again.");
	} else {
		strcpy(view.status, "Connecting...");
		strcpy(view.detail, "This can take a few seconds.");
	}
}

/* ---- files ---- */
static u8 *read_file(const char *path, u32 *size)
{
	FILE *f = fopen(path, "rb");
	long n;
	u8 *d;
	if (!f) return NULL;
	fseek(f, 0, SEEK_END); n = ftell(f); rewind(f);
	d = n >= 0 && n < 8 * 1024 * 1024 ? memalign(32, n + 32) : NULL;
	if (d && fread(d, 1, n, f) != (size_t)n) { free(d); d = NULL; }
	fclose(f);
	if (d) { d[n] = 0; *size = n; }
	return d;
}

static void read_online(void)
{
	u32 n;
	struct stat st;
	char *t;
	int i;
	if (stat(CFG, &st) != 0) { view.online = 0; return; }
	t = (char *)read_file(CFG, &n);
	view.online = t ? 1 : -1;
	for (i = 0; t && i < 2; i++)
		if (ini_get(t, online_games[i], "private_server") != 2) view.online = 0;
	free(t);
}

static int write_checked(const char *path, const char *text)
{
	size_t n = strlen(text);
	u32 got = 0;
	u8 *back;
	int ok;
	FILE *f = fopen(path, "wb");
	if (!f) return 0;
	ok = fwrite(text, 1, n, f) == n;
	if (fclose(f) != 0) ok = 0;
	if (!ok) return 0;
	back = read_file(path, &got);
	ok = back && got == n && memcmp(back, text, n) == 0;
	free(back);
	return ok;
}

static void toggle_online(void)
{
	u32 n = 0;
	struct stat st;
	int i, on = view.online != 1, exists = stat(CFG, &st) == 0, ok;
	char *old = exists ? (char *)read_file(CFG, &n) : strdup(""), *t;
	if (!old) { note("The game settings could not be read.", 1); return; }
	t = strdup(old);
	for (i = 0; t && i < 2; i++) {
		char *u = ini_set(t, online_games[i], "private_server", on ? 2 : 0);
		free(t);
		t = u;
	}
	/* keep the old file as a backup, and only replace it once that is verified */
	ok = t && (!exists || write_checked(CFG ".bak", old));
	if (ok && !write_checked(CFG, t)) {
		write_checked(CFG, old);
		ok = 0;
	}
	free(old); free(t);
	if (ok) { view.online = on; note(on ? "Online play is on for both games." : "Online play is off for both games.", 0); }
	else note("That could not be saved, so nothing was changed.", 1);
}

static void leave_page(void)
{
	look_stop();
	WPAD_Shutdown();
	if (net_thread != LWP_THREAD_NULL) LWP_JoinThread(net_thread, NULL);
	net_deinit();
	fatUnmount("sd:");
}

static void back_to_games(void)
{
	note("Going back to your games...", 0);
	present();
	leave_page();
	WII_Initialize();
	WII_LaunchTitle(0x0001000144574641ULL); /* the WiiFlow channel; returns only if missing */
	exit(0);
}

static void share_files(void)
{
	u32 app_n = 0, boot_n = 0, pw_n = 0, pos = 0;
	u8 *app, *boot;
	char *pw, *cmd;
	struct __argv *args = ARGS_ADDR;
	void (*entry)(void) = (void (*)(void))BOOT_ADDR;
	u32 level;

	app = read_file(FTP_DIR "boot.dol", &app_n);
	boot = read_file(BOOTER, &boot_n);
	pw = (char *)read_file(FTP_DIR "password.txt", &pw_n);
	if (pw) pw[strcspn(pw, "\r\n")] = 0;
	/* never share the card without a password */
	if (!app || !boot || !pw || !pw[0] || boot_n > 0x800 || app_n > 0x1000000) {
		note("File sharing is not set up on the SD card.", 1);
		free(app); free(boot); free(pw);
		return;
	}
	note("Starting file sharing...", 0);
	present();
	leave_page();

	memcpy(EXEC_ADDR, app, app_n);
	DCFlushRange(EXEC_ADDR, app_n);
	cmd = (char *)ARGS_ADDR + sizeof(struct __argv);
	memset(args, 0, sizeof *args);
	args->argvMagic = ARGV_MAGIC;
	args->commandLine = cmd;
	strcpy(cmd, FTP_DIR "boot.dol"); pos = strlen(cmd) + 1;
	strcpy(cmd + pos, pw); pos += strlen(pw) + 1;
	cmd[pos] = 0;
	args->length = pos + 1;
	args->argc = 2;
	DCFlushRange(args, sizeof *args + pos + 1);
	memcpy(BOOT_ADDR, boot, boot_n);
	DCFlushRange(BOOT_ADDR, boot_n);
	ICInvalidateRange(BOOT_ADDR, boot_n);
	SYS_ResetSystem(SYS_SHUTDOWN, 0, 0);
	_CPU_ISR_Disable(level);
	__exception_closeall();
	entry();
	_CPU_ISR_Restore(level);
}

/* a fresh start of the system software: it lets go of the radio and reads the network settings again */
static void restart_ios(void)
{
	sound_wait();
	if (net_thread != LWP_THREAD_NULL) { LWP_JoinThread(net_thread, NULL); net_thread = LWP_THREAD_NULL; }
	net_deinit();
	ISFS_Deinitialize();
	fatUnmount("sd:");
	__io_wiisd.shutdown();
	WPAD_Shutdown();
	IOS_ReloadIOS(IOS_GetVersion());
	WPAD_Init();
	WPAD_SetDataFormat(WPAD_CHAN_ALL, WPAD_FMT_BTNS_ACC_IR);
	WPAD_SetVRes(WPAD_CHAN_ALL, W, H);
	fatMountSimple("sd", &__io_wiisd);
	ISFS_Initialize();
}

/* ---- the parental lock covers the Wii's own network settings, so it covers these too ---- */
static int pin_needed(void)
{
	u8 b[0x4A];
	return CONF_Get("IPL.PC", b, sizeof b) >= 0 && (b[0] & 0x80);
}
static int pin_right(const char *t)
{
	u8 b[0x4A];
	return CONF_Get("IPL.PC", b, sizeof b) >= 0 && strlen(t) == 4 && !memcmp(b + 3, t, 4);
}

static int write_bytes(const char *path, const u8 *d, u32 n)
{
	u32 got = 0;
	u8 *back;
	int ok;
	FILE *f = fopen(path, "wb");
	if (!f) return 0;
	ok = fwrite(d, 1, n, f) == n;
	if (fclose(f) != 0 || !ok) return 0;
	back = read_file(path, &got);
	ok = back && got == n && !memcmp(back, d, n);
	free(back);
	return ok;
}

enum { ASK_PIN, ASK_NAME, ASK_KEY };
static int asking, pin_ok, trying;           /* trying: a new setting is being tested */
static Net pick;

static void show_main(void) { view.page = PAGE_MAIN; view.sel = 0; }

static void row(const char *name, const char *info, int bars, int saved)
{
	Row *r = &view.rows[view.nrows++];
	snprintf(r->name, sizeof r->name, "%s", name);
	snprintf(r->info, sizeof r->info, "%s", info);
	r->bars = bars; r->saved = saved;
}
static void show_list(void)
{
	int i;
	view.page = PAGE_LIST; view.sel = view.top = view.nrows = 0; view.note[0] = 0;
	for (i = 0; i < net_count; i++)
		row(nets[i].name, nets[i].slot >= 0 ? "Saved" : nets[i].sec == SEC_OPEN ? "No password" : nets[i].sec == SEC_WPA3 ? "WPA3 only" : "", nets[i].bars, nets[i].slot >= 0);
	row("Type the network's name", "", 0, 0);
	row("Search again", "", 0, 0);
	if (!net_count) note(scan_state == 2 ? "The Wii could not search. You can type the name instead." : "No networks found. The Wii only sees 2.4 GHz networks.", 1);
}
static void ask(int what)
{
	asking = what;
	view.page = PAGE_KEYS; view.typed[0] = view.note[0] = 0; view.layer = 0; view.sel = what == ASK_PIN ? 0 : 10;
	if (what == ASK_PIN) { strcpy(view.title, "Parental Controls PIN"); strcpy(view.detail, "The Wii's network settings are locked with a PIN."); }
	if (what == ASK_NAME) { strcpy(view.title, "Name of the network"); strcpy(view.detail, "Exactly as on your phone, with capital and small letters."); }
	if (what == ASK_KEY) {
		snprintf(view.title, sizeof view.title, "Password for %s", pick.name);
		strcpy(view.detail, "Capital and small letters matter. Leave it empty if there is none.");
		if (pick.sec != SEC_ASK) strcpy(view.detail, "Capital and small letters matter.");
	}
}

/* saves the choice, restarts the network and tries it; a choice that doesn't work is taken back */
static void apply(const char *key, int reuse)
{
	struct stat st;
	int slot;
	show_main();
	show_state();
	note("Saving...", 0);
	present();
	if (!config_ok) { note("The Wii's network settings could not be read.", 1); return; }
	memcpy(before, config, CONFIG_SIZE);
	if ((stat(NETCOPY "-first.dat", &st) != 0 && !write_bytes(NETCOPY "-first.dat", before, CONFIG_SIZE)) ||
	    !write_bytes(NETCOPY "-last.dat", before, CONFIG_SIZE)) {
		note("The old settings could not be copied to the SD card.", 1);
		return;
	}
	slot = reuse ? pick.slot : cfg_place(config, pick.name, pick.len);
	if (reuse) cfg_select(config, slot);
	else cfg_save(config, slot, pick.name, pick.len, key, key[0] ? pick.sec : SEC_OPEN);
	if (!write_config(config)) {
		memcpy(config, before, CONFIG_SIZE);
		note(write_config(before) ? "That could not be saved. The old settings are still there." : "Saving failed. Use the Wii's own settings to repair it.", 1);
		return;
	}
	note("Connecting...", 0);
	present();
	restart_ios();
	net_state = 0;
	trying = 1;
	start_job(1);
}

static void keys_done(void)
{
	const char *t = view.typed, *why;
	if (asking == ASK_PIN) {
		if (!pin_right(t)) { view.typed[0] = 0; note("That PIN isn't right.", 1); return; }
		pin_ok = 1; show_list();
	} else if (asking == ASK_NAME) {
		if (!t[0]) { note("Type the name first.", 1); return; }
		if (strlen(t) > 32) { note("A network name has at most 32 characters.", 1); return; }
		memset(&pick, 0, sizeof pick);
		strcpy(pick.name, t); pick.len = strlen(t); pick.sec = SEC_ASK; pick.slot = -1;
		ask(ASK_KEY);
	} else {
		why = pick.sec == SEC_ASK && !t[0] ? NULL : key_problem(t, pick.sec);
		if (why) { note(why, 1); return; }
		{ static char key[72]; strcpy(key, t); view.typed[0] = 0; apply(key, 0); memset(key, 0, sizeof key); }
	}
}
static void rub_out(void) { int n = strlen(view.typed); if (n) view.typed[n - 1] = 0; }
static void press_key(void)
{
	int n = strlen(view.typed);
	char c = view.sel < 40 ? ui_key(view.layer, view.sel / 10, view.sel % 10) : view.sel == 42 ? ' ' : 0;
	view.note[0] = 0;
	if (view.sel == 40) view.layer = view.layer == 1 ? 0 : 1;
	else if (view.sel == 41) view.layer = view.layer == 2 ? 0 : 2;
	else if (view.sel == 43) rub_out();
	else if (view.sel == 44) keys_done();
	else if (n < 63 && (view.sel == 42 || c != ' ')) {
		view.typed[n] = c; view.typed[n + 1] = 0;
		if (view.layer == 1) view.layer = 0; /* one capital at a time, as on a phone */
	}
}
static void search(void)
{
	note("Looking for networks...", 0);
	show_main();
	show_state();
	present();
	restart_ios();
	net_state = 2; away = 0;
	start_job(4);
}

int main(void)
{
	int dirty = 1, testing = 0, last = -1, hold = 0, searching = 0, wait = 0;

	VIDEO_Init();
	PAD_Init();
	WPAD_Init();
	mode = VIDEO_GetPreferredMode(NULL);
	xfb[0] = MEM_K0_TO_K1(SYS_AllocateFramebuffer(mode));
	xfb[1] = MEM_K0_TO_K1(SYS_AllocateFramebuffer(mode));
	VIDEO_Configure(mode);
	VIDEO_ClearFrameBuffer(mode, xfb[0], COLOR_BLACK);
	VIDEO_ClearFrameBuffer(mode, xfb[1], COLOR_BLACK);
	VIDEO_SetNextFramebuffer(xfb[0]);
	VIDEO_SetBlack(FALSE);
	VIDEO_Flush();
	VIDEO_WaitVSync();

	look_init(mode, xfb[0], xfb[1]);
	view.online = -1;
	WPAD_SetDataFormat(WPAD_CHAN_ALL, WPAD_FMT_BTNS_ACC_IR);
	WPAD_SetVRes(WPAD_CHAN_ALL, W, H);
	if (fatMountSimple("sd", &__io_wiisd)) { read_online(); sound_open(); sound_music(); }
	ISFS_Initialize();
	config_ok = read_config(config);
	start_job(3); /* listens, then connects if the saved network is there */

	show_state();
	present();
	for (;;) {
		u32 pd = 0, ph = 0, wp = 0, wh = 0, key;
		int i, up, down, left, right, ok, back, more, done, leave, hit = -1, woke = 0;
		s8 sx = 0, sy = 0;
		ir_t ir;
		PAD_ScanPads();
		WPAD_ScanPads();
		view.pointer = 0;
		for (i = 0; i < 4; i++) {
			pd |= PAD_ButtonsDown(i); ph |= PAD_ButtonsHeld(i);
			wp |= WPAD_ButtonsDown(i); wh |= WPAD_ButtonsHeld(i);
			if (abs(PAD_StickX(i)) > abs(sx)) sx = PAD_StickX(i);
			if (abs(PAD_StickY(i)) > abs(sy)) sy = PAD_StickY(i);
			WPAD_IR(i, &ir);
			if (!view.pointer && ir.valid) { view.pointer = 1; if (abs((int)ir.x - look_dx - view.px) + abs((int)ir.y - look_dy - view.py) > 2) { view.px = ir.x - look_dx; view.py = ir.y - look_dy; hit = ui_hit(view.page, view.px, view.py); } }
		}
		if (look_frame(pd | ph | wp | wh || abs(sx) > 45 || abs(sy) > 45, job != 0, view.pointer, view.px, view.py)) {
			pd = wp = 0; hit = -1; /* this press only woke the screen */
			woke = 1;
		}
		/* directions, repeating while held */
		key = 0;
		if ((ph & PAD_BUTTON_UP) || (wh & WPAD_BUTTON_UP) || sy > 45) key = 1;
		else if ((ph & PAD_BUTTON_DOWN) || (wh & WPAD_BUTTON_DOWN) || sy < -45) key = 2;
		else if ((ph & PAD_BUTTON_LEFT) || (wh & WPAD_BUTTON_LEFT) || sx < -45) key = 3;
		else if ((ph & PAD_BUTTON_RIGHT) || (wh & WPAD_BUTTON_RIGHT) || sx > 45) key = 4;
		if (woke) { hold = key; wait = 22; key = 0; }
		else if ((int)key != hold) { hold = key; wait = 22; }
		else if (key && --wait > 0) key = 0;
		else if (key) wait = 5;
		up = key == 1; down = key == 2; left = key == 3; right = key == 4;
		ok = (pd & PAD_BUTTON_A) || (wp & WPAD_BUTTON_A);
		back = (pd & PAD_BUTTON_B) || (wp & WPAD_BUTTON_B);
		more = (pd & PAD_BUTTON_X) || (wp & WPAD_BUTTON_1);
		done = (pd & PAD_BUTTON_START) || (wp & WPAD_BUTTON_PLUS);
		leave = (pd & PAD_TRIGGER_Z) || (wp & WPAD_BUTTON_HOME);

		if (net_state != last) { last = net_state; dirty = 1; }
#ifdef SHOT
		if (searching && !job) { FILE *f = fopen("sd:/scan.bin", "wb"); if (f) { fwrite(scan_buf, 1, 256, f); fclose(f); } }
#endif
		if (searching && !job) { searching = 0; view.note[0] = 0; if (pin_needed() && !pin_ok) ask(ASK_PIN); else show_list(); dirty = 1; }
		if (trying && !job) {
			trying = 0;
			dirty = 1;
			if (net_state == 1) { mark_saved(); testing = 2; note("Connected. Testing the internet...", 0); start_job(2); }
			else {
				memcpy(config, before, CONFIG_SIZE);
				note(write_config(before) ? "That didn't connect. Check the password and try again." : "That didn't connect, and the old settings could not be put back.", 1);
				present();
				restart_ios();
			}
		}
		if (testing == 2 && !job) {
			testing = 0;
			note(test_state == 1 ? "It works. This Wii can reach the internet." : "The Wii is on Wi-Fi, but could not reach the internet.", test_state != 1);
			dirty = 1;
		}
		if (testing == 1 && !job) {
			if (net_state == 1) { testing = 2; start_job(2); }
			else { testing = 0; note("Could not connect. Choose Set up Wi-Fi.", 1); }
			dirty = 1;
		}

		if (((pd & PAD_BUTTON_Y) || ((wp & WPAD_BUTTON_1) && view.page == PAGE_MAIN)) && !job) sound_toggle();
		if (ok) sound_play(SOUND_PICK);
		else if (back || leave) sound_play(SOUND_BACK);
		else if (up || down || ((left || right) && view.page == PAGE_KEYS)) sound_play(SOUND_MOVE);

		if (hit >= 0) {
			int at = view.page == PAGE_LIST ? view.top + hit : hit;
			if ((view.page != PAGE_LIST || at < view.nrows) && view.sel != at) { view.sel = at; dirty = 1; sound_play(SOUND_MOVE); }
		}
		if (view.page == PAGE_KEYS) {
			int r = view.sel / 10, c = view.sel % 10;
			if (up || down) { r = (r + (up ? 4 : 1)) % 5; if (r == 4) c = c / 2; else if (view.sel >= 40) c = c * 2; view.sel = r * 10 + c; }
			if (left || right) { int n = r == 4 ? 5 : 10; view.sel = r * 10 + (c + (left ? n - 1 : 1)) % n; }
			if (up || down || left || right) dirty = 1;
			if (ok) { press_key(); dirty = 1; }
			else if (back) { rub_out(); view.note[0] = 0; dirty = 1; }
			else if (done) { keys_done(); dirty = 1; }
			else if (leave) { view.typed[0] = 0; if (asking == ASK_PIN) { show_main(); view.note[0] = 0; } else show_list(); dirty = 1; }
		} else if (view.page == PAGE_LIST) {
			if (up || down) { view.sel = (view.sel + (up ? view.nrows - 1 : 1)) % view.nrows; view.note[0] = 0; dirty = 1; }
			if (view.sel < view.top) view.top = view.sel;
			if (view.sel >= view.top + LIST_ROWS) view.top = view.sel - LIST_ROWS + 1;
			if (back || leave) { show_main(); view.note[0] = 0; dirty = 1; }
			else if (ok || (more && view.sel < net_count)) {
				dirty = 1;
				if (view.sel == net_count) ask(ASK_NAME);
				else if (view.sel == net_count + 1) { search(); searching = 1; }
				else {
					pick = nets[view.sel];
					if (pick.sec == SEC_WPA3) note(key_problem("", SEC_WPA3), 1);
					else if (ok && pick.slot >= 0) apply("", 1);
					else if (pick.sec == SEC_OPEN) apply("", 0);
					else ask(ASK_KEY);
				}
			}
		} else {
			if (up || down) { view.sel = (view.sel + (up ? 3 : 1)) % 4; if (!job) view.note[0] = 0; dirty = 1; }
			if ((back || done || leave) && !job) back_to_games();
			if ((back || done || leave) && job) { note("One moment, still connecting...", 0); dirty = 1; }
			if (ok) {
				dirty = 1;
				switch (view.sel) {
				case 0:
					if (job) note("One moment, still connecting...", 0);
					else if (!config_ok) note("The Wii's network settings could not be read.", 1);
					else if (scan_state == 1 && net_count) { if (pin_needed() && !pin_ok) ask(ASK_PIN); else show_list(); }
					else { search(); searching = 1; }
					break;
				case 1:
					if (testing || job) break;
					note("Testing...", 0);
					testing = 1;
					if (net_state == 2) { net_state = 0; start_job(1); }
					break;
				case 2:
					if (job) note("One moment, still connecting...", 0);
					else if (net_state != 1) note("Connect to Wi-Fi first.", 1);
					else share_files();
					break;
				case 3:
					if (view.online < 0) note("The SD card's game settings were not found.", 1);
					else toggle_online();
					break;
				}
			}
		}
		if (dirty) { show_state(); ui_draw(&view); look_layer(); dirty = 0; }
	}
}
