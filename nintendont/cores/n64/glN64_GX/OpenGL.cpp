/**
 * glN64_GX - OpenGL.cpp
 * Copyright (C) 2003 Orkin
 * Copyright (C) 2008, 2009, 2010 sepp256 (Port to Wii/Gamecube/PS3)
 *
 * glN64 homepage: http://gln64.emulation64.com
 * Wii64 homepage: http://www.emulatemii.com
 * email address: sepp256@gmail.com
 *
**/

#include <gccore.h>
extern "C" {
#include "../main/gamehacks.h"
}
#include "../gui/DEBUG.h"
#include <math.h>
#include "3DMath.h"
#include <malloc.h>

# include "../main/winlnxdefs.h"
#define GL_GLEXT_PROTOTYPES
#define __WIN32__
#include "gl.h" 
#include "glext.h"
#undef __WIN32__
//# include <GL/gl.h>
//# include <GL/glext.h>
# include <string.h>
# include <time.h>
# include <stdlib.h>

# ifndef min
#  define min(a,b) ((a) < (b) ? (a) : (b))
# endif
# ifndef max
#  define max(a,b) ((a) > (b) ? (a) : (b))
# endif
# define timeGetTime() time(NULL)

#include <math.h>
#include <stdio.h>
#include "glN64.h"
#include "OpenGL.h"
#include "Types.h"
#include "N64.h"
#include "gSP.h"
#include "gDP.h"
#include "Textures.h"
#include "Combiner.h"
#include "VI.h"

#ifndef GL_BGR
#define GL_BGR GL_BGR_EXT
#endif

extern char glN64_useFrameBufferTextures;
extern char glN64_use2xSaiTextures;

GLInfo OGL;

extern GXRModeObj *vmode, *rmode;

BOOL isExtensionSupported( const char *extension )
{
	return FALSE;
}

void OGL_InitExtensions()
{
	if ((OGL.NV_register_combiners = isExtensionSupported( "GL_NV_register_combiners" )))
	{
	}

	if ((OGL.ARB_multitexture = isExtensionSupported( "GL_ARB_multitexture" )))
	{
	}
	OGL.maxTextureUnits = 8;
	OGL.ARB_multitexture = TRUE;

	if ((OGL.EXT_fog_coord = isExtensionSupported( "GL_EXT_fog_coord" )))
	{
	}

	if ((OGL.EXT_secondary_color = isExtensionSupported( "GL_EXT_secondary_color" )))
	{
	}

	OGL.ARB_texture_env_combine = isExtensionSupported( "GL_ARB_texture_env_combine" );
	OGL.ARB_texture_env_crossbar = isExtensionSupported( "GL_ARB_texture_env_crossbar" );
	OGL.EXT_texture_env_combine = isExtensionSupported( "GL_EXT_texture_env_combine" );
	OGL.ATI_texture_env_combine3 = isExtensionSupported( "GL_ATI_texture_env_combine3" );
	OGL.ATIX_texture_env_route = isExtensionSupported( "GL_ATIX_texture_env_route" );
	OGL.NV_texture_env_combine4 = isExtensionSupported( "GL_NV_texture_env_combine4" );;
}

void OGL_InitStates()
{
	// TODO: Init GX variables here...

	srand( timeGetTime() );

	for (int i = 0; i < 32; i++)
	{
		for (int j = 0; j < 8; j++)
			for (int k = 0; k < 128; k++)
				OGL.stipplePattern[i][j][k] =((i > (rand() >> 10)) << 7) |
											((i > (rand() >> 10)) << 6) |
											((i > (rand() >> 10)) << 5) |
											((i > (rand() >> 10)) << 4) |
											((i > (rand() >> 10)) << 3) |
											((i > (rand() >> 10)) << 2) |
											((i > (rand() >> 10)) << 1) |
											((i > (rand() >> 10)) << 0);
	}

	OGL_SwapBuffers();
}

void OGL_UpdateScale()
{
	OGL.scaleX = OGL.width / (float)VI.width;
	OGL.scaleY = OGL.height / (float)VI.height;
	OGL.GXscaleX = (float)OGL.GXwidth / (float)VI.width;
	OGL.GXscaleY = (float)OGL.GXheight / (float)VI.height;
}

void OGL_ResizeWindow()
{
	// This is mainly initializing OGL.heightOffset because I don't think it's inited otherwise.
	OGL.fullscreen = true;
	OGL.fullscreenWidth = 640;
	OGL.fullscreenHeight = 480;
	OGL.windowedWidth = 640;
	OGL.windowedHeight = 480;
	OGL.heightOffset = 0;

}

bool OGL_Start()
{
	//Set 'window height' to efb dimensions
	OGL.width = rmode->fbWidth;
	OGL.height = rmode->efbHeight;

	//Reset gDP and combiner colors between ROMs. This fixes fillColor when changing ROMs.
	combiner.vertex.color = ZERO;
	combiner.vertex.secondaryColor = ZERO;
	combiner.vertex.alpha = ZERO;
	gDP.primColor.m = 0;
	gDP.primColor.r = 0.0f;
	gDP.primColor.g = 0.0f;
	gDP.primColor.b = 0.0f;
	gDP.primColor.a = 0.0f;
	gDP.primColor.l = 0.0f;
	gDP.envColor.r = 0.0f;
	gDP.envColor.g = 0.0f;
	gDP.envColor.b = 0.0f;
	gDP.envColor.a = 0.0f;
	gDP.fogColor.r = 0.0f;
	gDP.fogColor.g = 0.0f;
	gDP.fogColor.b = 0.0f;
	gDP.fogColor.a = 0.0f;
	gDP.blendColor.r = 0.0f;
	gDP.blendColor.g = 0.0f;
	gDP.blendColor.b = 0.0f;
	gDP.blendColor.a = 0.0f;
	gDP.fillColor.r = 0.0f;
	gDP.fillColor.g = 0.0f;
	gDP.fillColor.b = 0.0f;
	gDP.fillColor.a = 0.0f;
	gDP.fillColor.z = 0.0f;
	gDP.fillColor.dz = 0.0f;
	gDP.primDepth.z = 0.0f;
	gDP.primDepth.deltaZ = 0.0f;
	OGL_InitExtensions();
	OGL_InitStates();

	TextureCache_Init();
	FrameBuffer_Init();
	Combiner_Init();

	gSP.changed = gDP.changed = 0xFFFFFFFF;
	OGL_UpdateScale();

	return TRUE;
}

void OGL_Stop()
{
	Combiner_Destroy();
	FrameBuffer_Destroy();
	TextureCache_Destroy();

}

void OGL_UpdateCullFace()
{
	if (gSP.geometryMode & G_CULL_BOTH)
	{
		if (gSP.geometryMode & G_CULL_BACK)
			GX_SetCullMode (GX_CULL_FRONT);	// GC vertex winding is backwards.
		else
			GX_SetCullMode (GX_CULL_BACK);	// GC vertex winding is backwards.
	}
	else
		GX_SetCullMode (GX_CULL_NONE);
}

void OGL_UpdateViewport()
{
	const f32 GXfarZ = OGL.GXpolyOffset ? (gSP.viewport.farz - GXpolyOffsetFactor) : gSP.viewport.farz;
	const f32 GXnearZ = GXviewportNearZ(gSP.viewport.nearz, GXfarZ);
	GX_SetViewport((f32) (OGL.GXorigX + gSP.viewport.x * OGL.GXscaleX),(f32) (OGL.GXorigY + gSP.viewport.y * OGL.GXscaleY),
		(f32) (gSP.viewport.width * OGL.GXscaleX),(f32) (gSP.viewport.height * OGL.GXscaleY), GXnearZ, GXfarZ);
}

void OGL_UpdateDepthUpdate()
{
	//This should now be taken care of in OGL_UpdateStates()
}

int OGL_rects;

void OGL_LeaveRects()
{
	if (!OGL_rects)
		return;
	OGL_rects = OGL_RECTS_NONE;
	OGL.GXupdateFog = true;
	gDP.changed |= CHANGED_SCISSOR;
	OGL_UpdateCullFace();
	OGL_UpdateViewport();
}

static void updateStates();

void OGL_UpdateStates()
{
	OGL_LeaveRects();
	updateStates();
}

// OGL_UpdateStates() for a rectangle of this kind. Returns whether the last
// one left everything as it has to be. Otherwise all but the vertex layout and
// the scissor is set here.
static bool enterRects( int kind )
{
	if (gSP.changed & (CHANGED_GEOMETRYMODE | CHANGED_VIEWPORT))
		OGL_rects = OGL_RECTS_LOST;
	const bool sameFog = !OGL.GXupdateFog && !(gDP.changed & CHANGED_FOGCOLOR);
	// Filled rectangles ignore the scissor, and leave it marked as changed.
	if (kind == OGL_RECTS_FILL && OGL_rects == OGL_RECTS_FILL)
		gDP.changed &= ~CHANGED_SCISSOR;
	if (kind == OGL_RECTS_FILL && OGL_rects > OGL_RECTS_FILL)
		OGL.GXupdateFog = true;
	updateStates();
	const int last = OGL_rects;
	if (last == OGL_RECTS_NONE || last == OGL_RECTS_LOST)
	{
		GX_SetCullMode (GX_CULL_NONE);
		Mtx44 GXprojection;
		guOrtho(GXprojection, 0, VI.height, 0, VI.width, 1.0f, -1.0f);
		GX_LoadProjectionMtx(GXprojection, GX_ORTHOGRAPHIC);
		GX_LoadPosMtxImm(OGL.GXmodelViewIdent,GX_PNMTX0);
		GX_SetViewport((f32) OGL.GXorigX,(f32) OGL.GXorigY,(f32) OGL.GXwidth,(f32) OGL.GXheight, 0.0f, 1.0f);
	}
	// With fog a texture would come out too dark (Link's subscreen). N64
	// rectangles have none, and there is no fog per vertex here.
	if (kind == OGL_RECTS_TEXTURED && (last != kind || !sameFog))
		GX_SetFog(GX_FOG_NONE, 0.1f, 1.0f, 0.0f, 1.0f, (GXColor){0, 0, 0, 255});
	return last == kind;
}

static void updateStates()
{
	if (OGL.GXclearColorBuffer || OGL.GXclearDepthBuffer)
		OGL_GXclearEFB();

	if (gSP.changed & CHANGED_GEOMETRYMODE)
	{
		OGL_UpdateCullFace();
		if ((gSP.geometryMode & G_FOG) && OGL.fog)
			OGL.GXfogType = GX_FOG_ORTHO_LIN;
		else
			OGL.GXfogType = GX_FOG_NONE;
		OGL.GXupdateFog = true;

		gSP.changed &= ~CHANGED_GEOMETRYMODE;
	}

	//Zbuffer settings
	static u8 GXenableZmode, GXZfunc = GX_ALWAYS, GXZupdate = GX_FALSE;
	if (((gSP.geometryMode & G_ZBUFFER) || (gDP.otherMode.depthSource == G_ZS_PRIM)) &&
	    gDP.otherMode.cycleType <= G_CYC_2CYCLE)
		GXenableZmode = GX_ENABLE;
	else
		GXenableZmode = GX_DISABLE;

	if (gDP.changed & CHANGED_RENDERMODE)
	{
		if (gDP.otherMode.depthCompare)
//			glDepthFunc( GL_LEQUAL );
			GXZfunc = GX_LEQUAL;
		else
//			glDepthFunc( GL_ALWAYS );
			GXZfunc = GX_ALWAYS;

//		OGL_UpdateDepthUpdate();
		if (gDP.otherMode.depthUpdate)
//			glDepthMask( TRUE );
			GXZupdate = GX_TRUE;
		else
//			glDepthMask( FALSE );
			GXZupdate = GX_FALSE;

		if ((gDP.otherMode.depthMode == ZMODE_DEC) && !OGL.GXpolyOffset)
		{
			OGL.GXpolyOffset = true;
			OGL.GXupdateMtx = true;
		}
		else if (!(gDP.otherMode.depthMode == ZMODE_DEC) && OGL.GXpolyOffset)
		{
			OGL.GXpolyOffset = false;
			OGL.GXupdateMtx = true;
		}
	}
	GX_SetZMode(GXenableZmode,GXZfunc,GXZupdate);

	//GX alpha compare update

	if ((gDP.changed & CHANGED_ALPHACOMPARE) || (gDP.changed & CHANGED_RENDERMODE))
	{
		u8 GXalphaFunc, GXalphaRef;
//		u8 GXZcompLoc = GX_FALSE; //do Z compare after texturing (GX_FALSE)
		OGL.GXuseAlphaCompare = true;
		// Enable alpha test for threshold mode
		if ((gDP.otherMode.alphaCompare == G_AC_THRESHOLD) && !(gDP.otherMode.alphaCvgSel))
		{
//			glEnable( GL_ALPHA_TEST );
//			glAlphaFunc( (gDP.blendColor.a > 0.0f) ? GL_GEQUAL : GL_GREATER, gDP.blendColor.a );
			GXalphaFunc = (gDP.blendColor.a > 0.0f) ? GX_GEQUAL : GX_GREATER;
			GXalphaRef = GXcastf32u8(gDP.blendColor.a);
		}
		// Used in TEX_EDGE and similar render modes
		else if (gDP.otherMode.cvgXAlpha)
		{
//			glEnable( GL_ALPHA_TEST );
			// Arbitrary number -- gives nice results though
//			glAlphaFunc( GL_GEQUAL, 0.5f );
			GXalphaFunc = GX_GEQUAL;
			GXalphaRef = (u8) 128;
		}
		else
		{
//			glDisable( GL_ALPHA_TEST );
			GXalphaFunc = GX_ALWAYS;
			GXalphaRef = (u8) 0;
//			GXZcompLoc = GX_TRUE; //do Z compare before texturing (GX_TRUE)
			OGL.GXuseAlphaCompare = false;
		}
		//TODO: Add more code to implement the following line.
//		GX_SetZCompLoc(GXZcompLoc);
		GX_SetAlphaCompare(GXalphaFunc,GXalphaRef,GX_AOP_AND,GX_ALWAYS,0);

//TODO: Implement PolygonStipple?
/*		if (OGL.usePolygonStipple && (gDP.otherMode.alphaCompare == G_AC_DITHER) && !(gDP.otherMode.alphaCvgSel))
			glEnable( GL_POLYGON_STIPPLE );
		else
			glDisable( GL_POLYGON_STIPPLE );*/

		if (gDP.otherMode.depthSource == G_ZS_PRIM)
			GX_SetZTexture(GX_ZT_REPLACE,GX_TF_Z24X8,gDP.primDepth.z*GX_MAX_Z24);
		else
			GX_SetZTexture(GX_ZT_DISABLE,GX_TF_Z8,0);
	}

	if (gDP.changed & CHANGED_SCISSOR)
	{
		float ulx = max(OGL.GXorigX + gDP.scissor.ulx * OGL.GXscaleX, 0);
		float uly = max(OGL.GXorigY + gDP.scissor.uly * OGL.GXscaleY, 0);
		float lrx = max(OGL.GXorigX + min(gDP.scissor.lrx * OGL.GXscaleX,OGL.GXwidth), 0);
		float lry = max(OGL.GXorigY + min(gDP.scissor.lry * OGL.GXscaleY,OGL.GXheight), 0);
		GX_SetScissor((u32) ulx,(u32) uly,(u32) (lrx - ulx),(u32) (lry - uly));
	}

	if (gSP.changed & CHANGED_VIEWPORT)
	{
		OGL_UpdateViewport();
	}

	if ((gDP.changed & CHANGED_COMBINE) || (gDP.changed & CHANGED_CYCLETYPE))
	{
		if (gDP.otherMode.cycleType == G_CYC_COPY)
			Combiner_SetCombine( EncodeCombineMode( 0, 0, 0, TEXEL0, 0, 0, 0, TEXEL0, 0, 0, 0, TEXEL0, 0, 0, 0, TEXEL0 ) );
		else if (gDP.otherMode.cycleType == G_CYC_FILL)
			Combiner_SetCombine( EncodeCombineMode( 0, 0, 0, SHADE, 0, 0, 0, 1, 0, 0, 0, SHADE, 0, 0, 0, 1 ) );
		else
			Combiner_SetCombine( gDP.combine.mux );

		// S.C.A.R.S red track hack/fix
		if(GetGameSpecificHack() == &hack_scars && gDP.combine.mux == 0x00127E61F0FFF83EULL)
			Combiner_SetCombine( EncodeCombineMode( TEXEL0, 0, SHADE, NOISE, 0, 0, 0, SHADE, 0, 0, 0, COMBINED, 0, 0, 0, 1 ) );
	}

	if (gDP.changed & CHANGED_COMBINE_COLORS)
	{
		Combiner_UpdateCombineColors();
	}

	// Changes that came while the combiner used no texture. They must not stay in changed,
	// or every untextured triangle comes here.
	static bool textureWaits;
	if (textureWaits && (combiner.usesT0 || combiner.usesT1))
	{
		textureWaits = false;
		gSP.changed |= CHANGED_TEXTURE;
	}

	if ((gSP.changed & CHANGED_TEXTURE) || (gDP.changed & CHANGED_TILE) || (gDP.changed & CHANGED_TMEM))
	{
		if (!combiner.usesT0 && !combiner.usesT1)
		{
			textureWaits = true;
			gSP.changed &= ~CHANGED_TEXTURE;
			gDP.changed &= ~(CHANGED_TILE | CHANGED_TMEM);
		}
		Combiner_BeginTextureUpdate();
		if (combiner.usesT0)
		{
			TextureCache_Update( 0 );

			gSP.changed &= ~CHANGED_TEXTURE;
			gDP.changed &= ~CHANGED_TILE;
			gDP.changed &= ~CHANGED_TMEM;
		}
		else
		{
			TextureCache_ActivateDummy( 0 );
		}

		if (combiner.usesT1)
		{
			TextureCache_Update( 1 );

			gSP.changed &= ~CHANGED_TEXTURE;
			gDP.changed &= ~CHANGED_TILE;
			gDP.changed &= ~CHANGED_TMEM;
		}
		else
		{
			TextureCache_ActivateDummy( 1 );
		}
		Combiner_EndTextureUpdate();
	}

	if ((gDP.changed & CHANGED_FOGCOLOR) && OGL.fog) 
	{
		OGL.GXfogColor.r = GXcastf32u8(gDP.fogColor.r);
		OGL.GXfogColor.g = GXcastf32u8(gDP.fogColor.g);
		OGL.GXfogColor.b = GXcastf32u8(gDP.fogColor.b);
		OGL.GXfogColor.a = GXcastf32u8(gDP.fogColor.a);
		OGL.GXupdateFog = true;
	}

	if(OGL.GXupdateFog)
	{
		GX_SetFog(OGL.GXfogType,OGL.GXfogStartZ,OGL.GXfogEndZ,-1.0,1.0,OGL.GXfogColor);
		OGL.GXupdateFog = false;
		if(OGL.GXfogType == GX_FOG_ORTHO_LIN)
		{
		}
	}

	static u8 GXblenddstfactor, GXblendsrcfactor, GXblendmode;

	if ((gDP.changed & CHANGED_RENDERMODE) || (gDP.changed & CHANGED_CYCLETYPE))
	{

		// Ported from GLideN64's GraphicsDrawer::_legacyBlending()
		const unsigned int blendmode = gDP.otherMode.l >> 16;

		// 0x7000 = CVG_X_ALPHA|ALPHA_CVG_SEL|FORCE_BL
		if (gDP.otherMode.alphaCvgSel != 0 && (gDP.otherMode.l & 0x7000) != 0x7000)
		{
			switch (blendmode)
			{
				case 0x4055: // Mario Golf
				case 0x5055: // Paper Mario intro clr_mem * a_in + clr_mem * a_mem
					GXblendmode = GX_BM_BLEND;
					GXblendsrcfactor = GX_BL_ZERO;
					GXblenddstfactor = GX_BL_ONE;
					break;
				default:
					GXblendmode = GX_BM_NONE;
					GXblendsrcfactor = GX_BL_ONE;
					GXblenddstfactor = GX_BL_ZERO;
					break;
			}
		}
		else if ((gDP.otherMode.forceBlender) && (gDP.otherMode.cycleType < G_CYC_COPY))
		{
			GXblendmode = GX_BM_BLEND;

			switch (blendmode)
			{
				// Mace objects
				case 0x0382:
				// 1080 Sky
				case 0x0091:
				// Used LOTS of places
				case 0x0C08:
				//DK64 blue prints
				case 0x0F0A:
				// Bomberman 2 special blend mode
				case 0x0302:
				//Sin and Punishment
				case 0xA500:
				// Battlezone
				case 0xCB02:
				// Conker BFD
				case 0xC800:
				case 0x07C2:
				case 0x00C0:
				//ISS64
				case 0xC302:
				// Donald Duck
				case 0xC702:
					GXblendsrcfactor = GX_BL_ONE;
					GXblenddstfactor = GX_BL_ZERO;
					break;

				case 0x55f0:
					// Bust-A-Move 3 DX
					GXblendsrcfactor = GX_BL_ONE;
					GXblenddstfactor = GX_BL_SRCALPHA;
					break;

				case 0x0F1A:
					if (gDP.otherMode.cycleType == G_CYC_1CYCLE) {
						GXblendsrcfactor = GX_BL_ONE;
						GXblenddstfactor = GX_BL_ZERO;
					} else {
						GXblendsrcfactor = GX_BL_ZERO;
						GXblenddstfactor = GX_BL_ONE;
					}
					break;

				// Space Invaders
				case 0x0448: // Add
				case 0x055A:
					GXblendsrcfactor = GX_BL_ONE;
					GXblenddstfactor = GX_BL_ONE;
					break;

				case 0xc712: // Pokemon Stadium?
				case 0xAF50: // LOT in Zelda: MM
				case 0x0F5A: // LOT in Zelda: MM
				case 0x0FA5: // Seems to be doing just blend color - maybe combiner can be used for this?
				case 0x5055: // Used in Paper Mario intro, I'm not sure if this is right...
					GXblendsrcfactor = GX_BL_ZERO;
					GXblenddstfactor = GX_BL_ONE;
					break;

				case 0x5F50: //clr_mem * 0 + clr_mem * (1-a)
					GXblendsrcfactor = GX_BL_ZERO;
					GXblenddstfactor = GX_BL_INVSRCALPHA;
					break;

				case 0xF550: //clr_fog * a_fog + clr_mem * (1-a)
				case 0x0150: // spiderman
				case 0x0D18: //clr_in * a_fog + clr_mem * (1-a)
					GXblendsrcfactor = GX_BL_SRCALPHA;
					GXblenddstfactor = GX_BL_INVSRCALPHA;
					break;

				case 0x0550: // bomberman 64 title screen dim layer
					GXblendsrcfactor = GX_BL_ONE;
					GXblenddstfactor = GX_BL_ONE;
					break;

				case 0xC912: //40 winks, clr_in * a_fog + clr_mem * 1
					GXblendsrcfactor = GX_BL_SRCALPHA;
					GXblenddstfactor = GX_BL_ONE;
					break;

				case 0x0040: // Fzero
				case 0xC810: // Blends fog
				case 0x0C18: // Standard interpolated blend
				case 0x0050: // Standard interpolated blend
				case 0x0051: // Standard interpolated blend
				case 0x0055: // Used for antialiasing
					GXblendsrcfactor = GX_BL_SRCALPHA;
					GXblenddstfactor = GX_BL_INVSRCALPHA;
					break;

				case 0x0C19: // Used for antialiasing
				case 0xC811: // Blends fog
					GXblendsrcfactor = GX_BL_SRCALPHA;
					GXblenddstfactor = GX_BL_DSTALPHA;
					break;

				case 0x5000: // V8 explosions
					GXblendsrcfactor = GX_BL_INVSRCALPHA;
					GXblenddstfactor = GX_BL_SRCALPHA;
					break;

				case 0xFA00: // Bomberman second attack
					GXblendsrcfactor = GX_BL_ONE;
					GXblenddstfactor = GX_BL_ZERO;
					break;

				default:
					GXblendsrcfactor = GX_BL_SRCALPHA;
					GXblenddstfactor = GX_BL_INVSRCALPHA;
					break;
			}
		}
		else if (gDP.otherMode.clearOnCvg != 0)
		{
			// CLR_ON_CVG - just use second mux of blender
			bool useMemColor = false;
			if (gDP.otherMode.cycleType == G_CYC_1CYCLE) {
				if (gDP.otherMode.c1_m2a == 1)
					useMemColor = true;
			} else if (gDP.otherMode.cycleType == G_CYC_2CYCLE) {
				if (gDP.otherMode.c2_m2a == 1)
					useMemColor = true;
			}
			if (useMemColor) {
				GXblendmode = GX_BM_BLEND;
				GXblendsrcfactor = GX_BL_ZERO;
				GXblenddstfactor = GX_BL_ONE;
			} else {
				GXblendmode = GX_BM_NONE;
				GXblendsrcfactor = GX_BL_ONE;
				GXblenddstfactor = GX_BL_ZERO;
			}
		}
		else {
			GXblendmode = GX_BM_NONE;
			GXblendsrcfactor = GX_BL_ONE;
			GXblenddstfactor = GX_BL_ZERO;
		}

		if (gDP.otherMode.cycleType == G_CYC_FILL)
		{
			GXblendmode = GX_BM_BLEND;
			GXblendsrcfactor = GX_BL_SRCALPHA;
			GXblenddstfactor = GX_BL_INVSRCALPHA;
		}

	}

	GX_SetBlendMode(GXblendmode, GXblendsrcfactor, GXblenddstfactor, GX_LO_CLEAR);
	GX_SetColorUpdate(GX_ENABLE);
	GX_SetAlphaUpdate(GX_ENABLE);
	GX_SetDstAlpha(GX_DISABLE, 0xFF);

	gDP.changed &= CHANGED_TILE | CHANGED_TMEM;
	gSP.changed &= CHANGED_TEXTURE | CHANGED_MATRIX;
}

#if defined(AG_MODES_PPC)
static_assert(sizeof(GLVertex) == 68 && __builtin_offsetof(GLVertex, color) == 16 &&
              __builtin_offsetof(GLVertex, s0) == 48 && __builtin_offsetof(GLVertex, s1) == 56 &&
              __builtin_offsetof(SPVertex, r) == 28 && __builtin_offsetof(SPVertex, s) == 44 &&
              __builtin_offsetof(gDPTile, fuls) == 56 &&
              __builtin_offsetof(CachedTexture, scaleS) - __builtin_offsetof(CachedTexture, offsetS) == 76 &&
              __builtin_offsetof(CachedTexture, shiftScaleS) - __builtin_offsetof(CachedTexture, offsetS) == 84,
              "Broadway triangle layout");
extern "C" BOOL ag_triangle_projected(const SPVertex *, const SPVertex *, const SPVertex *,
                                      BOOL, const float *);
extern "C" void ag_emit_triangle(GLVertex *, const SPVertex *, const SPVertex *, const SPVertex *,
                                 const float *, const gDPTile *, const float *, const gDPTile *,
                                 float, float);
static_assert(PRIMITIVE == 3 && ENVIRONMENT == 5 && PRIMITIVE_ALPHA == 11 &&
              ENV_ALPHA == 13 && PRIM_LOD_FRAC == 15 && ONE == 19 && ZERO == 20 &&
              __builtin_offsetof(GLVertex, secondaryColor) == 32 &&
              __builtin_offsetof(gDPInfo, primColor) == 11104 &&
              __builtin_offsetof(gDPInfo, envColor) == 11060, "Broadway color selectors");
extern "C" void ag_triangle_colors(GLVertex *, const gDPInfo *, u32, u32, u32, u32);
extern "C" void ag_triangle_wrapped(GLVertex *, const SPVertex *, const SPVertex *, const SPVertex *,
                                    const float *, u32, float, float, double, double);
static_assert(__builtin_offsetof(GLInfo, EXT_secondary_color) == 0x54 &&
              __builtin_offsetof(GLInfo, vertices) == 0x88 &&
              __builtin_offsetof(GLInfo, numTriangles) == 0x4578 &&
              __builtin_offsetof(GLInfo, numVertices) == 0x4579 &&
              __builtin_offsetof(GLInfo, GXcombW) == 0xc59c &&
              __builtin_offsetof(GLInfo, GXuseCombW) == 0xc68c &&
              __builtin_offsetof(GLInfo, GXcombWok) == 0xc690 &&
              __builtin_offsetof(gSPInfo, changed) == 17184 &&
              __builtin_offsetof(gSPInfo, geometryMode) == 17176 && G_ZBUFFER == 1 &&
              __builtin_offsetof(gSPInfo, texture.scales) == 17044 &&
              __builtin_offsetof(gSPInfo, texture.scalet) == 17048 &&
              __builtin_offsetof(gSPInfo, textureTile) == 17064 &&
              __builtin_offsetof(gDPInfo, changed) == 11308 && __builtin_offsetof(gDPInfo, otherMode) == 0 &&
              __builtin_offsetof(gDPTile, maskt) == 32 && __builtin_offsetof(gDPTile, masks) == 36 &&
              __builtin_offsetof(CombinerInfo, usesT0) == 20 && __builtin_offsetof(CombinerInfo, usesT1) == 24 &&
              __builtin_offsetof(TextureCache, current) == 8 && __builtin_offsetof(CachedTexture, offsetS) == 64 &&
              __builtin_offsetof(CachedTexture, frameBufferTexture) == 172 &&
              SHADE == 4 && SHADE_ALPHA == 12, "ag_add_triangle() in triangle.S");
extern "C" __attribute__((used)) void ag_triangle_slow(SPVertex *v0, SPVertex *v1, SPVertex *v2)
{
	OGL_AddTriangle(v0, 0, v1 - v0, v2 - v0);
}
#endif

void OGL_AddTriangle( SPVertex *vertices, int v0, int v1, int v2 )
{
	int v[] = { v0, v1, v2 };

	if (OGL.GXcombWok && GBI_IsNoN())
	{
		// Without this, every non-Z-buffered draw in a NoN game loses
		// perspective-correct texturing (OoT market area).
		const BOOL zSupplied = (gSP.geometryMode & G_ZBUFFER) ? TRUE : FALSE;
#ifdef AG_MODES_PPC
		const BOOL useCombW = ag_triangle_projected(&vertices[v0], &vertices[v1], &vertices[v2],
		                                            zSupplied, OGL.GXcombW[2]);
#else
		u32 onNear = 0, tooNear = 0, behind = 0;
		for (int c = 0; c < 3; c++)
		{
			const SPVertex &pv = vertices[v[c]];
			if (zSupplied && pv.w > 0.0f && (pv.z + pv.w) == 0.0f)
				onNear++;

			if (pv.w <= 0.0f)
				behind++;
			else if (OGL.GXcombW[2][3] < (OGL.GXcombW[2][2] - 1.0f) * pv.w)
				tooNear++;
		}

		const BOOL useCombW =
			(onNear == 3 || (behind == 0 && tooNear == 3)) ? FALSE : TRUE;
#endif
		if (useCombW != OGL.GXuseCombW)
		{
			if (OGL.numTriangles)
				OGL_DrawTriangles();
			OGL.GXuseCombW = useCombW;
			OGL.GXupdateMtx = TRUE;
		}
	}

	if (!OGL.GXuseCombW && !(OGL.GXcombWok && GBI_IsNoN()))
	{
		for (int c = 0; c < 3; c++)
			if (vertices[v[c]].w <= 0.0f)
				return;
	}

	if (gSP.changed || gDP.changed)
		OGL_UpdateStates();

//	Playing around with lod fraction junk...
//	float ds = max( max( fabs( vertices[v0].s - vertices[v1].s ), fabs( vertices[v0].s - vertices[v2].s ) ), fabs( vertices[v1].s - vertices[v2].s ) ) * cache.current[0]->shiftScaleS * gSP.texture.scales;
//	float dx = max( max( fabs( vertices[v0].x / vertices[v0].w - vertices[v1].x / vertices[v1].w ), fabs( vertices[v0].x / vertices[v0].w - vertices[v2].x / vertices[v2].w ) ), fabs( vertices[v1].x / vertices[v1].w - vertices[v2].x / vertices[v2].w ) ) * gSP.viewport.vscale[0];
//	float lod = ds / dx;
//	float lod_fraction = min( 1.0f, max( 0.0f, lod - 1.0f ) / max( 1.0f, gSP.texture.level ) );


#ifdef AG_MODES_PPC
	// Resolve texture state after the combiner update. Only masked
	// framebuffer coordinates need the original double-precision fmod.
	GLVertex *out = &OGL.vertices[OGL.numVertices];
	const f32 halfScale = (GBI_IsTexturePersp() && gDP.otherMode.texturePersp == 0) ? 0.5f : 1.0f;
	const f32 scaleS = gSP.texture.scales * halfScale;
	const f32 scaleT = gSP.texture.scalet * halfScale;
	const gDPTile *tile = gSP.textureTile[0];
	const float *tex0 = combiner.usesT0 ? &cache.current[0]->offsetS : nullptr;
	const u32 wrap = tex0 && cache.current[0]->frameBufferTexture
	               ? (tile->masks ? 1u : 0u) | (tile->maskt ? 2u : 0u) : 0u;
	ag_emit_triangle(out, &vertices[v0], &vertices[v1], &vertices[v2],
	                 wrap ? nullptr : tex0, tile,
	                 combiner.usesT1 ? &cache.current[1]->offsetS : nullptr, gSP.textureTile[1],
	                 scaleS, scaleT);
	if (wrap)
	{
		const double s = (wrap & 1) ? fmod(tile->fuls, 1 << tile->masks) : tile->fuls;
		const double t = (wrap & 2) ? fmod(tile->fult, 1 << tile->maskt) : tile->fult;
		ag_triangle_wrapped(out, &vertices[v0], &vertices[v1], &vertices[v2],
		                    tex0, wrap, scaleS, scaleT, s, t);
	}
	if (OGL.EXT_secondary_color || combiner.vertex.color != SHADE || combiner.vertex.alpha != SHADE_ALPHA)
		ag_triangle_colors(out, &gDP, combiner.vertex.color, combiner.vertex.alpha,
		                   combiner.vertex.secondaryColor, OGL.EXT_secondary_color);
	OGL.numVertices += 3;
#else
	for (int i = 0; i < 3; i++)
	{
		OGL.vertices[OGL.numVertices].x = vertices[v[i]].x;
		OGL.vertices[OGL.numVertices].y = vertices[v[i]].y;
		//TODO: primDepthZ should now be handled with a Ztex. Verify this.
		//Note: Could also handle primDepthZ by manipulating the Projection matrix
//		OGL.vertices[OGL.numVertices].z = (gDP.otherMode.depthSource == G_ZS_PRIM) && !(OGL.GXuseProj) ? gDP.primDepth.z * vertices[v[i]].w : vertices[v[i]].z;
		OGL.vertices[OGL.numVertices].z = vertices[v[i]].z;
		OGL.vertices[OGL.numVertices].w = vertices[v[i]].w;

		OGL.vertices[OGL.numVertices].color.r = vertices[v[i]].r;
		OGL.vertices[OGL.numVertices].color.g = vertices[v[i]].g;
		OGL.vertices[OGL.numVertices].color.b = vertices[v[i]].b;
		OGL.vertices[OGL.numVertices].color.a = vertices[v[i]].a;
		SetConstant( OGL.vertices[OGL.numVertices].color, combiner.vertex.color, combiner.vertex.alpha );
		//SetConstant( OGL.vertices[OGL.numVertices].secondaryColor, combiner.vertex.secondaryColor, ONE );

		if (OGL.EXT_secondary_color)
		{
			OGL.vertices[OGL.numVertices].secondaryColor.r = 0.0f;//lod_fraction; //vertices[v[i]].r;
			OGL.vertices[OGL.numVertices].secondaryColor.g = 0.0f;//lod_fraction; //vertices[v[i]].g;
			OGL.vertices[OGL.numVertices].secondaryColor.b = 0.0f;//lod_fraction; //vertices[v[i]].b;
			OGL.vertices[OGL.numVertices].secondaryColor.a = 1.0f;
			SetConstant( OGL.vertices[OGL.numVertices].secondaryColor, combiner.vertex.secondaryColor, ONE );
		}

		//Fog is taken care of in hardware with GX.

		const f32 texPerspHalf = (GBI_IsTexturePersp() && gDP.otherMode.texturePersp == 0)
		                         ? 0.5f : 1.0f;
		const f32 texPerspScaleS = gSP.texture.scales * texPerspHalf;
		const f32 texPerspScaleT = gSP.texture.scalet * texPerspHalf;
		if (combiner.usesT0)
		{
			if (cache.current[0]->frameBufferTexture)
			{
/*				OGL.vertices[OGL.numVertices].s0 = (cache.current[0]->offsetS + (vertices[v[i]].s * cache.current[0]->shiftScaleS * texPerspScaleS - gSP.textureTile[0]->fuls)) * cache.current[0]->scaleS;
				OGL.vertices[OGL.numVertices].t0 = (cache.current[0]->offsetT - (vertices[v[i]].t * cache.current[0]->shiftScaleT * texPerspScaleT - gSP.textureTile[0]->fult)) * cache.current[0]->scaleT;*/

				if (gSP.textureTile[0]->masks)
					OGL.vertices[OGL.numVertices].s0 = (cache.current[0]->offsetS + (vertices[v[i]].s * cache.current[0]->shiftScaleS * texPerspScaleS - fmod( gSP.textureTile[0]->fuls, 1 << gSP.textureTile[0]->masks ))) * cache.current[0]->scaleS;
				else
					OGL.vertices[OGL.numVertices].s0 = (cache.current[0]->offsetS + (vertices[v[i]].s * cache.current[0]->shiftScaleS * texPerspScaleS - gSP.textureTile[0]->fuls)) * cache.current[0]->scaleS;

				if (gSP.textureTile[0]->maskt)
					OGL.vertices[OGL.numVertices].t0 = (cache.current[0]->offsetT + (vertices[v[i]].t * cache.current[0]->shiftScaleT * texPerspScaleT - fmod( gSP.textureTile[0]->fult, 1 << gSP.textureTile[0]->maskt ))) * cache.current[0]->scaleT;
				else
					OGL.vertices[OGL.numVertices].t0 = (cache.current[0]->offsetT + (vertices[v[i]].t * cache.current[0]->shiftScaleT * texPerspScaleT - gSP.textureTile[0]->fult)) * cache.current[0]->scaleT;
			}
			else
			{
				OGL.vertices[OGL.numVertices].s0 = (vertices[v[i]].s * cache.current[0]->shiftScaleS * texPerspScaleS - gSP.textureTile[0]->fuls + cache.current[0]->offsetS) * cache.current[0]->scaleS; 
				OGL.vertices[OGL.numVertices].t0 = (vertices[v[i]].t * cache.current[0]->shiftScaleT * texPerspScaleT - gSP.textureTile[0]->fult + cache.current[0]->offsetT) * cache.current[0]->scaleT;
			}
		}

		if (combiner.usesT1)
		{
			if (cache.current[0]->frameBufferTexture)
			{
				OGL.vertices[OGL.numVertices].s1 = (cache.current[1]->offsetS + (vertices[v[i]].s * cache.current[1]->shiftScaleS * texPerspScaleS - gSP.textureTile[1]->fuls)) * cache.current[1]->scaleS;
				OGL.vertices[OGL.numVertices].t1 = (cache.current[1]->offsetT + (vertices[v[i]].t * cache.current[1]->shiftScaleT * texPerspScaleT - gSP.textureTile[1]->fult)) * cache.current[1]->scaleT;
			}
			else
			{
				OGL.vertices[OGL.numVertices].s1 = (vertices[v[i]].s * cache.current[1]->shiftScaleS * texPerspScaleS - gSP.textureTile[1]->fuls + cache.current[1]->offsetS) * cache.current[1]->scaleS; 
				OGL.vertices[OGL.numVertices].t1 = (vertices[v[i]].t * cache.current[1]->shiftScaleT * texPerspScaleT - gSP.textureTile[1]->fult + cache.current[1]->offsetT) * cache.current[1]->scaleT;
			}
		}
		OGL.numVertices++;
	}
#endif
	OGL.numTriangles++;

	if (OGL.numVertices >= 255)
		OGL_DrawTriangles();
}

#ifdef AG_MODES_PPC
extern "C" void ag_send_vertices(const GLVertex *, u32, volatile void *pipe, u32 parts);
#endif
bool OGL_triangleLayout;

void OGL_DrawTriangles()
{
	OGL_LeaveRects();

	if (OGL.usePolygonStipple && (gDP.otherMode.alphaCompare == G_AC_DITHER) && !(gDP.otherMode.alphaCvgSel))
	{
		OGL.lastStipple = (OGL.lastStipple + 1) & 0x7;
		//TODO: find equivalent
	}

#ifndef AG_MODES_PPC
	GXColor GXcol;
	float invW;
#endif

	//Update MV & P Matrices
	if(OGL.GXupdateMtx)
	{
		OGL_UpdateViewport();
		if(OGL.GXuseCombW)
			GX_LoadProjectionMtx(OGL.GXcombW, GX_PERSPECTIVE);
		else
			GX_LoadProjectionMtx(OGL.GXprojIdent, GX_ORTHOGRAPHIC);
		OGL.GXupdateMtx = false;
	}

	if ((gDP.otherMode.depthSource == G_ZS_PRIM)||OGL.GXuseAlphaCompare)
	{
		GX_SetZCompLoc(GX_FALSE);	// Do Z-compare after texturing. (i.e. use Ztex)
		cache.GXZTexPrimCnt++;
	}
	else
	{
		GX_SetZCompLoc(GX_TRUE);	// Do Z-compare before texturing.
		cache.GXnoZTexPrimCnt++;
	}

	//set vertex description here, unless the last batch has just used it
	if (!OGL_triangleLayout)
	{
	GX_ClearVtxDesc();
	GX_SetVtxDesc(GX_VA_PTNMTXIDX, GX_PNMTX0);
//	if (combiner.usesT0) GX_SetVtxDesc(GX_VA_TEX0MTXIDX, GX_TEXMTX0);
//	if (combiner.usesT1) GX_SetVtxDesc(GX_VA_TEX1MTXIDX, GX_TEXMTX0);
	GX_SetVtxDesc(GX_VA_TEX0MTXIDX, GX_TEXMTX0);
	GX_SetVtxDesc(GX_VA_TEX1MTXIDX, GX_TEXMTX0);
	GX_SetVtxDesc(GX_VA_TEX2MTXIDX, GX_TEXMTX0);
	GX_SetVtxDesc(GX_VA_POS, GX_DIRECT);
//	if (lighting) GX_SetVtxDesc(GX_VA_NRM, GX_DIRECT);
	GX_SetVtxDesc(GX_VA_CLR0, GX_DIRECT);
//	if (combiner.usesT0) GX_SetVtxDesc(GX_VA_TEX0, GX_DIRECT);
//	if (combiner.usesT1) GX_SetVtxDesc(GX_VA_TEX1, GX_DIRECT);
	GX_SetVtxDesc(GX_VA_TEX0, GX_DIRECT);
	GX_SetVtxDesc(GX_VA_TEX1, GX_DIRECT);
	GX_SetVtxDesc(GX_VA_TEX2, GX_DIRECT);

	//set vertex attribute formats here
	GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_POS, GX_POS_XYZ, GX_F32, 0);
//	if (lighting) GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_NRM, GX_NRM_XYZ, GX_F32, 0);
	GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_CLR0, GX_CLR_RGBA, GX_RGBA8, 0);
//	if (combiner.usesT0) GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_TEX0, GX_TEX_ST, GX_F32, 0);
//	if (combiner.usesT1) GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_TEX1, GX_TEX_ST, GX_F32, 0);
	GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_TEX0, GX_TEX_ST, GX_F32, 0);
	GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_TEX1, GX_TEX_ST, GX_F32, 0);
	GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_TEX2, GX_TEX_ST, GX_F32, 0);
	OGL_triangleLayout = true;
	}

	GX_Begin(GX_TRIANGLES, GX_VTXFMT0, OGL.numVertices);
#ifdef AG_MODES_PPC
	if (OGL.numVertices)
		ag_send_vertices(OGL.vertices, OGL.numVertices, wgPipe,
		                 (OGL.GXuseCombW ? 1 : 0) | (combiner.usesT0 ? 2 : 0) | (combiner.usesT1 ? 4 : 0));
#else
	for (int i = 0; i < OGL.numVertices; i++) {
		if(OGL.GXuseCombW)
			GX_Position3f32( OGL.vertices[i].x, OGL.vertices[i].y, -OGL.vertices[i].w );
		else
		{
			invW = (OGL.vertices[i].w != 0) ? 1/OGL.vertices[i].w : 0.0f;
			// Clamp rather than let GX clip, GLideN64 does GL_DEPTH_CLAMP.
			f32 zClamp = OGL.vertices[i].z*invW;
			if      (zClamp < -1.0f) zClamp = -1.0f;
			else if (zClamp >  1.0f) zClamp =  1.0f;
			GX_Position3f32( OGL.vertices[i].x*invW, OGL.vertices[i].y*invW, zClamp );
		}
		GXcol.r = GXcastf32u8(OGL.vertices[i].color.r);
		GXcol.g = GXcastf32u8(OGL.vertices[i].color.g);
		GXcol.b = GXcastf32u8(OGL.vertices[i].color.b);
		GXcol.a = GXcastf32u8(OGL.vertices[i].color.a);
		GX_Color4u8(GXcol.r, GXcol.g, GXcol.b, GXcol.a); 
//		if (combiner.usesT0) GX_TexCoord2f32(OGL.vertices[i].s0,OGL.vertices[i].t0);
//		if (combiner.usesT1) GX_TexCoord2f32(OGL.vertices[i].s1,OGL.vertices[i].t1);
		if (combiner.usesT0) GX_TexCoord2f32(OGL.vertices[i].s0,OGL.vertices[i].t0);
		else GX_TexCoord2f32(0.0f,0.0f);
		if (combiner.usesT1) GX_TexCoord2f32(OGL.vertices[i].s1,OGL.vertices[i].t1);
		else GX_TexCoord2f32(0.0f,0.0f);
		GX_TexCoord2f32(0.0f,0.0f);
	}
#endif
	GX_End();
	OGL.numTriangles = OGL.numVertices = 0;
}

void OGL_DrawLine( SPVertex *vertices, int v0, int v1, float width )
{
	int v[] = { v0, v1 };

	GLcolor color;

	if (gSP.changed || gDP.changed)
		OGL_UpdateStates();

//	GX_SetLineWidth( width * OGL.scaleX, GX_TO_ZERO );
	GX_SetLineWidth( width * OGL.GXscaleX * 6, GX_TO_ZERO );

	GXColor GXcol;
	float invW;

	//Update MV & P Matrices
	if(OGL.GXupdateMtx)
	{
		OGL_UpdateViewport();
		if(OGL.GXuseCombW)
			GX_LoadProjectionMtx(OGL.GXcombW, GX_PERSPECTIVE);
		else
			GX_LoadProjectionMtx(OGL.GXprojIdent, GX_ORTHOGRAPHIC);
		OGL.GXupdateMtx = false;
	}

	if ((gDP.otherMode.depthSource == G_ZS_PRIM)||OGL.GXuseAlphaCompare)
	{
		GX_SetZCompLoc(GX_FALSE);	// Do Z-compare after texturing. (i.e. use Ztex)
		cache.GXZTexPrimCnt++;
	}
	else
	{
		GX_SetZCompLoc(GX_TRUE);	// Do Z-compare before texturing.
		cache.GXnoZTexPrimCnt++;
	}

	//set vertex description here
	OGL_ClearVtxDesc();
	GX_SetVtxDesc(GX_VA_PTNMTXIDX, GX_PNMTX0);
	GX_SetVtxDesc(GX_VA_TEX2MTXIDX, GX_TEXMTX0);
	GX_SetVtxDesc(GX_VA_POS, GX_DIRECT);
	GX_SetVtxDesc(GX_VA_CLR0, GX_DIRECT);
	GX_SetVtxDesc(GX_VA_TEX2, GX_DIRECT);
	//set vertex attribute formats here
	GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_POS, GX_POS_XYZ, GX_F32, 0);
	GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_CLR0, GX_CLR_RGBA, GX_RGBA8, 0);
	GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_TEX2, GX_TEX_ST, GX_F32, 0);
	GX_Begin(GX_LINES, GX_VTXFMT0, 2);
		for (int i = 0; i < 2; i++)
		{
			if(OGL.GXuseCombW)
				GX_Position3f32( OGL.vertices[i].x, OGL.vertices[i].y, -OGL.vertices[i].w );
			else
			{
				invW = (OGL.vertices[i].w != 0) ? 1/OGL.vertices[i].w : 0.0f;
				// Same GL_DEPTH_CLAMP as abovev
				f32 zClamp = OGL.vertices[i].z*invW;
				if      (zClamp < -1.0f) zClamp = -1.0f;
				else if (zClamp >  1.0f) zClamp =  1.0f;
				GX_Position3f32( OGL.vertices[i].x*invW, OGL.vertices[i].y*invW, zClamp );
			}
			color.r = vertices[v[i]].r;
			color.g = vertices[v[i]].g;
			color.b = vertices[v[i]].b;
			color.a = vertices[v[i]].a;
			SetConstant( color, combiner.vertex.color, combiner.vertex.alpha );
			GXcol.r = GXcastf32u8(color.r);
			GXcol.g = GXcastf32u8(color.g);
			GXcol.b = GXcastf32u8(color.b);
			GXcol.a = GXcastf32u8(color.a);
			GX_Color4u8(GXcol.r, GXcol.g, GXcol.b, GXcol.a); 
			GX_TexCoord2f32(0.0f,0.0f);
		}
	GX_End();
}

void OGL_DrawRect( int ulx, int uly, int lrx, int lry, float *color )
{
	const bool again = enterRects( OGL_RECTS_FILL );

	GXColor GXcol;
	GXcol.r = GXcastf32u8(color[0]);
	GXcol.g = GXcastf32u8(color[1]);
	GXcol.b = GXcastf32u8(color[2]);
	GXcol.a = GXcastf32u8(color[3]);

	if ((gDP.otherMode.depthSource == G_ZS_PRIM)||OGL.GXuseAlphaCompare)
	{
		GX_SetZCompLoc(GX_FALSE);	// Do Z-compare after texturing. (i.e. use Ztex)
		cache.GXZTexPrimCnt++;
	}
	else
	{
		GX_SetZCompLoc(GX_TRUE);	// Do Z-compare before texturing.
		cache.GXnoZTexPrimCnt++;
	}

	if (!again)
	{
		GX_SetScissor((u32) 0,(u32) 0,(u32) OGL.width,(u32) OGL.height);	//Disable Scissor

		//set vertex description here
		OGL_ClearVtxDesc();
		GX_SetVtxDesc(GX_VA_PTNMTXIDX, GX_PNMTX0);
		GX_SetVtxDesc(GX_VA_TEX2MTXIDX, GX_TEXMTX0);
		GX_SetVtxDesc(GX_VA_POS, GX_DIRECT);
		GX_SetVtxDesc(GX_VA_CLR0, GX_DIRECT);
		GX_SetVtxDesc(GX_VA_TEX2, GX_DIRECT);

		//set vertex attribute formats here
		GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_POS, GX_POS_XYZ, GX_F32, 0);
		GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_CLR0, GX_CLR_RGBA, GX_RGBA8, 0);
		GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_TEX2, GX_TEX_ST, GX_F32, 0);
		OGL_rects = OGL_RECTS_FILL;
	}
	GX_Begin(GX_QUADS, GX_VTXFMT0, 4);	//TODO: This may fail for G_ZS_PRIM... log and fix, maybe with guOrtho
//		GX_Position3f32( ulx, uly, (gDP.otherMode.depthSource == G_ZS_PRIM) ? gDP.primDepth.z : gSP.viewport.nearz );
		GX_Position3f32( ulx, uly, gSP.viewport.nearz );
		GX_Color4u8(GXcol.r, GXcol.g, GXcol.b, GXcol.a); 
		GX_TexCoord2f32(0.0f,0.0f);
//		GX_Position3f32( lrx, uly, (gDP.otherMode.depthSource == G_ZS_PRIM) ? gDP.primDepth.z : gSP.viewport.nearz );
		GX_Position3f32( lrx, uly, gSP.viewport.nearz );
		GX_Color4u8(GXcol.r, GXcol.g, GXcol.b, GXcol.a); 
		GX_TexCoord2f32(0.0f,0.0f);
//		GX_Position3f32( lrx, lry, (gDP.otherMode.depthSource == G_ZS_PRIM) ? gDP.primDepth.z : gSP.viewport.nearz );
		GX_Position3f32( lrx, lry, gSP.viewport.nearz );
		GX_Color4u8(GXcol.r, GXcol.g, GXcol.b, GXcol.a); 
		GX_TexCoord2f32(0.0f,0.0f);
//		GX_Position3f32( ulx, lry, (gDP.otherMode.depthSource == G_ZS_PRIM) ? gDP.primDepth.z : gSP.viewport.nearz );
		GX_Position3f32( ulx, lry, gSP.viewport.nearz );
		GX_Color4u8(GXcol.r, GXcol.g, GXcol.b, GXcol.a); 
		GX_TexCoord2f32(0.0f,0.0f);
	GX_End();

	OGL.GXupdateMtx = true;
	gDP.changed |= CHANGED_SCISSOR;	//Restore scissor in OGL_UpdateStates() before drawing next geometry.
}

void OGL_DrawTexturedRect( float ulx, float uly, float lrx, float lry, float uls, float ult, float lrs, float lrt, bool flip, const float *colorOverride )
{
	OGL.GXrenderTexRect = true;
	GLVertex rect[2] =
	{	//TODO: This may fail for G_ZS_PRIM... log and fix, maybe with guOrtho
		{ ulx, uly, gDP.otherMode.depthSource == G_ZS_PRIM ? gDP.primDepth.z : gSP.viewport.nearz, 1.0f, { /*gDP.blendColor.r, gDP.blendColor.g, gDP.blendColor.b, gDP.blendColor.a */1.0f, 1.0f, 1.0f, 0.0f }, { 1.0f, 1.0f, 1.0f, 1.0f }, uls, ult, uls, ult, 0.0f },
		{ lrx, lry, gDP.otherMode.depthSource == G_ZS_PRIM ? gDP.primDepth.z : gSP.viewport.nearz, 1.0f, { /*gDP.blendColor.r, gDP.blendColor.g, gDP.blendColor.b, gDP.blendColor.a*/1.0f, 1.0f, 1.0f, 0.0f }, { 1.0f, 1.0f, 1.0f, 1.0f }, lrs, lrt, lrs, lrt, 0.0f },
	};

	const bool again = enterRects( OGL_RECTS_TEXTURED );

	//Note: Scissoring may need to be reworked here
	if (!again)		// otherwise it is as it was, or has just been set
	{
		float ulx1 = max(OGL.GXorigX + gDP.scissor.ulx * OGL.GXscaleX, 0);
		float uly1 = max(OGL.GXorigY + gDP.scissor.uly * OGL.GXscaleY, 0);
		float lrx1 = max(OGL.GXorigX + min(gDP.scissor.lrx * OGL.GXscaleX,OGL.GXwidth), 0);
		float lry1 = max(OGL.GXorigY + min(gDP.scissor.lry * OGL.GXscaleY,OGL.GXheight), 0);
		GX_SetScissor((u32) ulx1,(u32) uly1,(u32) (lrx1 - ulx1),(u32) (lry1 - uly1));
	}

	if (combiner.usesT0)
	{
		const f32 edgeS0 = gDP.texRect.dsdx * cache.current[0]->shiftScaleS;
		const f32 edgeT0 = gDP.texRect.dtdy * cache.current[0]->shiftScaleT;
		rect[0].s0 = rect[0].s0 * cache.current[0]->shiftScaleS - gSP.textureTile[0]->fuls;
		rect[0].t0 = rect[0].t0 * cache.current[0]->shiftScaleT - gSP.textureTile[0]->fult;
		rect[1].s0 = rect[1].s0 * cache.current[0]->shiftScaleS + edgeS0 - gSP.textureTile[0]->fuls;
		rect[1].t0 = rect[1].t0 * cache.current[0]->shiftScaleT + edgeT0 - gSP.textureTile[0]->fult;
		if ((cache.current[0]->maskS) && (fmod( rect[0].s0, cache.current[0]->width ) == 0.0f) && !(cache.current[0]->mirrorS))
		{
			rect[1].s0 -= rect[0].s0;
			rect[0].s0 = 0.0f;
		}

		if ((cache.current[0]->maskT) && (fmod( rect[0].t0, cache.current[0]->height ) == 0.0f) && !(cache.current[0]->mirrorT))
		{
			rect[1].t0 -= rect[0].t0;
			rect[0].t0 = 0.0f;
		}

		if (cache.current[0]->frameBufferTexture)
		{
			rect[0].s0 = cache.current[0]->offsetS + rect[0].s0;
			rect[0].t0 = cache.current[0]->offsetT + rect[0].t0;
			rect[1].s0 = cache.current[0]->offsetS + rect[1].s0;
			rect[1].t0 = cache.current[0]->offsetT + rect[1].t0;
		}

		if ((rect[0].s0 >= 0.0f) && (rect[1].s0 <= cache.current[0]->width))
			OGL.GXforceClampS0 = true;
		if ((rect[0].t0 >= 0.0f) && (rect[1].t0 <= cache.current[0]->height))
			OGL.GXforceClampT0 = true;

//		GLint height;

//		glGetTexLevelParameteriv( GL_TEXTURE_2D, 0, GL_TEXTURE_HEIGHT, &height );

		rect[0].s0 *= cache.current[0]->scaleS;
		rect[0].t0 *= cache.current[0]->scaleT;
		rect[1].s0 *= cache.current[0]->scaleS;
		rect[1].t0 *= cache.current[0]->scaleT;
	}

	if (combiner.usesT1 && OGL.ARB_multitexture)
	{
		rect[0].s1 = rect[0].s1 * cache.current[1]->shiftScaleS - gSP.textureTile[1]->fuls;
		rect[0].t1 = rect[0].t1 * cache.current[1]->shiftScaleT - gSP.textureTile[1]->fult;
		const f32 edgeS1 = gDP.texRect.dsdx * cache.current[1]->shiftScaleS;
		const f32 edgeT1 = gDP.texRect.dtdy * cache.current[1]->shiftScaleT;
		rect[1].s1 = rect[1].s1 * cache.current[1]->shiftScaleS + edgeS1 - gSP.textureTile[1]->fuls;
		rect[1].t1 = rect[1].t1 * cache.current[1]->shiftScaleT + edgeT1 - gSP.textureTile[1]->fult;

		if ((cache.current[1]->maskS) && (fmod( rect[0].s1, cache.current[1]->width ) == 0.0f) && !(cache.current[1]->mirrorS))
		{
			rect[1].s1 -= rect[0].s1;
			rect[0].s1 = 0.0f;
		}

		if ((cache.current[1]->maskT) && (fmod( rect[0].t1, cache.current[1]->height ) == 0.0f) && !(cache.current[1]->mirrorT))
		{
			rect[1].t1 -= rect[0].t1;
			rect[0].t1 = 0.0f;
		}

		if (cache.current[1]->frameBufferTexture)
		{
			rect[0].s1 = cache.current[1]->offsetS + rect[0].s1;
			rect[0].t1 = cache.current[1]->offsetT + rect[0].t1;
			rect[1].s1 = cache.current[1]->offsetS + rect[1].s1;
			rect[1].t1 = cache.current[1]->offsetT + rect[1].t1;
		}

		if ((rect[0].s1 == 0.0f) && (rect[1].s1 <= cache.current[1]->width))
			OGL.GXforceClampS1 = true;
		if ((rect[0].t1 == 0.0f) && (rect[1].t1 <= cache.current[1]->height))
			OGL.GXforceClampT1 = true;

		rect[0].s1 *= cache.current[1]->scaleS;
		rect[0].t1 *= cache.current[1]->scaleT;
		rect[1].s1 *= cache.current[1]->scaleS;
		rect[1].t1 *= cache.current[1]->scaleT;
	}

	//TODO: Set LOD texture filter modes here.
	if ((gDP.otherMode.cycleType == G_CYC_COPY) && !OGL.forceBilinear)
		OGL.GXuseMinMagNearest = true;

	if (combiner.usesT0 && cache.current[0]->GXtexture != NULL) 
	{
		if (cache.enable2xSaI && !cache.current[0]->frameBufferTexture)
			GX_InitTexObj(&cache.current[0]->GXtex, cache.current[0]->GXtexture, (u16) cache.current[0]->realWidth << 1, 
				(u16) cache.current[0]->realHeight << 1, cache.current[0]->GXtexfmt, 
				(cache.current[0]->clampS || OGL.GXforceClampS0) ? GX_CLAMP : GX_REPEAT, 
				(cache.current[0]->clampT || OGL.GXforceClampT0) ? GX_CLAMP : GX_REPEAT, GX_FALSE); 
		else
			GX_InitTexObj(&cache.current[0]->GXtex, cache.current[0]->GXtexture, (u16) cache.current[0]->realWidth, 
				(u16) cache.current[0]->realHeight, cache.current[0]->GXtexfmt, 
				(cache.current[0]->clampS || OGL.GXforceClampS0) ? GX_CLAMP : GX_REPEAT, 
				(cache.current[0]->clampT || OGL.GXforceClampT0) ? GX_CLAMP : GX_REPEAT, 
				(cache.current[0]->max_level > 0) ? GX_TRUE : GX_FALSE); 
		if (cache.current[0]->frameBufferTexture || OGL.GXuseMinMagNearest)
			GX_InitTexObjLOD(&cache.current[0]->GXtex, GX_NEAR, GX_NEAR, 0.0f, 0.0f, 0.0f, GX_FALSE, GX_FALSE, GX_ANISO_1);
		else if (cache.current[0]->max_level > 0)
			GX_InitTexObjLOD(&cache.current[0]->GXtex, GX_LIN_MIP_LIN, GX_LINEAR,
			                 0.0f, (f32)cache.current[0]->max_level, 0.0f,
			                 GX_TRUE, GX_TRUE, GX_ANISO_4);
		else
			GX_InitTexObjLOD(&cache.current[0]->GXtex, GX_LINEAR, GX_LINEAR, 0.0f, 0.0f, 0.0f, GX_TRUE, GX_TRUE, GX_ANISO_4);
		GX_LoadTexObj(&cache.current[0]->GXtex, GX_TEXMAP0); // t = 0 is GX_TEXMAP0 and t = 1 is GX_TEXMAP1
	}

	if (combiner.usesT1 && OGL.ARB_multitexture && cache.current[1]->GXtexture != NULL)
	{
		if (cache.enable2xSaI && !cache.current[1]->frameBufferTexture)
			GX_InitTexObj(&cache.current[1]->GXtex, cache.current[1]->GXtexture, (u16) cache.current[1]->realWidth << 1, 
				(u16) cache.current[1]->realHeight << 1, cache.current[1]->GXtexfmt, 
				(cache.current[1]->clampS || OGL.GXforceClampS1) ? GX_CLAMP : GX_REPEAT, 
				(cache.current[1]->clampT || OGL.GXforceClampT1) ? GX_CLAMP : GX_REPEAT, GX_FALSE); 
		else
			GX_InitTexObj(&cache.current[1]->GXtex, cache.current[1]->GXtexture, (u16) cache.current[1]->realWidth, 
				(u16) cache.current[1]->realHeight, cache.current[1]->GXtexfmt, 
				(cache.current[1]->clampS || OGL.GXforceClampS1) ? GX_CLAMP : GX_REPEAT, 
				(cache.current[1]->clampT || OGL.GXforceClampT1) ? GX_CLAMP : GX_REPEAT, 
				(cache.current[1]->max_level > 0) ? GX_TRUE : GX_FALSE); 
		if (cache.current[1]->frameBufferTexture || OGL.GXuseMinMagNearest)
			GX_InitTexObjLOD(&cache.current[1]->GXtex, GX_NEAR, GX_NEAR, 0.0f, 0.0f, 0.0f, GX_FALSE, GX_FALSE, GX_ANISO_1);
		else if (cache.current[1]->max_level > 0)
			GX_InitTexObjLOD(&cache.current[1]->GXtex, GX_LIN_MIP_LIN, GX_LINEAR,
			                 0.0f, (f32)cache.current[1]->max_level, 0.0f,
			                 GX_TRUE, GX_TRUE, GX_ANISO_4);
		else
			GX_InitTexObjLOD(&cache.current[1]->GXtex, GX_LINEAR, GX_LINEAR, 0.0f, 0.0f, 0.0f, GX_TRUE, GX_TRUE, GX_ANISO_4);
		GX_LoadTexObj(&cache.current[1]->GXtex, GX_TEXMAP1); // t = 0 is GX_TEXMAP0 and t = 1 is GX_TEXMAP1
	}

	OGL.GXforceClampS0 = false;
	OGL.GXforceClampT0 = false;
	OGL.GXforceClampS1 = false;
	OGL.GXforceClampT1 = false;
	OGL.GXuseMinMagNearest = false;

    if (colorOverride)
	{
		rect[0].color.r = colorOverride[0];
		rect[0].color.g = colorOverride[1];
		rect[0].color.b = colorOverride[2];
		rect[0].color.a = colorOverride[3];
	}
	else
	{
		SetConstant( rect[0].color, combiner.vertex.color, combiner.vertex.alpha );
		if(GetGameSpecificHack() == &hack_dukenukem) {
			rect[0].color = { 0.0f, 0.0f, 0.0f, 0.0f };
		}
	}

	if (OGL.EXT_secondary_color)
		SetConstant( rect[0].secondaryColor, combiner.vertex.secondaryColor, combiner.vertex.alpha );

	GXColor GXcol;

	GXcol.r = GXcastf32u8(rect[0].color.r);
	GXcol.g = GXcastf32u8(rect[0].color.g);
	GXcol.b = GXcastf32u8(rect[0].color.b);
	GXcol.a = GXcastf32u8(rect[0].color.a);

	if ((gDP.otherMode.depthSource == G_ZS_PRIM)||OGL.GXuseAlphaCompare)
	{
		GX_SetZCompLoc(GX_FALSE);	// Do Z-compare after texturing. (i.e. use Ztex)
		cache.GXZTexPrimCnt++;
	}
	else
	{
		GX_SetZCompLoc(GX_TRUE);	// Do Z-compare before texturing.
		cache.GXnoZTexPrimCnt++;
	}

	if (!again)
	{
		//set vertex description here
		OGL_ClearVtxDesc();
		GX_SetVtxDesc(GX_VA_PTNMTXIDX, GX_PNMTX0);
		GX_SetVtxDesc(GX_VA_TEX0MTXIDX, GX_TEXMTX0);
		GX_SetVtxDesc(GX_VA_TEX1MTXIDX, GX_TEXMTX0);
		GX_SetVtxDesc(GX_VA_TEX2MTXIDX, GX_TEXMTX0);
		GX_SetVtxDesc(GX_VA_POS, GX_DIRECT);
		GX_SetVtxDesc(GX_VA_CLR0, GX_DIRECT);
		GX_SetVtxDesc(GX_VA_TEX0, GX_DIRECT);
		GX_SetVtxDesc(GX_VA_TEX1, GX_DIRECT);
		GX_SetVtxDesc(GX_VA_TEX2, GX_DIRECT);
		//set vertex attribute formats here
		GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_POS, GX_POS_XYZ, GX_F32, 0);
		GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_CLR0, GX_CLR_RGBA, GX_RGBA8, 0);
		GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_TEX0, GX_TEX_ST, GX_F32, 0);
		GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_TEX1, GX_TEX_ST, GX_F32, 0);
		GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_TEX2, GX_TEX_ST, GX_F32, 0);
		OGL_rects = OGL_RECTS_TEXTURED;
	}
	GX_Begin(GX_QUADS, GX_VTXFMT0, 4);
		GX_Position3f32( rect[0].x, rect[0].y, rect[0].z );
		GX_Color4u8( GXcol.r, GXcol.g, GXcol.b, GXcol.a ); 
		GX_TexCoord2f32( rect[0].s0, rect[0].t0 );
		GX_TexCoord2f32( rect[0].s1, rect[0].t1 );
		GX_TexCoord2f32( 0.0, 0.0 );
		GX_Position3f32( rect[1].x, rect[0].y, rect[0].z );
		GX_Color4u8(GXcol.r, GXcol.g, GXcol.b, GXcol.a); 
		if (flip)
		{
			GX_TexCoord2f32( rect[0].s0, rect[1].t0 );
			GX_TexCoord2f32( rect[0].s1, rect[1].t1 );
		}
		else	
		{
			GX_TexCoord2f32( rect[1].s0, rect[0].t0 );
			GX_TexCoord2f32( rect[1].s1, rect[0].t1 );
		}
		GX_TexCoord2f32( 0.0, 0.0 );
		GX_Position3f32( rect[1].x, rect[1].y, rect[0].z );
		GX_Color4u8( GXcol.r, GXcol.g, GXcol.b, GXcol.a ); 
		GX_TexCoord2f32( rect[1].s0, rect[1].t0 );
		GX_TexCoord2f32( rect[1].s1, rect[1].t1 );
		GX_TexCoord2f32( 0.0, 0.0 );
		GX_Position3f32( rect[0].x, rect[1].y, rect[0].z );
		GX_Color4u8(GXcol.r, GXcol.g, GXcol.b, GXcol.a); 
		if (flip)
		{
			GX_TexCoord2f32( rect[1].s0, rect[0].t0 );
			GX_TexCoord2f32( rect[1].s1, rect[0].t1 );
		}
		else
		{
			GX_TexCoord2f32( rect[0].s0, rect[1].t0 );
			GX_TexCoord2f32( rect[0].s1, rect[1].t1 );
		}
		GX_TexCoord2f32( 0.0, 0.0 );
	GX_End();

	OGL.GXrenderTexRect = false;
	OGL.GXupdateMtx = true;
	gDP.changed |= CHANGED_SCISSOR;	//Restore scissor in OGL_UpdateStates() before drawing next geometry.
}

void OGL_ClearDepthBuffer()
{
	//Note: OGL_UpdateDepthUpdate() should not need to be called b/c DepthMask is set in OGL_UpdateStates()
	OGL.GXclearDepthBuffer = true;
	gDP.changed |= CHANGED_RENDERMODE;
}

void OGL_ClearColorBuffer( float *color )
{
	OGL.GXclearColor.r = GXcastf32u8(color[0]);
	OGL.GXclearColor.g = GXcastf32u8(color[1]);
	OGL.GXclearColor.b = GXcastf32u8(color[2]);
	OGL.GXclearColor.a = GXcastf32u8(color[3]);

	OGL.GXclearColorBuffer = true;
	gDP.changed |= CHANGED_RENDERMODE;
}

void OGL_SaveScreenshot()
{
}

void
OGL_SwapBuffers()
{
}

void OGL_ReadScreen( void **dest, long *width, long *height )
{
}

void OGL_GXinitDlist()
{
//	if(VI.copy_fb)
//		VIDEO_WaitVSync();

	OGL.frameBufferTextures = glN64_useFrameBufferTextures;
	OGL.enable2xSaI = glN64_use2xSaiTextures;
	OGL.forceBilinear = glN64_use2xSaiTextures;

	// init Ztexture, AlphaCompare, and Texture Clamping
	GX_SetZTexture(GX_ZT_DISABLE,GX_TF_Z8,0);
	OGL.GXuseAlphaCompare = false;
	GX_SetZCompLoc(GX_TRUE);	// Do Z-compare before texturing.
	OGL.GXrenderTexRect = false;
	OGL.GXforceClampS0 = false;
	OGL.GXforceClampT0 = false;
	OGL.GXforceClampS1 = false;
	OGL.GXforceClampT1 = false;
	OGL.GXuseMinMagNearest = false;

	// init fog
	OGL.GXfogStartZ = -1.0f;
	OGL.GXfogEndZ = 1.0f;
	OGL.GXfogColor = (GXColor){0,0,0,255};
	OGL.GXfogType = GX_FOG_NONE;
	GX_SetFog(OGL.GXfogType,OGL.GXfogStartZ,OGL.GXfogEndZ,-1.0,1.0,OGL.GXfogColor);
	OGL.GXupdateFog = false;

	//Reset Modelview matrix
	guMtxIdentity(OGL.GXmodelViewIdent);
	GX_LoadPosMtxImm(OGL.GXmodelViewIdent,GX_PNMTX0);
	GX_LoadTexMtxImm(OGL.GXmodelViewIdent,GX_TEXMTX0,GX_MTX2x4);

	//Reset projection matrix
	guMtx44Identity(OGL.GXcombW);
	guMtx44Identity(OGL.GXprojIdent);
	//N64 Z clip space is backwards, so mult z components by -1
	//N64 Z [-1,1] whereas GC Z [-1,0], so mult by 0.5 and shift by -0.5
	OGL.GXcombW[2][2] = 0.0f;
	OGL.GXcombW[2][3] = -0.5f;
	OGL.GXcombW[3][2] = -1.0f;
	OGL.GXcombW[3][3] = 0.0f;
	OGL.GXprojIdent[2][2] = GXprojZScale; //0.5;
	OGL.GXprojIdent[2][3] = GXprojZOffset; //-0.5;
	GX_LoadProjectionMtx(OGL.GXprojIdent, GX_ORTHOGRAPHIC);
	OGL.GXpolyOffset = false;

	OGL.GXnumVtxMP = 0;
	cache.GXprimDepthCnt = cache.GXZTexPrimCnt = cache.GXnoZTexPrimCnt = 0;

	//Not sure if this is needed.  Clipping is a slow process...
	//Note: gx.h has GX_CLIP_ENABLE and GX_CLIP_DISABLE backwards!!
	GX_SetClipMode(GX_CLIP_ENABLE);
//	GX_SetClipMode(GX_CLIP_DISABLE);

	//These are here temporarily until combining/blending is sorted out...
	//Set PassColor TEV mode
	GX_SetNumChans (1);
	GX_SetNumTexGens (0);
	GX_SetTevOrder (GX_TEVSTAGE0, GX_TEXCOORDNULL, GX_TEXMAP_NULL, GX_COLOR0A0);
	GX_SetTevOp (GX_TEVSTAGE0, GX_PASSCLR);
	//Set CopyModeDraw blend modes here
	GX_SetBlendMode(GX_BM_BLEND, GX_BL_SRCALPHA, GX_BL_INVSRCALPHA, GX_LO_CLEAR); //Fix src alpha
	GX_SetColorUpdate(GX_ENABLE);
	GX_SetAlphaUpdate(GX_ENABLE);
	GX_SetDstAlpha(GX_DISABLE, 0xFF);
//	OGL.GXclearColorBuffer = false;
//	OGL.GXclearDepthBuffer = false;
	OGL.GXclearColor = (GXColor){0,0,0,255};
}

void OGL_ApplyPendingClears()
{
	if (OGL.GXclearColorBuffer || OGL.GXclearDepthBuffer)
		OGL_GXclearEFB();
}

void OGL_GXclearEFB()
{
	//Note: EFB is RGB8, so no need to clear alpha
	if(OGL.GXclearColorBuffer)	GX_SetColorUpdate(GX_ENABLE);
	else						GX_SetColorUpdate(GX_DISABLE);

	if(OGL.GXclearDepthBuffer)	GX_SetZMode(GX_ENABLE,GX_ALWAYS,GX_TRUE);
	else						GX_SetZMode(GX_ENABLE,GX_ALWAYS,GX_FALSE);

	GX_SetNumChans(1);
	GX_SetNumTexGens(0);
	GX_SetNumTevStages(1);
	GX_SetTevOp (GX_TEVSTAGE0, GX_PASSCLR);
	GX_SetTevOrder (GX_TEVSTAGE0, GX_TEXMAP_NULL, GX_TEXMAP_NULL, GX_COLOR0A0);
	GX_SetBlendMode(GX_BM_NONE, GX_BL_ONE, GX_BL_ZERO, GX_LO_CLEAR); 
	GX_SetZTexture(GX_ZT_DISABLE,GX_TF_Z8,0);
	GX_SetZCompLoc(GX_TRUE);	// Do Z-compare before texturing.
	GX_SetAlphaCompare(GX_ALWAYS,0,GX_AOP_AND,GX_ALWAYS,0);
	GX_SetFog(GX_FOG_NONE,0.1,1.0,0.0,1.0,(GXColor){0,0,0,255});
	GX_SetViewport((f32) OGL.GXorigX,(f32) OGL.GXorigY,(f32) OGL.GXwidth,(f32) OGL.GXheight, 0.0f, 1.0f);
	GX_SetScissor((u32) 0,(u32) 0,(u32) OGL.width,(u32) OGL.height);	//Disable Scissor
//	GX_SetScissor(0,0,rmode->fbWidth,rmode->efbHeight);
	GX_SetCullMode (GX_CULL_NONE);
	Mtx44 GXprojection;
	guOrtho(GXprojection, 0, OGL.height, 0, OGL.width, 0.0f, 1.0f);
	GX_LoadProjectionMtx(GXprojection, GX_ORTHOGRAPHIC); 
	GX_LoadPosMtxImm(OGL.GXmodelViewIdent,GX_PNMTX0);

	//set vertex description here
	OGL_ClearVtxDesc();
	GX_SetVtxDesc(GX_VA_PTNMTXIDX, GX_PNMTX0);
	GX_SetVtxDesc(GX_VA_POS, GX_DIRECT);
	GX_SetVtxDesc(GX_VA_CLR0, GX_DIRECT);
	GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_POS, GX_POS_XYZ, GX_F32, 0);
	GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_CLR0, GX_CLR_RGBA, GX_RGBA8, 0);
	f32 ZmaxDepth = (f32) -0xFFFFFF/0x1000000;
	GX_Begin(GX_QUADS, GX_VTXFMT0, 4);
		GX_Position3f32(0.0f, 0.0f, ZmaxDepth);
		GX_Color4u8(OGL.GXclearColor.r, OGL.GXclearColor.g, OGL.GXclearColor.b, OGL.GXclearColor.a); 
		GX_Position3f32((f32) OGL.width, 0.0f, ZmaxDepth);
		GX_Color4u8(OGL.GXclearColor.r, OGL.GXclearColor.g, OGL.GXclearColor.b, OGL.GXclearColor.a); 
		GX_Position3f32((f32) OGL.width,(f32) OGL.height, ZmaxDepth);
		GX_Color4u8(OGL.GXclearColor.r, OGL.GXclearColor.g, OGL.GXclearColor.b, OGL.GXclearColor.a); 
		GX_Position3f32(0.0f,(f32) OGL.height, ZmaxDepth);
		GX_Color4u8(OGL.GXclearColor.r, OGL.GXclearColor.g, OGL.GXclearColor.b, OGL.GXclearColor.a); 
	GX_End();

	OGL.GXclearColorBuffer = false;
	OGL.GXclearDepthBuffer = false;
	OGL.GXupdateMtx = true;
	OGL.GXupdateFog = true;
	GX_SetColorUpdate(GX_ENABLE);
	OGL_UpdateCullFace();
	OGL_UpdateViewport();
	gDP.changed |= CHANGED_SCISSOR | CHANGED_COMBINE | CHANGED_RENDERMODE;	//Restore scissor in OGL_UpdateStates() before drawing next geometry.

/*	OGL.GXclearBufferTex = (u8*) memalign(32,640*480/2);
	GX_SetCopyClear (OGL.GXclearColor, 0xFFFFFF);
	if(OGL.GXclearColorBuffer)	GX_SetColorUpdate(GX_ENABLE);
	else						GX_SetColorUpdate(GX_DISABLE);
	if(OGL.GXclearDepthBuffer)	GX_SetZMode(GX_ENABLE,GX_ALWAYS,GX_TRUE);
	else						GX_SetZMode(GX_ENABLE,GX_ALWAYS,GX_FALSE);
	GX_SetTexCopySrc(0, 0, 640, 480);
	GX_SetTexCopyDst(640, 480, GX_TF_I4, GX_FALSE);
	GX_CopyTex(OGL.GXclearBufferTex, GX_TRUE);
	GX_PixModeSync();
//	GX_DrawDone();
	GX_SetColorUpdate(GX_ENABLE);
	free(OGL.GXclearBufferTex);
	gDP.changed |= CHANGED_RENDERMODE;*/
}
