/* Draws the pages. No Wii code, so it can be tested on a PC. The colors, letters and cards are the ones of ui.c. */
#include <stdio.h>
#include "../ui.c"
#include "screen.h"

const char *const ideas[IDEAS] = { "Make the waves behind the menus slower", "Use calmer colors on the home screen", "What can you change?" };
static const char *const NAMES[2] = { "Claude Code", "Codex" };
static int scroll_max;
int screen_scroll_max(void) { return scroll_max; }

static void center(int x, int y, const char *s, int size, C c) { text(x - width(s, size) / 2, y, s, size, c, 1); }
static void spark(int x, int y, int r, C c)
{
	int i, j;
	for (j = -r; j <= r; j++) for (i = -r; i <= r; i++) {
		int a = i < 0 ? -i : i, b = j < 0 ? -j : j, d = (a + 1) * (b + 1);
		px(x + i, y + j, c, a + b > r ? 0 : d <= r ? 255 : d < 2 * r ? 255 * (2 * r - d) / r : 0);
	}
}
/* how many letters of s fit on one line */
static int fit(const char *s, int size, int w)
{
	int n = 0, last = 0, x = 0;
	char one[2] = "";
	while (s[n] && s[n] != '\n') {
		one[0] = s[n];
		x += width(one, size);
		if (x > w) return last ? last : n ? n : 1;
		n++;
		if (s[n - 1] == ' ') last = n;
	}
	return s[n] == '\n' ? n + 1 : n;
}
static void part(int x, int y, const char *s, int n, int size, C c)
{
	char b[160];
	if (n > (int)sizeof b - 1) n = sizeof b - 1;
	memcpy(b, s, n); b[n] = 0;
	while (n && (b[n - 1] == '\n' || b[n - 1] == ' ')) b[--n] = 0;
	text(x, y, b, size, c, 1);
}
static int paragraph(int x, int y, const char *s, int size, int w, int step, int most, C c)
{
	while (*s && most--) { int n = fit(s, size, w); part(x, y, s, n, size, c); s += n; y += step; }
	return y;
}
static void button(int x, int y, int w, int h, const char *s, int on, int usable)
{
	card(x, y, w, h, 12, on);
	center(x + w / 2, y + (h - 22) / 2, s, 18, usable ? CREAM : on ? (C){255,205,205} : (C){150,130,150});
}
static void title(const char *s) { spark(56, 57, 13, (C){255,196,104}); text(80, 34, s, 44, CREAM, 1); }
static void foot(const char *s) { text(44, 426, s, 18, CREAM, 1); }
static void message(const Screen *s, const Link *l, int y)
{
	if (s->note[0]) text(44, y, s->note, 18, s->note_bad ? BAD : GOOD, 1);
	else if (l->result[0]) text(44, y, l->result, 18, l->result_bad ? BAD : GOOD, 1);
}

static void login(const Screen *s, const Link *l)
{
	char dots[8] = "";
	int i;
	for (i = 0; i < s->tick / 30 % 4; i++) strcat(dots, ".");
	title("Log in");
	if (l->state == L_CODE) {
		char code[16];
		snprintf(code, sizeof code, "%.3s %.3s", l->code, l->code + 3);
		text(44, 100, "Your computer shows six digits. Are they the same?", 18, SOFT, 1);
		card(150, 136, 340, 118, 20, 0);
		{ int x = 320 - width(code, 44) / 2; text(x, 152, code, 44, CREAM, 1); }
		center(320, 216, l->pc, 18, SOFT);
		paragraph(44, 276, "If they match, press \"Yes, log in\" on the computer. If they don't, press No there. You only do this once.", 18, 552, 24, 3, CREAM);
	} else {
		const char *st = l->state == L_NO_WIFI ? "No Wi-Fi" : l->state == L_LOOKING ? "Looking for your computer" : l->state == L_START ? "Connecting to Wi-Fi" : "Logging in";
		char line[64];
		snprintf(line, sizeof line, "%s%s", st, l->state == L_NO_WIFI ? "" : dots);
		card(40, 98, 560, 56, 16, 0);
		box(60, 119, 14, 14, 7, l->state == L_NO_WIFI ? BAD : WAIT, 255);
		text(86, 112, line, 23, CREAM, 1);
		if (l->state == L_NO_WIFI) paragraph(44, 176, "This Wii isn't on Wi-Fi. Open Wi-Fi on the home screen and connect it, then come back.", 18, 552, 26, 3, CREAM);
		else {
			static const char *const step[3] = { "Turn on your computer. It has to be on the same Wi-Fi as this Wii.",
				"Open the folder \"Afterglow AI\" there and start \"Start Afterglow AI\".", "Compare the six digits, then pick Claude Code or Codex." };
			for (i = 0; i < 3; i++) {
				char n[2] = { '1' + i, 0 };
				box(44, 176 + i * 62, 30, 30, 15, HOT, 255); center(59, 180 + i * 62, n, 18, CREAM);
				paragraph(90, 180 + i * 62, step[i], 18, 500, 23, 2, CREAM);
			}
		}
	}
	message(s, l, 392);
	foot("B  Home");
}

#define TOP 92
#define ROWS 11
#define STEP 23
static void chat(const Screen *s, const Link *l)
{
	static struct { short msg, from, len; } line[900];
	int n = 0, i, k, at, y, end;
	char right_side[48];
	static const char *const names[3] = { "Write", "Install", "Account" };
	title("Afterglow AI");
	snprintf(right_side, sizeof right_side, "%s", NAMES[l->tool]);
	{ int w = width(right_side, 18); card(600 - w - 38, 44, w + 38, 30, 15, 0); box(600 - w - 26, 54, 10, 10, 5, l->job == J_WORKING ? WAIT : GOOD, 255); right(588, 48, right_side, 18, CREAM); }
	if (!l->nmsg) {
		text(44, 96, "What should change on your Wii?", 23, CREAM, 1);
		text(44, 128, "Write it in your own words, or start with one of these.", 18, SOFT, 1);
		for (i = 0; i < IDEAS; i++) { card(40, 166 + i * 50, 560, 42, 14, s->sel == 10 + i); text(60, 176 + i * 50, ideas[i], 18, CREAM, 1); }
	} else {
		for (i = 0; i < l->nmsg; i++) {
			const char *t = l->msg[i].text;
			at = 0;
			if (n && n < 900 && !(l->msg[i].who == 'i' && l->msg[i - 1].who == 'i')) { line[n].msg = -1; n++; }
			while (t[at] && n < 900) { k = fit(t + at, 18, l->msg[i].who == 'u' ? 500 : 540); line[n].msg = i; line[n].from = at; line[n++].len = k; at += k; }
		}
		scroll_max = n > ROWS ? n - ROWS : 0;
		end = n - (s->scroll < scroll_max ? s->scroll : scroll_max);
		k = end > ROWS ? end - ROWS : 0;
		for (i = k; i < end; ) { /* the person's own words stand on a card */
			int j = i;
			if (line[i].msg < 0) { i++; continue; }
			while (j < end && line[j].msg == line[i].msg) j++;
			if (l->msg[line[i].msg].who == 'u') fill(40, TOP + (i - k) * STEP - 2, 560, (j - i) * STEP + 4, 10, HOT, 90, 90);
			i = j;
		}
		for (i = k, y = TOP; i < end; i++, y += STEP) if (line[i].msg >= 0) {
			const Msg *m = &l->msg[line[i].msg];
			part(m->who == 'u' ? 56 : 44, y, m->text + line[i].from, line[i].len, 18, m->who == 'i' ? SOFT : CREAM);
		}
		if (k > 0) { box(606, TOP, 4, ROWS * STEP, 2, CARD, 150); box(606, TOP + (ROWS * STEP - 40) * k / (n - ROWS), 4, 40, 2, SOFT, 220); }
	}
	if (s->note[0] || l->result[0]) message(s, l, 364);
	else if (l->job == J_WORKING) {
		int d = s->tick / 20 % 3;
		for (i = 0; i < 3; i++) box(46 + i * 14, 372, 8, 8, 4, HOT, i == d ? 255 : 100);
		text(96, 364, l->note, 18, SOFT, 1);
	} else if (l->job == J_READY) text(44, 364, l->note[0] ? l->note : "It's ready. Choose Install to put it on this Wii.", 18, GOOD, 1);
	else if (l->note[0]) text(44, 364, l->note, 18, SOFT, 1);
	for (i = 0; i < 3; i++) button(40 + i * 190, 388, 180, 34, i == 0 && l->job == J_WORKING ? "Stop" : names[i], s->sel == i, i != 1 || l->job == J_READY);
	foot("A  Choose     Up / Down  Scroll     B  Home");
}

static void keys(const Screen *s)
{
	int r, c, n = 0, at = 0, first, y;
	short from[40], len[40];
	char one[2] = "", left[24];
	text(44, 30, "What should change?", 23, CREAM, 1);
	snprintf(left, sizeof left, "%d left", WISH - (int)strlen(s->typed)); right(600, 35, left, 18, SOFT);
	card(40, 66, 560, 112, 14, 0);
	while (s->typed[at] && n < 40) { from[n] = at; len[n] = fit(s->typed + at, 18, 524); at += len[n++]; }
	first = n > 4 ? n - 4 : 0;
	for (r = first, y = 74; r < n; r++, y += 25) part(56, y, s->typed + from[r], len[r], 18, CREAM);
	{ int x = 56; char b[160]; if (n) { y -= 25; snprintf(b, sizeof b, "%.*s", len[n - 1], s->typed + from[n - 1]); x += width(b, 18); }
	  if (s->tick / 30 % 2 == 0) box(x + 2, y, 2, 22, 0, HOT, 255); }
	for (r = 0; r < 4; r++) for (c = 0; c < 10; c++) {
		int x = 40 + c * 564 / 10, on = s->sel == r * 10 + c;
		one[0] = KEYS[s->layer][r][c];
		card(x, 190 + r * 40, 51, 35, 10, on);
		if (one[0] != ' ') text(x + 25 - width(one, 23) / 2, 194 + r * 40, one, 23, CREAM, 1);
	}
	{ const char *k[5] = { s->layer == 1 ? "abc" : "ABC", s->layer == 2 ? "abc" : "#+=", "Space", "Delete", "Send" };
	for (c = 0; c < 5; c++) { card(SPECIAL[c].x, 350, SPECIAL[c].w, 35, 10, s->sel == 40 + c); center(SPECIAL[c].x + SPECIAL[c].w / 2, 357, k[c], 18, CREAM); } }
	text(44, 398, "A  Type     B  Delete     Y or 2  Space     Start or +  Send", 18, CREAM, 1);
	text(44, 426, "Z or Home  Go back", 18, CREAM, 1);
}

static void installing(const Screen *s, const Link *l)
{
	int i;
	title(l->job_id < 0 ? "Go back" : "Install");
	paragraph(44, 96, l->job_title, 23, 552, 30, 2, CREAM);
	text(44, 166, l->job_id < 0 ? "This brings back the version from before:" : "This changes:", 18, SOFT, 1);
	for (i = 0; i < l->nfiles; i++) { box(48, 200 + i * 28, 8, 8, 4, HOT, 255); text(66, 192 + i * 28, l->files[i], 18, CREAM, 1); }
	if (l->installing) {
		char t[48];
		card(40, 346, 560, 22, 11, 0);
		fill(40, 346, 22 + 538 * l->percent / 100, 22, 11, HOT, 255, 200);
		snprintf(t, sizeof t, l->percent < 90 ? "Copying to the SD card, %d%%" : "Checking", l->percent);
		text(44, 376, t, 18, CREAM, 1);
		foot("Please leave the Wii on.");
	} else {
		text(44, 338, l->job_id < 0 ? "Your last change goes away." : "The version you have now is kept, so you can undo it.", 18, SOFT, 1);
		button(40, 372, 270, 40, l->job_id < 0 ? "Go back" : "Install", s->sel == 0, 1); button(330, 372, 270, 40, "Not now", s->sel == 1, 1);
		foot("A  Choose     B  Back");
	}
}

static void account(const Screen *s, const Link *l)
{
	static const char *const state[4] = { "Not on your computer", "Sign in", "Signed in", "Signing in..." };
	static const char *const more[3] = { "Write from your phone", "Start a new conversation", "Log this Wii out" };
	char t[80];
	int i;
	title("Account");
	snprintf(t, sizeof t, "Logged in to %.40s", l->pc[0] ? l->pc : "your computer");
	text(44, 88, t, 18, SOFT, 1);
	for (i = 0; i < 2; i++) {
		int on = s->sel == i, st = l->have[i] & 3;
		card(40, 122 + i * 62, 560, 54, 16, on);
		spark(68, 149 + i * 62, 9, (C){255,196,104});
		text(90, 135 + i * 62, NAMES[i], 23, CREAM, 1);
		box(576, 143 + i * 62, 12, 12, 6, st == T_IN ? GOOD : st == T_MISSING ? BAD : WAIT, 255);
		right(564, 138 + i * 62, l->tool == i && st == T_IN ? "In use" : state[st], 18, on ? CREAM : SOFT);
	}
	for (i = 0; i < 3; i++) { card(40, 252 + i * 44, 560, 38, 13, s->sel == 2 + i); text(60, 260 + i * 44, more[i], 18, CREAM, 1); }
	if (l->note[0] && !s->note[0] && !l->result[0]) text(44, 394, l->note, 18, SOFT, 1); else message(s, l, 394);
	foot("A  Choose     B  Back");
}

static void picture(const Link *l)
{
	int i, j, n = l->qr_size, z, x, y = 96;
	title(l->qr_title);
	if (n > 0) {
		z = 216 / (n + 4); if (z < 3) z = 3;
		x = 320 - z * (n + 4) / 2;
		box(x, y, z * (n + 4), z * (n + 4), 10, (C){255,255,255}, 255);
		for (j = 0; j < n; j++) for (i = 0; i < n; i++) if (l->qr[j][i]) box(x + (i + 2) * z, y + (j + 2) * z, z, z, 0, INK, 255);
		y += z * (n + 4) + 14;
	} else y = 170;
	center(320, y, l->qr_line[0], 18, SOFT);
	center(320, y + 26, l->qr_line[1], strlen(l->qr_line[1]) < 24 ? 44 : 18, CREAM);
	foot("B  Back");
}

void screen_draw(const Screen *s, const Link *l)
{
	memset(fb, 0, sizeof fb);
	switch (s->page) {
	case S_LOGIN: login(s, l); break;
	case S_CHAT: chat(s, l); break;
	case S_KEYS: keys(s); break;
	case S_INSTALL: installing(s, l); break;
	case S_ACCOUNT: account(s, l); break;
	default: picture(l);
	}
}
static int within(int x, int y, int a, int b, int w, int h) { return x >= a && x < a + w && y >= b && y < b + h; }
int screen_hit(const Screen *s, const Link *l, int x, int y)
{
	int i;
	if (s->page == S_KEYS) return ui_hit(PAGE_KEYS, x, y);
	if (s->page == S_CHAT) {
		for (i = 0; i < 3; i++) if (within(x, y, 40 + i * 190, 388, 180, 34)) return i;
		if (!l->nmsg) for (i = 0; i < IDEAS; i++) if (within(x, y, 40, 166 + i * 50, 560, 42)) return 10 + i;
	}
	if (s->page == S_INSTALL && !l->installing) for (i = 0; i < 2; i++) if (within(x, y, 40 + i * 290, 372, 270, 40)) return i;
	if (s->page == S_ACCOUNT) {
		for (i = 0; i < 2; i++) if (within(x, y, 40, 122 + i * 62, 560, 54)) return i;
		for (i = 0; i < 3; i++) if (within(x, y, 40, 252 + i * 44, 560, 38)) return 2 + i;
	}
	return -1;
}
