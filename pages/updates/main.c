/* Updates: ask the AI for a change, get an update from a PC, or undo the last change. This page starts the programs for the
   first two and does the undo itself. Neither of the two can replace this page, so it still works when one of them doesn't. GPL v2 or later. */
#include <gccore.h>
#include <ogcsys.h>
#include <wiiuse/wpad.h>
#include <fat.h>
#include <sdcard/wiisd_io.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../ui.c"
#include "../look.h"
#include "../start.h"
#include "../undo.h"

#define HOME_APP "sd:/apps/wiiflow/boot.dol"
static const struct { const char *name, *what, *path, *missing; } choice[3] = {
	{ "Ask AI for a change", "Say what should be different on your Wii", "sd:/menu_apps/Afterglow AI/boot.dol", "The AI app is not on the SD card." },
	{ "Get an update from a PC", "A computer sends the new version over Wi-Fi", "sd:/menu_apps/Update from PC/boot.dol", "The updater is not on the SD card." },
	{ "Undo the last change", "Brings back the version from before", NULL, "There is no change to undo." } };
static GXRModeObj *mode;
static void *xfb[2];
static int sel, asking, bad;
static char note[96];

static void draw(void)
{
	int i;
	memset(fb, 0, sizeof fb);
	text(44, 34, asking ? "Undo" : "Updates", 44, CREAM, 1);
	if (asking) {
		text(44, 108, "Bring back the version from before the last change?", 18, CREAM, 1);
		text(44, 136, "This works without a PC. The last change goes away.", 18, SOFT, 1);
		text(44, 426, "A  Yes     B  No", 18, CREAM, 1);
	} else {
		for (i = 0; i < 3; i++) {
			card(40, 100 + i * 88, 560, 78, 18, sel == i);
			text(66, 111 + i * 88, choice[i].name, 23, CREAM, 1);
			text(66, 144 + i * 88, choice[i].what, 18, sel == i ? CREAM : SOFT, 1);
		}
		text(44, 426, "A  Choose     B  Home", 18, CREAM, 1);
	}
	if (note[0]) text(44, 380, note, 18, bad ? BAD : GOOD, 1);
	look_layer();
}
static void say(const char *t, int is_bad) { snprintf(note, sizeof note, "%s", t); bad = is_bad; draw(); look_frame(1, 1, 0, 0, 0); }
static void leave_to(const char *path)
{
	look_stop();
	start_program(path);
	exit(0);
}

int main(void)
{
	int hold = 0, x = 0, y = 0;
	VIDEO_Init(); PAD_Init(); WPAD_Init();
	mode = VIDEO_GetPreferredMode(NULL);
	xfb[0] = MEM_K0_TO_K1(SYS_AllocateFramebuffer(mode)); xfb[1] = MEM_K0_TO_K1(SYS_AllocateFramebuffer(mode));
	VIDEO_Configure(mode);
	VIDEO_ClearFrameBuffer(mode, xfb[0], COLOR_BLACK); VIDEO_ClearFrameBuffer(mode, xfb[1], COLOR_BLACK);
	VIDEO_SetNextFramebuffer(xfb[0]); VIDEO_SetBlack(FALSE); VIDEO_Flush(); VIDEO_WaitVSync();
	look_init(mode, xfb[0], xfb[1]);
	WPAD_SetDataFormat(WPAD_CHAN_ALL, WPAD_FMT_BTNS_ACC_IR); WPAD_SetVRes(WPAD_CHAN_ALL, W, H);
	if (!fatMountSimple("sd", &__io_wiisd)) {
		ui_page("Updates", "The SD card could not be opened", "Going back.", "", 2); look_layer();
		for (hold = 0; hold < 240; hold++) look_frame(0, 1, 0, 0, 0);
		look_stop();
		return 0;
	}
	if (undo_repair()) snprintf(note, sizeof note, "A program that was cut off while being replaced is back.");
	draw();
	for (;;) {
		u32 pd = 0, ph = 0, wp = 0, wh = 0;
		int i, key, ok, back, pointer = 0, sy = 0, over = -1;
		ir_t ir;
		PAD_ScanPads(); WPAD_ScanPads();
		for (i = 0; i < 4; i++) {
			pd |= PAD_ButtonsDown(i); ph |= PAD_ButtonsHeld(i); wp |= WPAD_ButtonsDown(i); wh |= WPAD_ButtonsHeld(i);
			if (abs(PAD_StickY(i)) > abs(sy)) sy = PAD_StickY(i);
			ir.valid = 0; ir.x = ir.y = 0;
			WPAD_IR(i, &ir);
			if (!pointer && ir.valid) {
				int nx = ir.x - look_dx, ny = ir.y - look_dy;
				pointer = 1;
				if (abs(nx - x) + abs(ny - y) > 2) { x = nx; y = ny; if (x >= 40 && x < 600) over = y >= 100 && y < 364 && (y - 100) % 88 < 78 ? (y - 100) / 88 : -1; }
			}
		}
		if (look_frame(pd | ph | wp | wh || abs(sy) > 45, 0, pointer, x, y)) { hold = 1; continue; }      /* that press only woke the screen */
		key = (ph & PAD_BUTTON_UP) || (wh & WPAD_BUTTON_UP) || sy > 45 ? 2 : (ph & PAD_BUTTON_DOWN) || (wh & WPAD_BUTTON_DOWN) || sy < -45 ? 1 : 0;
		ok = (pd & PAD_BUTTON_A) || (wp & WPAD_BUTTON_A);
		back = (pd & (PAD_BUTTON_B | PAD_TRIGGER_Z)) || (wp & (WPAD_BUTTON_B | WPAD_BUTTON_HOME));
		if (asking) {
			if (ok) { int no; const char *t; say("One moment...", 0); t = undo_last(&no); asking = 0; say(t, no); }
			else if (back) { asking = 0; note[0] = 0; draw(); }
			continue;
		}
		if ((key && !hold) || (over >= 0 && over != sel)) { sel = over >= 0 ? over : (sel + key) % 3; note[0] = 0; draw(); }
		hold = key;
		if (ok) {
			if (!choice[sel].path) {
				if (undo_job()) { asking = 1; note[0] = 0; draw(); } else say(choice[sel].missing, 1);
			} else if (!exists(choice[sel].path)) say(choice[sel].missing, 1);
			else { say("Opening...", 0); leave_to(choice[sel].path); }
		} else if (back) { say("Going back...", 0); leave_to(HOME_APP); }
	}
}
