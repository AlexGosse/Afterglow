/* Wi-Fi page for the Wii menu. GPL v2 or later; the app start code follows WiiFlow's homebrew.cpp. */
#include <gccore.h>
#include <ogcsys.h>
#include <wiiuse/wpad.h>
#include <network.h>
#include <fat.h>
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

#define FTP_DIR "sd:/menu_apps/Wi-Fi/ftp/"
#define BOOTER  "sd:/apps/wiiflow/bins/app_booter.bin"
#define CFG     "sd:/wiiflow/settings/gameconfig2.ini"
#define EXEC_ADDR   ((u8*)0x92000000)
#define BOOT_ADDR   ((u8*)0x93300000)
#define ARGS_ADDR   ((struct __argv*)0x93300800)

extern void __exception_closeall(void);
static GXRModeObj *mode;
static void *xfb[2];
static int cur;
static View view;
static const char *const online_games[2] = {"RMCE01", "RSBE01"};

static u8 clip(int v) { return v < 0 ? 0 : v > 255 ? 255 : v; }

static void present(void)
{
	int x, y, stride = VIDEO_PadFramebufferWidth(mode->fbWidth) / 2;
	u32 *base = xfb[cur ^ 1];
	int rows = mode->xfbHeight < H ? mode->xfbHeight : H;
	ui_draw(&view);
	for (y = 0; y < rows; y++)
		for (x = 0; x < W; x += 2) {
			const u8 *a = fb[y][x], *b = fb[y][x + 1];
			int r = a[0] + b[0], g = a[1] + b[1], l = a[2] + b[2];
			u8 y1 = 16 + (66 * a[0] + 129 * a[1] + 25 * a[2]) / 256, y2 = 16 + (66 * b[0] + 129 * b[1] + 25 * b[2]) / 256;
			u8 cb = clip(128 + (-38 * r - 74 * g + 112 * l) / 512), cr = clip(128 + (112 * r - 94 * g - 18 * l) / 512);
			base[y * stride + x / 2] = (y1 << 24) | (cb << 16) | (y2 << 8) | cr;
		}
	cur ^= 1;
	DCFlushRange(xfb[cur], VIDEO_GetFrameBufferSize(mode));
	VIDEO_SetNextFramebuffer(xfb[cur]);
	VIDEO_Flush();
	VIDEO_WaitVSync();
}

static void note(const char *s, int bad)
{
	snprintf(view.note, sizeof view.note, "%s", s);
	view.note_bad = bad;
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

static void *net_main(void *arg)
{
	(void)arg;
	if (job == 1) {
		char mask[16] = "";
		net_state = if_config(ip, mask, gw, true, 20) >= 0 ? 1 : 2;
	} else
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
	view.state = net_state;
	if (net_state == 1) {
		strcpy(view.status, "Connected");
		snprintf(view.detail, sizeof view.detail, "This Wii: %s     Router: %s", ip, gw);
	} else if (net_state == 2) {
		strcpy(view.status, "Not connected");
		strcpy(view.detail, "Choose Test the connection to try again.");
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

int main(void)
{
	int dirty = 1, testing = 0, last = -1, hold = 0;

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

	view.online = -1;
	if (fatInitDefault()) read_online();
	start_job(1);

	for (;;) {
		u32 pd, wd = 0;
		int i, up, down, ok, back;
		s8 sy;
		PAD_ScanPads();
		WPAD_ScanPads();
		pd = PAD_ButtonsDown(0) | PAD_ButtonsDown(1) | PAD_ButtonsDown(2) | PAD_ButtonsDown(3);
		for (i = 0; i < 4; i++) wd |= WPAD_ButtonsDown(i);
		sy = PAD_StickY(0);
		up = (pd & PAD_BUTTON_UP) || (wd & WPAD_BUTTON_UP) || (sy > 45 && !hold);
		down = (pd & PAD_BUTTON_DOWN) || (wd & WPAD_BUTTON_DOWN) || (sy < -45 && !hold);
		hold = sy > 45 || sy < -45;
		ok = (pd & PAD_BUTTON_A) || (wd & WPAD_BUTTON_A);
		back = (pd & (PAD_BUTTON_B | PAD_BUTTON_START)) || (wd & (WPAD_BUTTON_B | WPAD_BUTTON_HOME));

		if (up || down) { view.sel = (view.sel + (up ? 3 : 1)) % 4; view.note[0] = 0; dirty = 1; }
		if (net_state != last) { last = net_state; dirty = 1; }
		if (testing == 2 && !job) {
			testing = 0;
			note(test_state == 1 ? "It works. This Wii can reach the internet." : "The Wii is on Wi-Fi, but could not reach the internet.", test_state != 1);
			dirty = 1;
		}
		if (testing == 1 && !job) {
			if (net_state == 1) { testing = 2; start_job(2); }
			else { testing = 0; note("Could not connect. Try Internet settings below.", 1); }
			dirty = 1;
		}
		if (back && !job) back_to_games();
		if (back && job) { note("One moment, still connecting...", 0); dirty = 1; }
		if (ok) {
			dirty = 1;
			switch (view.sel) {
			case 0:
				if (testing) break;
				note("Testing...", 0);
				testing = 1;
				if (net_state == 2) { net_state = 0; start_job(1); }
				break;
			case 1:
				if (job) note("One moment, still connecting...", 0);
				else if (net_state != 1) note("Connect to Wi-Fi first.", 1);
				else share_files();
				break;
			case 2:
				if (view.online < 0) note("The SD card's game settings were not found.", 1);
				else toggle_online();
				break;
			case 3:
				if (job) { note("One moment, still connecting...", 0); break; }
				note("Opening the Wii's settings...", 0);
				present();
				leave_page();
				WII_Initialize();
				WII_ReturnToSettings(); /* opens the Wii's own settings */
				exit(0);
				break;
			}
		}
		if (dirty) { show_state(); present(); dirty = 0; }
		VIDEO_WaitVSync();
	}
}
