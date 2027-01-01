/**
 * glN64_GX - VI.cpp
 * Copyright (C) 2003 Orkin
 * Copyright (C) 2008, 2009 sepp256 (Port to Wii/Gamecube/PS3)
 *
 * glN64 homepage: http://gln64.emulation64.com
 * Wii64 homepage: http://www.emulatemii.com
 * email address: sepp256@gmail.com
 *
**/

#ifdef __GX__
#include <stdio.h>
#include <gccore.h>
#include <malloc.h>
#include <ogc/lwp_heap.h>
#include "../gui/DEBUG.h"
#include "../main/timers.h"
#include "../main/wii64config.h"
//#include "Textures.h"
#endif // __GX__

#include <math.h>
#include "glN64.h"
#include "Types.h"
#include "VI.h"
#include "OpenGL.h"
#include "N64.h"
#include "gSP.h"
#include "gDP.h"
#include "RSP.h"
#include "FrameBuffer.h"
#include "Debug.h"
#include "F3D.h"
#ifdef __GX__
#include "Textures.h"
#endif // __GX__

VIInfo VI;

extern GXRModeObj *vmode, *rmode;
extern int GX_xfb_offset;

#ifdef __GX__
char printToScreen;
char showFPSonScreen;
char renderCpuFramebuffer;

/*bool updateDEBUGflag;
bool new_fb;
unsigned int* xfb[2];
int which_fb;*/
#endif // __GX__

static u32 widthPrev = 0;

void VI_UpdateSize()
{
	f32 xScale = _FIXED2FLOAT( _SHIFTR( *REG.VI_X_SCALE, 0, 12 ), 10 );
	//f32 xOffset = _FIXED2FLOAT( _SHIFTR( *REG.VI_X_SCALE, 16, 12 ), 10 );

	f32 yScale = _FIXED2FLOAT( _SHIFTR( *REG.VI_Y_SCALE, 0, 12 ), 10 );
	//f32 yOffset = _FIXED2FLOAT( _SHIFTR( *REG.VI_Y_SCALE, 16, 12 ), 10 );

	u32 hEnd = _SHIFTR( *REG.VI_H_START, 0, 10 );
	u32 hStart = _SHIFTR( *REG.VI_H_START, 16, 10 );

	u32 vEnd = _SHIFTR( *REG.VI_V_START, 0, 10 );
	u32 vStart = _SHIFTR( *REG.VI_V_START, 16, 10 );

	u32 width = _SHIFTR( *REG.VI_WIDTH, 0, 12 );
	VI.width = hEnd == hStart ? width : lrint(abs((long)(hEnd - hStart)) * xScale / 2) * 2;
	
	yScale *= width  / VI.width;
	vEnd   += vStart % 2;
	vStart += vEnd   % 2;
	vStart  = vStart / 2 - 1;
	vEnd    = vEnd   / 2 + 1;

	VI.height = lrint(abs((long)(vEnd - vStart)) * yScale / 2) * 2;

	if (VI.width == 0) VI.width = 320;
	if (VI.height == 0) VI.height = 240;

	if (VI.width != widthPrev)
	{
		if (widthPrev != 0)
		{
			FrameBuffer_RemoveBuffersOfWidth( widthPrev );
			FrameBuffer_RemoveBuffersOfWidth( VI.width );
		}

		widthPrev = VI.width;
	}
}


extern "C" void gfx_vertical(void);

void VI_UpdateScreen()
{
	gfx_vertical();
	if (GBI.current && GBI.current->type == F3DGOLDEN) {
		F3DGOLDEN_NewFrame();
	}

	if (renderCpuFramebuffer || (RSP.DList == 0))
	{
		//Only render N64 framebuffer in RDRAM and not EFB
		VI_GX_cleanUp();
		VI_GX_renderCpuFramebuffer();
		N64_Picture();
	}
	else if (OGL.frameBufferTextures)
	{
		FrameBuffer *current = FrameBuffer_FindBuffer( *REG.VI_ORIGIN );

		if ((*REG.VI_ORIGIN != VI.lastOrigin) || ((current) && current->changed))
		{
			FrameBuffer_IncrementVIcount();
			if (gDP.colorImage.changed)
			{
				FrameBuffer_SaveBuffer( gDP.colorImage.address, gDP.colorImage.size, gDP.colorImage.width, gDP.colorImage.height );
				gDP.colorImage.changed = FALSE;
			}

			FrameBuffer_RenderBuffer( *REG.VI_ORIGIN );

			//Draw DEBUG to screen
			VI_GX_cleanUp();
			//Copy EFB->XFB
			N64_Picture();

			//Restore current EFB
			FrameBuffer_RestoreBuffer( gDP.colorImage.address, gDP.colorImage.size, gDP.colorImage.width );

			gDP.colorImage.changed = FALSE;
			VI.lastOrigin = *REG.VI_ORIGIN;
		}
	}
	else
	{
		if (gSP.changed & CHANGED_COLORBUFFER)
		{
			VI_GX_cleanUp();
			N64_Picture();
			gSP.changed &= ~CHANGED_COLORBUFFER;
		}
	}
}

#ifdef __GX__
void VI_GX_init() {
	VI.updateOSD = true;
	VI.EFBcleared = true;
	VI.copy_fb = false;
}

void VI_GX_cleanUp()
{
	GX_SetNumTevStages(1);
	GX_SetTevOp(GX_TEVSTAGE0,GX_MODULATE);

	GX_SetFog(GX_FOG_NONE,0,1,0,1,(GXColor){0,0,0,255});
	GX_SetViewport((f32) OGL.GXorigX,(f32) OGL.GXorigY,(f32) OGL.GXwidth,(f32) OGL.GXheight, 0.0f, 1.0f);
	GX_SetCoPlanar(GX_DISABLE);
	GX_SetClipMode(GX_CLIP_ENABLE);
	GX_SetScissor((u32) 0,(u32) 0,(u32) OGL.width,(u32) OGL.height);
	GX_SetAlphaCompare(GX_ALWAYS,0,GX_AOP_AND,GX_ALWAYS,0);
	GX_SetZCompLoc(GX_TRUE);	// Do Z-compare before texturing.
}

extern heap_cntrl* GXtexCache;

void VI_GX_renderCpuFramebuffer()
{
	//Only render N64 framebuffer in RDRAM and not EFB drawn by glN64
	if (!(*REG.VI_STATUS & 3)) //bpp != 16 or 32
	{
#ifdef SHOW_DEBUG
		sprintf(txtbuffer,"VI (CpuFramebuffer): No bits per pixel specified");
		DEBUG_print(txtbuffer,DBG_VIINFO); 
#endif
		return; 
	}
	if (!*REG.VI_H_START)
	{
#ifdef SHOW_DEBUG
		sprintf(txtbuffer,"VI (CpuFramebuffer): VI_H_START_REG is NULL");
		DEBUG_print(txtbuffer,DBG_VIINFO); 
#endif
		return; 
	}
	VI_UpdateSize();
	u32 FBtexW = (VI.width + 3) & ~3;
	u32 FBtexH = (VI.height + 3) & ~3;

	//Init texture cache heap if not yet inited
	if(!GXtexCache)
	{
		GXtexCache = (heap_cntrl*)malloc(sizeof(heap_cntrl));
#ifdef HW_RVL
		__lwp_heap_init(GXtexCache, TEXCACHE_LO,GX_TEXTURE_CACHE_SIZE, 32);
#else //HW_RVL
		__lwp_heap_init(GXtexCache, memalign(32,GX_TEXTURE_CACHE_SIZE),GX_TEXTURE_CACHE_SIZE, 32);
#endif //!HW_RVL
#ifdef SHOW_DEBUG
		DEBUG_registerHeap(GXtexCache, "TEX");
#endif
	}
	u16* FBtex = (u16*) __lwp_heap_allocate(GXtexCache,FBtexW*FBtexH*2+32);
	while (!FBtex && TextureCache_FreeOneTexture())
		FBtex = (u16*) __lwp_heap_allocate(GXtexCache,FBtexW*FBtexH*2+32);

	if (!FBtex)
	{
#ifdef SHOW_DEBUG
		sprintf(txtbuffer,"VI (CpuFramebuffer): out of texture cache");
		DEBUG_print(txtbuffer,DBG_VIINFO);
#endif
		return;
	}
	GXTexObj	FBtexObj;

	//N64 Framebuffer is in RGB5A1 format, so shift by 1 and retile.
	GX_RedirectWriteGatherPipe(FBtex);

	u32 address = RSP_SegmentToPhysical( *REG.VI_ORIGIN );
	u32 stride = *REG.VI_WIDTH * 2;

	if (*REG.VI_V_CURRENT_LINE & 1)
		address -= stride;

	u8 *src1 = &RDRAM[address - 8];
	u8 *src2 = src1 + stride;
	u8 *src3 = src2 + stride;
	u8 *src4 = src3 + stride;

	int rowpitch = stride * 4 - (FBtexW * 2);
	int rows = FBtexH >> 2;

	while (rows--) {
		int tiles = FBtexW >> 2;

		do {
			__asm__ volatile(
				"lwzu    0, 8(%0) \n"
				"lwz     3, 4(%0) \n"
				"lwzu    4, 8(%1) \n"
				"lwz     5, 4(%1) \n"
				"lwzu    6, 8(%2) \n"
				"lwz     7, 4(%2) \n"
				"lwzu    8, 8(%3) \n"
				"lwz     9, 4(%3) \n"

				"rotrwi  0, 0, 1 \n"
				"rotrwi  3, 3, 1 \n"
				"rotrwi  4, 4, 1 \n"
				"rotrwi  5, 5, 1 \n"
				"rotrwi  6, 6, 1 \n"
				"rotrwi  7, 7, 1 \n"
				"rotrwi  8, 8, 1 \n"
				"rotrwi  9, 9, 1 \n"

				"or  0, 0, %4 \n"
				"or  3, 3, %4 \n"
				"or  4, 4, %4 \n"
				"or  5, 5, %4 \n"
				"or  6, 6, %4 \n"
				"or  7, 7, %4 \n"
				"or  8, 8, %4 \n"
				"or  9, 9, %4 \n"

				"stw     0, 0(%5) \n"
				"stw     3, 0(%5) \n"
				"stw     4, 0(%5) \n"
				"stw     5, 0(%5) \n"
				"stw     6, 0(%5) \n"
				"stw     7, 0(%5) \n"
				"stw     8, 0(%5) \n"
				"stw     9, 0(%5) \n"
				: "+b" (src1), "+b" (src2), "+b" (src3), "+b" (src4)
				: "r" (0x80008000), "b" (wgPipe)
				: "r0", "r3", "r4", "r5", "r6", "r7", "r8", "r9",
				  "memory");
		} while (--tiles);

		src1 += rowpitch;
		src2 += rowpitch;
		src3 += rowpitch;
		src4 += rowpitch;
	}

	GX_RestoreWriteGatherPipe();

	//Initialize texture
	GX_InvalidateTexAll();
	GX_InitTexObj(&FBtexObj, FBtex, FBtexW, FBtexH, GX_TF_RGB5A3, GX_CLAMP, GX_CLAMP, GX_FALSE); 
	GX_LoadTexObj(&FBtexObj, GX_TEXMAP0);

	GX_SetBlendMode(GX_BM_NONE, GX_BL_ONE, GX_BL_ZERO, GX_LO_CLEAR); 
	GX_SetAlphaCompare(GX_ALWAYS,0,GX_AOP_AND,GX_ALWAYS,0);
	GX_SetZMode(GX_DISABLE,GX_ALWAYS,GX_FALSE);
	GX_SetCullMode (GX_CULL_NONE);
	GX_SetFog(GX_FOG_NONE,0.1,1.0,0.0,1.0,(GXColor) {0,0,0,255});

	Mtx44 GXprojection;
	guOrtho(GXprojection, 0, 480, 0, 640, 0.0f, 1.0f);
	GX_LoadProjectionMtx(GXprojection, GX_ORTHOGRAPHIC); 
	Mtx	GXmodelViewIdent;
	guMtxIdentity(GXmodelViewIdent);
	GX_LoadPosMtxImm(GXmodelViewIdent,GX_PNMTX0);
	GX_SetViewport((f32) OGL.GXorigX,(f32) OGL.GXorigY,(f32) OGL.GXwidth,(f32) OGL.GXheight, 0.0f, 1.0f);
	GX_SetScissor((u32) 0,(u32) 0,(u32) OGL.width,(u32) OGL.height);	//Set to the same size as the viewport.

	float u1, v1;

	u1 = (float)VI.width / (float)FBtexW;
	v1 = (float)VI.height / (float)FBtexH;

	//set vertex description
	OGL_ClearVtxDesc();
	GX_SetVtxDesc(GX_VA_PTNMTXIDX, GX_PNMTX0);
	GX_SetVtxDesc(GX_VA_TEX0MTXIDX, GX_TEXMTX0);
	GX_SetVtxDesc(GX_VA_POS, GX_DIRECT);
	GX_SetVtxDesc(GX_VA_TEX0, GX_DIRECT);
	//set vertex attribute formats
	GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_POS, GX_POS_XY, GX_F32, 0);
	GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_TEX0, GX_TEX_ST, GX_F32, 0);

	//enable textures
	GX_SetNumChans (0);
	GX_SetNumTexGens (1);
	GX_SetTexCoordGen(GX_TEXCOORD0, GX_TG_MTX2x4, GX_TG_TEX0, GX_IDENTITY);
	GX_SetNumTevStages (1);
	GX_SetTevOrder (GX_TEVSTAGE0, GX_TEXCOORD0, GX_TEXMAP0, GX_COLOR0A0);
	GX_SetTevOp (GX_TEVSTAGE0, GX_REPLACE);

	GX_Begin(GX_QUADS, GX_VTXFMT0, 4);
		GX_Position2f32( 0.0f, 0.0f );
		GX_TexCoord2f32( 0.0f, 0.0f );
		GX_Position2f32( 640.0f, 0.0f );
		GX_TexCoord2f32( u1, 0.0f );
		GX_Position2f32( 640.0f, 480.0f );
		GX_TexCoord2f32( u1, v1 );
		GX_Position2f32( 0.0f, 480.0f );
		GX_TexCoord2f32( 0.0f, v1 );
	GX_End();

	__lwp_heap_free(GXtexCache, FBtex);
}

#endif // __GX__
