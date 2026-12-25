/* The sky (waves.h) and the resting screen (calm.h) are the ones of the start menu. GPL v2 or later. */
#include <gccore.h>
#include <ogc/lwp_watchdog.h>
#include <malloc.h>
#include <string.h>
#include <stdlib.h>
#include "ui.h"
#include "look.h"
#include "waves.h"
#include "calm.h"
#include "sound.h"
#include "pipes_draw.h"
#define WORD_W 208
#define WORD_H 40
#define HAND 16
int look_dx, look_dy;
static GXRModeObj *mode;
static void *xfb[2];
static int cur, sized;
static u8 *fifo, *page, *word, *hand;
static Calm calm;
static Pipes *pipes;
static float from;
static u64 last;
static int moved_x = -1000, moved_y = -1000;

/* a part of fb as a texture: tiles of 4x4, first alpha and red, then green and blue */
static void upload(u8 *to, int w, int h)
{
	int x, y, i, j;
	u8 *d = to;
	for (y = 0; y < h; y += 4)
		for (x = 0; x < w; x += 4, d += 64)
			for (j = 0; j < 4; j++) {
				const u8 *s = fb[y + j][x];
				for (i = 0; i < 4; i++, s += 4) {
					u8 *p = d + (j * 4 + i) * 2;
					p[0] = s[3]; p[1] = s[0]; p[32] = s[1]; p[33] = s[2];
				}
			}
	DCFlushRange(to, w * h * 4);
}
void look_layer(void)
{
	GX_DrawDone();
	upload(page, W, H);
	GX_InvalidateTexAll();
}

void look_init(GXRModeObj *m, void *first, void *second)
{
	Mtx44 p;
	Mtx id;
	GXColor black = {0, 0, 0, 255};
	mode = m; xfb[0] = first; xfb[1] = second;
	fifo = MEM_K0_TO_K1(memalign(32, 256 * 1024));
	page = memalign(32, W * H * 4); word = memalign(32, WORD_W * WORD_H * 4); hand = memalign(32, HAND * HAND * 4);
	memset(fifo, 0, 256 * 1024);
	GX_Init(fifo, 256 * 1024);
	GX_SetCopyClear(black, 0x00FFFFFF);
	GX_SetDispCopyYScale(GX_GetYScaleFactor(mode->efbHeight, mode->xfbHeight));
	GX_SetScissor(0, 0, mode->fbWidth, mode->efbHeight);
	GX_SetDispCopySrc(0, 0, mode->fbWidth, mode->efbHeight);
	GX_SetDispCopyDst(mode->fbWidth, mode->xfbHeight);
	GX_SetCopyFilter(mode->aa, mode->sample_pattern, GX_TRUE, mode->vfilter);
	GX_SetFieldMode(mode->field_rendering, mode->viHeight == 2 * mode->xfbHeight ? GX_ENABLE : GX_DISABLE);
	GX_SetPixelFmt(GX_PF_RGB8_Z24, GX_ZC_LINEAR);
	GX_SetDispCopyGamma(GX_GM_1_0);
	GX_SetCullMode(GX_CULL_NONE);
	GX_SetZMode(GX_FALSE, GX_ALWAYS, GX_FALSE);
	GX_SetColorUpdate(GX_TRUE);
	GX_SetAlphaUpdate(GX_FALSE);
	GX_SetViewport(0, 0, mode->fbWidth, mode->efbHeight, 0, 1);
	guOrtho(p, 0, H, 0, W, 0, 10);
	GX_LoadProjectionMtx(p, GX_ORTHOGRAPHIC);
	guMtxIdentity(id);
	GX_LoadPosMtxImm(id, GX_PNMTX0);
	GX_SetNumChans(1);
	GX_SetChanCtrl(GX_COLOR0A0, GX_DISABLE, GX_SRC_VTX, GX_SRC_VTX, GX_LIGHTNULL, GX_DF_NONE, GX_AF_NONE);
	GX_SetNumTevStages(1);
	GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_POS, GX_POS_XY, GX_F32, 0);
	GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_CLR0, GX_CLR_RGBA, GX_RGBA8, 0);
	GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_TEX0, GX_TEX_ST, GX_F32, 0);
	GX_SetTexCoordGen(GX_TEXCOORD0, GX_TG_MTX2x4, GX_TG_TEX0, GX_IDENTITY);
	{ ui_word(); upload(word, WORD_W, WORD_H); ui_hand(); upload(hand, HAND, HAND);
	  last = gettime(); Calm_Init(&calm, (u32)last, WORD_W, WORD_H); }
	from = Calm_Random(&calm) * 1000.f;
}

static void strip(const WaveCorner *c)
{
	int i;
	GX_Begin(GX_TRIANGLESTRIP, GX_VTXFMT0, WAVES_CORNERS);
	for (i = 0; i < WAVES_CORNERS; i++, c++) { GX_Position2f32(c->x, c->y); GX_Color4u8(c->r, c->g, c->b, c->a); }
	GX_End();
}
static void plain(void)
{
	GX_ClearVtxDesc();
	GX_SetVtxDesc(GX_VA_POS, GX_DIRECT);
	GX_SetVtxDesc(GX_VA_CLR0, GX_DIRECT);
	GX_SetNumTexGens(0);
	GX_SetTevOp(GX_TEVSTAGE0, GX_PASSCLR);
	GX_SetTevOrder(GX_TEVSTAGE0, GX_TEXCOORDNULL, GX_TEXMAP_NULL, GX_COLOR0A0);
}
static void corner(float x, float y, u8 r, u8 g, u8 b, u8 a, float u, float v)
{
	GX_Position2f32(x, y); GX_Color4u8(r, g, b, a);
	if (u >= 0) GX_TexCoord2f32(u, v);
}
static void tinted(void *data, float x, float y, int w, int h, u8 r, u8 g, u8 b, u8 a)
{
	GXTexObj t;
	GX_InitTexObj(&t, data, w, h, GX_TF_RGBA8, GX_CLAMP, GX_CLAMP, GX_FALSE);
	GX_LoadTexObj(&t, GX_TEXMAP0);
	GX_ClearVtxDesc();
	GX_SetVtxDesc(GX_VA_POS, GX_DIRECT);
	GX_SetVtxDesc(GX_VA_CLR0, GX_DIRECT);
	GX_SetVtxDesc(GX_VA_TEX0, GX_DIRECT);
	GX_SetNumTexGens(1);
	GX_SetTevOp(GX_TEVSTAGE0, GX_MODULATE);
	GX_SetTevOrder(GX_TEVSTAGE0, GX_TEXCOORD0, GX_TEXMAP0, GX_COLOR0A0);
	GX_Begin(GX_QUADS, GX_VTXFMT0, 4);
	corner(x, y, r, g, b, a, 0, 0); corner(x + w, y, r, g, b, a, 1, 0); corner(x + w, y + h, r, g, b, a, 1, 1); corner(x, y + h, r, g, b, a, 0, 1);
	GX_End();
}
static void picture(void *data, float x, float y, int w, int h) { tinted(data, x, y, w, h, 255, 255, 255, 255); }

int look_frame(int input, int busy, int pointer, int x, int y)
{
	static WaveCorner c[WAVES_CORNERS];
	const u64 now = gettime();
	const float dt = ticks_to_microsecs(now - last) / 1000000.f, light = .6f * calm.tint; /* pages with much text are darker */
	int i, woke;
	last = now;
	if (pointer && (abs(x + look_dx - moved_x) > CALM_MOVED || abs(y + look_dy - moved_y) > CALM_MOVED)) {
		moved_x = x + look_dx; moved_y = y + look_dy; input = 1;
	}
	woke = Calm_Step(&calm, dt, input || busy) && input;
	look_dx = calm.dx; look_dy = calm.dy;
	sound_rest(calm.idle >= CALM_AFTER);

	if (!sized) { GX_InvVtxCache(); GX_InvalidateTexAll(); sized = 1; }
	plain();
	GX_SetBlendMode(GX_BM_BLEND, GX_BL_SRCALPHA, GX_BL_INVSRCALPHA, GX_LO_CLEAR);
	if (calm.dark < 1) {
		for (i = 0; i < WAVES_SKY; i++) { Waves_Sky(i, from + calm.time, light, c); strip(c); }
		GX_SetBlendMode(GX_BM_BLEND, GX_BL_SRCALPHA, GX_BL_ONE, GX_LO_CLEAR);
		for (i = 0; i < WAVES_LIGHT; i++) { Waves_Ribbon(i, from + calm.time, light, c); strip(c); }
		GX_SetBlendMode(GX_BM_BLEND, GX_BL_SRCALPHA, GX_BL_INVSRCALPHA, GX_LO_CLEAR);
		picture(page, look_dx, look_dy, W, H);
		if (pointer) picture(hand, x + look_dx - HAND / 2, y + look_dy - HAND / 2, HAND, HAND);
	}
	if (calm.dark > 0) {
		plain();
		GX_Begin(GX_QUADS, GX_VTXFMT0, 4);
		corner(0, 0, 0, 0, 0, calm.dark * 255, -1, 0); corner(W, 0, 0, 0, 0, calm.dark * 255, -1, 0); corner(W, H, 0, 0, 0, calm.dark * 255, -1, 0); corner(0, H, 0, 0, 0, calm.dark * 255, -1, 0);
		GX_End();
		/* the pipes only on the black screen; without memory for them the logo stays */
		if (!calm.pipes || (calm.dark >= 1 && !Pipes_Draw(&pipes, dt, calm.show, 10, 1))) {
			tinted(word, calm.x, calm.y, WORD_W, WORD_H, Calm_Color(&calm, 0), Calm_Color(&calm, 1), Calm_Color(&calm, 2), calm.dark * calm.show * 255);
			if (pipes) pipes->on = 0;
		}
	}
	GX_DrawDone();
	cur ^= 1;
	GX_CopyDisp(xfb[cur], GX_TRUE);
	GX_DrawDone();
	VIDEO_SetNextFramebuffer(xfb[cur]);
	VIDEO_Flush();
	VIDEO_WaitVSync();
	return woke;
}
void look_stop(void)
{
	sound_stop();
	GX_DrawDone();
	GX_AbortFrame();
}
