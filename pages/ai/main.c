/* Afterglow AI: write what should change, and Claude Code or Codex on the computer changes it. GPL v2 or later. */
#include <gccore.h>
#include <ogcsys.h>
#include <wiiuse/wpad.h>
#include <fat.h>
#include <sdcard/wiisd_io.h>
#include <malloc.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <ogc/machine/processor.h>
#include "screen.h"
#include "../look.h"
#include "../start.h"

#define HOME_APP  "sd:/apps/wiiflow/boot.dol"
static GXRModeObj *mode;
static void *xfb[2];
static Screen s;
static Link l;                           /* a copy, so drawing never waits for the network */

static void note(const char *t, int bad) { snprintf(s.note, sizeof s.note, "%s", t); s.note_bad = bad; }
static void forget_result(void) { link_lock(); link_now.result[0] = 0; link_now.changed = 1; link_unlock(); }
static void go(int page) { s.page = page; s.sel = 0; s.note[0] = 0; }

static void leave(void) { look_stop(); start_program(HOME_APP); exit(0); }

static void ask(const char *wish)
{
	char t[WISH + 8];
	if (l.job == J_WORKING) { note("One moment, the last change isn't finished.", 1); return; }
	snprintf(t, sizeof t, "ASK\t%s", wish);
	link_send(t);
	s.scroll = 0;
	forget_result();
}
static void send_wish(void)
{
	int i, n = strlen(s.typed);
	while (n && s.typed[n - 1] == ' ') s.typed[--n] = 0;
	for (i = 0; s.typed[i] == ' '; i++);
	if (!s.typed[i]) return;
	ask(s.typed + i);
	s.typed[0] = 0;
	go(S_CHAT);
}
static void type(char c)
{
	int n = strlen(s.typed);
	if (n < WISH) { s.typed[n] = c; s.typed[n + 1] = 0; }
	if (s.layer == 1) s.layer = 0;       /* one capital at a time, as on a phone */
}
static void rub_out(void) { int n = strlen(s.typed); if (n) s.typed[n - 1] = 0; }
static void press_key(void)
{
	if (s.sel < 40) { char c = ui_key(s.layer, s.sel / 10, s.sel % 10); if (c != ' ') type(c); }
	else if (s.sel == 40) s.layer = s.layer == 1 ? 0 : 1;
	else if (s.sel == 41) s.layer = s.layer == 2 ? 0 : 2;
	else if (s.sel == 42) type(' ');
	else if (s.sel == 43) rub_out();
	else send_wish();
}
static void choose_chat(void)
{
	s.note[0] = 0;
	if (s.sel >= 10) { ask(ideas[s.sel - 10]); s.sel = 0; return; }
	forget_result();
	if (s.sel == 0 && l.job == J_WORKING) link_send("STOP");
	else if (s.sel == 0) { go(S_KEYS); s.sel = 10; }
	else if (s.sel == 1) { if (l.job == J_READY && l.nfiles) go(S_INSTALL); else note("There is nothing to install yet.", 1); }
	else go(S_ACCOUNT);
}
static void choose_account(void)
{
	static const char *const who[2] = { "claude", "codex" };
	char t[32];
	s.note[0] = 0;
	forget_result();
	if (s.sel < 2) {
		if (l.have[s.sel] == T_MISSING) { note(s.sel ? "Codex isn't installed on your computer." : "Claude Code isn't installed on your computer.", 1); return; }
		snprintf(t, sizeof t, "%s\t%s", l.have[s.sel] == T_IN ? "USE" : "LOGIN", who[s.sel]);
		link_send(t);
		if (l.have[s.sel] == T_IN) go(S_CHAT);
	} else if (s.sel == 2) link_send("PHONE");
	else if (s.sel == 3) { link_send("FRESH"); go(S_CHAT); }
	else link_forget();
}

int main(void)
{
	int hold = 0, wait = 0, seen_qr = 0, was_ready = 0, notice = 0;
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
	WPAD_SetDataFormat(WPAD_CHAN_ALL, WPAD_FMT_BTNS_ACC_IR);
	WPAD_SetVRes(WPAD_CHAN_ALL, W, H);
	if (!fatMountSimple("sd", &__io_wiisd)) {
		ui_page("Afterglow AI", "The SD card could not be opened", "Going back.", "", 2);
		look_layer();
		for (wait = 0; wait < 240; wait++) look_frame(0, 1, 0, 0, 0);
		look_stop();
		return 0;
	}
	if (undo_repair()) note("A program that was cut off while being replaced is back.", 0);
	link_start();
	screen_draw(&s, &l);
	look_layer();

	for (;;) {
		u32 pd = 0, ph = 0, wp = 0, wh = 0, key;
		int i, up, down, left, right, ok, back, start, out, space, hit = -1, dirty = 0, busy, fresh = 0;
		s8 sx = 0, sy = 0;
		ir_t ir;
		PAD_ScanPads();
		WPAD_ScanPads();
		s.pointer = 0;
		for (i = 0; i < 4; i++) {
			pd |= PAD_ButtonsDown(i); ph |= PAD_ButtonsHeld(i);
			wp |= WPAD_ButtonsDown(i); wh |= WPAD_ButtonsHeld(i);
			if (abs(PAD_StickX(i)) > abs(sx)) sx = PAD_StickX(i);
			if (abs(PAD_StickY(i)) > abs(sy)) sy = PAD_StickY(i);
			ir.valid = 0; ir.x = ir.y = 0;       /* stays that way without a Wii Remote */
			WPAD_IR(i, &ir);
			if (!s.pointer && ir.valid) { s.pointer = 1; if (abs((int)ir.x - look_dx - s.px) + abs((int)ir.y - look_dy - s.py) > 2) { s.px = ir.x - look_dx; s.py = ir.y - look_dy; hit = screen_hit(&s, &l, s.px, s.py); } }
		}
		busy = l.installing || link_busy() || (s.page == S_LOGIN && l.state == L_CODE);
		if (look_frame(pd | ph | wp | wh || abs(sx) > 45 || abs(sy) > 45, busy, s.pointer, s.px, s.py)) { pd = wp = ph = wh = 0; sx = sy = 0; hit = -1; }
		key = 0;
		if ((ph & PAD_BUTTON_UP) || (wh & WPAD_BUTTON_UP) || sy > 45) key = 1;
		else if ((ph & PAD_BUTTON_DOWN) || (wh & WPAD_BUTTON_DOWN) || sy < -45) key = 2;
		else if ((ph & PAD_BUTTON_LEFT) || (wh & WPAD_BUTTON_LEFT) || sx < -45) key = 3;
		else if ((ph & PAD_BUTTON_RIGHT) || (wh & WPAD_BUTTON_RIGHT) || sx > 45) key = 4;
		if ((int)key != hold) { hold = key; wait = 22; }
		else if (key && --wait > 0) key = 0;
		else if (key) wait = 5;
		up = key == 1; down = key == 2; left = key == 3; right = key == 4;
		ok = (pd & PAD_BUTTON_A) || (wp & WPAD_BUTTON_A);
		back = (pd & PAD_BUTTON_B) || (wp & WPAD_BUTTON_B);
		start = (pd & PAD_BUTTON_START) || (wp & WPAD_BUTTON_PLUS);
		out = (pd & PAD_TRIGGER_Z) || (wp & WPAD_BUTTON_HOME);
		space = (pd & PAD_BUTTON_Y) || (wp & WPAD_BUTTON_2);

		link_lock();
		if (link_now.changed) { link_now.changed = 0; fresh = l.state == L_READY && link_now.have[link_now.tool] == T_IN && (l.have[link_now.tool] == T_WAITING || l.have[link_now.tool] == T_MISSING); if (link_now.result[0] && !l.result[0]) s.note[0] = 0; l = link_now; dirty = 1; }
		link_unlock();
		s.tick++;
		if (s.tick % 20 == 0 && (s.page == S_LOGIN || s.page == S_KEYS || (s.page == S_CHAT && l.job == J_WORKING))) dirty = 1;
		if (s.note[0] && notice++ > 360) { s.note[0] = 0; dirty = 1; }
		if (!s.note[0] || key || ok) notice = 0;

		/* the pages follow the connection */
		if (l.state == L_READY && !was_ready) {
			was_ready = 1; dirty = 1;
			go(l.have[l.tool] == T_IN ? S_CHAT : S_ACCOUNT);
			if (s.page == S_CHAT && !l.nmsg) s.sel = 10;
		} else if (l.state != L_READY && was_ready && !l.installing) {
			was_ready = 0; dirty = 1; seen_qr = 0;
			go(S_LOGIN);
		}
		if (l.qr_size && !seen_qr) { seen_qr = 1; go(S_QR); dirty = 1; }
		else if (!l.qr_size && seen_qr) { seen_qr = 0; if (s.page == S_QR) go(S_ACCOUNT); dirty = 1; }
		if (fresh && (s.page == S_ACCOUNT || s.page == S_QR)) { go(S_CHAT); if (!l.nmsg) s.sel = 10; dirty = 1; }
		if (s.page == S_INSTALL && !l.installing && l.result[0]) { go(S_CHAT); dirty = 1; }

		if (hit >= 0 && hit != s.sel) { s.sel = hit; dirty = 1; }
		if (key || ok || back || start || out || space) dirty = 1;
		switch (s.page) {
		case S_LOGIN:
			if ((back || out) && !link_busy()) goto done;
			break;
		case S_CHAT:
			if (l.nmsg && s.sel >= 10) s.sel = 0;
			if (l.nmsg) {
				if (up && s.scroll < screen_scroll_max()) s.scroll++;
				if (down && s.scroll) s.scroll--;
				if (s.scroll > screen_scroll_max()) s.scroll = screen_scroll_max();
			} else {
				if (up) s.sel = s.sel < 10 ? 10 + IDEAS - 1 : s.sel == 10 ? 0 : s.sel - 1;
				if (down) s.sel = s.sel < 10 ? 10 : s.sel == 10 + IDEAS - 1 ? 0 : s.sel + 1;
			}
			if ((left || right) && s.sel < 10) s.sel = (s.sel + (left ? 2 : 1)) % 3;
			if (ok) choose_chat();
			if ((back || out) && !link_busy()) goto done;
			break;
		case S_KEYS: {
			int r = s.sel / 10, c = s.sel % 10;
			if (up || down) { r = (r + (up ? 4 : 1)) % 5; if (r == 4) c /= 2; else if (s.sel >= 40) c *= 2; s.sel = r * 10 + c; }
			if (left || right) { int n = r == 4 ? 5 : 10; s.sel = r * 10 + (c + (left ? n - 1 : 1)) % n; }
			if (ok) press_key();
			else if (back) rub_out();
			else if (space) type(' ');
			else if (start) send_wish();
			else if (out) go(S_CHAT);
			break; }
		case S_INSTALL:
			if (l.installing || link_busy()) break;
			if (left || right) s.sel ^= 1;
			if (l.job != J_READY || back || out || (ok && s.sel == 1)) go(S_CHAT);
			else if (ok) link_install();
			break;
		case S_ACCOUNT:
			if (up || down) s.sel = (s.sel + (up ? 4 : 1)) % 5;
			if (ok) choose_account();
			if (back || out) go(S_CHAT);
			break;
		default:
			if (back || out || ok) { link_send("CLOSE"); go(S_ACCOUNT); }
		}
		if (dirty) { screen_draw(&s, &l); look_layer(); }
	}
done:
	note("Going back...", 0);
	screen_draw(&s, &l); look_layer(); look_frame(1, 1, 0, 0, 0);
	link_stop();
	leave();
	return 0;
}
