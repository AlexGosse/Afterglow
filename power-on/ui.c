/* Games power-on menu, GPL v2; see COPYING. */
#include "ui.h"
#include "art.h"
#define STEPS 8

struct rect { short x, y, w, h; };
#include "art_name.h"
static const struct rect tile[TILES] = TILE_RECTS;
static const struct rect cap = CAP_RECT;
static const unsigned char *const off[TILES] = { art_off0, art_off1, art_off2, art_off3 };
static const unsigned char *const on[TILES] = { art_on0, art_on1, art_on2, art_on3 };
static const unsigned char *const caps[CAPTIONS] = { art_cap0, art_cap1, art_cap2,
	art_cap3, art_cap4, art_cap5, art_cap6, art_cap7 };

/* Mixes images a and b into the screen; k runs from 0 (all a) to STEPS (all b). */
static void mix(const struct rect *r, const unsigned char *a, const unsigned char *b, int k)
{
	int y, i, n = r->w * 2;
	for (y = 0; y < r->h; y++) {
		unsigned char *d = ui_fb + ((r->y + y) * 640 + r->x) * 2;
		for (i = 0; i < n; i++, a++, b++)
			d[i] = (unsigned char)(*a + (*b - *a) * k / STEPS);
	}
	ui_flush(r->y, r->h);
}

void ui_caption(int n) { mix(&cap, caps[n], caps[n], 0); }

void ui_draw_all(int sel)
{
	int x, y, i;
	for (y = 0; y < 480; y++)
		for (x = 0; x < 1280; x++)
			ui_fb[y * 1280 + x] = art_rows[y * 4 + (x & 3)];
	for (i = 0; i < TILES; i++)
		mix(&tile[i], off[i], on[i], i == sel ? STEPS : 0);
	ui_caption(sel);
	ui_flush(0, 480);
}

void ui_change(int from, int to)
{
	int k;
	for (k = 1; k <= STEPS; k++) {
		ui_vsync();
		mix(&tile[from], on[from], off[from], k);
		mix(&tile[to], off[to], on[to], k);
	}
	ui_caption(to);
}

void ui_fade_out(void)
{
	int i, k;
	for (k = STEPS; k > 0; k--) {
		ui_vsync();
		for (i = 0; i < 640 * 480 * 2; i += 2) {
			ui_fb[i] = (unsigned char)(16 + (ui_fb[i] - 16) * (k - 1) / k);
			ui_fb[i + 1] = (unsigned char)(128 + (ui_fb[i + 1] - 128) * (k - 1) / k);
		}
		ui_flush(0, 480);
	}
}

void ui_black(void)
{
	int i;
	for (i = 0; i < 640 * 480 * 2; i += 2) {
		ui_fb[i] = 16;
		ui_fb[i + 1] = 128;
	}
	mix(&name, art_name, art_name, 0);
	ui_flush(0, 480);
}

/* sunset colors from top to bottom, the same as in the menu's own circle (splash() in home.cpp) */
void ui_circle(int step)
{
	static const signed char at[8][2] = { {0,-16}, {12,-12}, {16,0}, {12,12}, {0,16}, {-12,12}, {-16,0}, {-12,-12} };
	static const unsigned char dot[8][8] = { {0,2,6,8,8,6,2,0}, {2,8,8,8,8,8,8,2}, {6,8,8,8,8,8,8,6}, {8,8,8,8,8,8,8,8},
		{8,8,8,8,8,8,8,8}, {6,8,8,8,8,8,8,6}, {2,8,8,8,8,8,8,2}, {0,2,6,8,8,6,2,0} };
	static const unsigned char color[5][3] = { {193,81,158}, {166,87,178}, {142,107,190}, {120,132,186}, {112,167,152} };	/* Y, Cb, Cr */
	static const unsigned char row[8] = { 0, 1, 2, 3, 4, 3, 2, 1 };
	int i, x, y;
	for (i = 0; i < 8; i++) {
		const unsigned char *c = color[row[i]];
		int light = 256 - ((step - i) & 7) * 30;	/* the newest dot is the brightest */
		for (y = 0; y < 8; y++) {
			unsigned char *d = ui_fb + ((240 + at[i][1] - 4 + y) * 640 + 320 + at[i][0] - 4) * 2;
			for (x = 0; x < 8; x += 2, d += 4) {
				int a = light * dot[y][x], b = light * dot[y][x + 1];
				d[0] = (unsigned char)(16 + (c[0] - 16) * a / 2048);
				d[1] = (unsigned char)(128 + (c[1] - 128) * (a + b) / 4096);
				d[2] = (unsigned char)(16 + (c[0] - 16) * b / 2048);
				d[3] = (unsigned char)(128 + (c[2] - 128) * (a + b) / 4096);
			}
		}
	}
	ui_flush(216, 48);
}
