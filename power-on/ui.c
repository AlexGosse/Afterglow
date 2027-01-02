/* Games power-on menu, GPL v2; see COPYING. */
#include "ui.h"
#include "art.h"
#define STEPS 8

struct rect { short x, y, w, h; };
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
	ui_flush(0, 480);
}
