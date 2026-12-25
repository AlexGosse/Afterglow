/* Draws the pipes of pipes.h with the graphics chip, for programs that otherwise draw in 2D. GPL v2 or later. */
#ifndef PIPES_DRAW_H
#define PIPES_DRAW_H
#include <gccore.h>
#include <malloc.h>
#include <ogc/lwp_watchdog.h>
#include "pipes.h"

static inline void Pipes_Black(float z, float alpha)
{
	static const s16 at[4][2] = { { -160, -8 }, { 800, -8 }, { 800, 488 }, { -160, 488 } };
	int i;
	GX_Begin(GX_QUADS, GX_VTXFMT1, 4);
	for (i = 0; i < 4; i++) { GX_Position3f32(at[i][0], at[i][1], z); GX_Color4u8(0, 0, 0, (u8)(alpha * 255.f)); }
	GX_End();
}

/* One picture over all that is there. The projection is a flat one, 640 by 480, that sees from 0 to -deep; on a wide
 * TV narrow is .75, else 1. *room is made when it is first needed; 0 when there is no memory for it. */
static inline int Pipes_Draw(Pipes **room, float dt, float show, float deep, float narrow)
{
	Pipes *const p = *room ? *room : (*room = (Pipes *)memalign(32, sizeof(Pipes)));
	Mtx m;
	int i, k;
	if (!p) return 0;
	if (p->on != 1) Pipes_Start(p, (u32)gettime());
	Pipes_Step(p, dt);

	guMtxIdentity(m);
	GX_LoadPosMtxImm(m, GX_PNMTX0);
	GX_ClearVtxDesc();
	GX_SetVtxDesc(GX_VA_POS, GX_DIRECT);
	GX_SetVtxDesc(GX_VA_CLR0, GX_DIRECT);
	GX_SetVtxAttrFmt(GX_VTXFMT1, GX_VA_POS, GX_POS_XYZ, GX_F32, 0);
	GX_SetVtxAttrFmt(GX_VTXFMT1, GX_VA_CLR0, GX_CLR_RGBA, GX_RGBA8, 0);
	GX_SetNumChans(1);
	GX_SetNumTexGens(0);
	GX_SetNumTevStages(1);
	GX_SetTevOp(GX_TEVSTAGE0, GX_PASSCLR);
	GX_SetTevOrder(GX_TEVSTAGE0, GX_TEXCOORDNULL, GX_TEXMAP_NULL, GX_COLOR0A0);
	GX_SetBlendMode(GX_BM_BLEND, GX_BL_SRCALPHA, GX_BL_INVSRCALPHA, GX_LO_CLEAR);
	GX_SetCullMode(GX_CULL_NONE);
	GX_SetZMode(GX_TRUE, GX_ALWAYS, GX_TRUE);
	Pipes_Black(-.98f * deep, 1); /* as far away as it gets */
	GX_SetZMode(GX_TRUE, GX_LEQUAL, GX_TRUE);
	for (i = 0; i < p->keptCount + p->growingCount; i++) {
		const PipeCorner *c = i < p->keptCount ? p->kept[i] : p->growing[i - p->keptCount];
		GX_Begin(GX_TRIANGLESTRIP, GX_VTXFMT1, PIPES_CORNERS);
		for (k = 0; k < PIPES_CORNERS; k++, c++) {
			GX_Position3f32(320 + (c->x - 320) * narrow, c->y, (c->z * .9f - .95f) * deep);
			GX_Color4u8(c->r, c->g, c->b, 255);
		}
		GX_End();
	}
	GX_SetZMode(GX_FALSE, GX_ALWAYS, GX_FALSE);
	Pipes_Black(-.01f * deep, 1 - p->light * show);
	return 1;
}
#endif
