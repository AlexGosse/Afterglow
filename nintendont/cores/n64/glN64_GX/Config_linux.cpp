/**
 * glN64_GX - Config_linux.cpp
 * Copyright (C) 2003 Orkin
 * Copyright (C) 2008, 2009 sepp256 (Port to Wii/Gamecube/PS3)
 *
 * glN64 homepage: http://gln64.emulation64.com
 * Wii64 homepage: http://www.emulatemii.com
 * email address: sepp256@gmail.com
 *
**/

#include <gccore.h>

#include "../main/winlnxdefs.h"
#include <string.h>
#include <stdlib.h>

#include "Config.h"
#include "glN64.h"
#include "RSP.h"
#include "Textures.h"
#include "OpenGL.h"

Config config;

char glN64_useFrameBufferTextures = 0;
char glN64_use2xSaiTextures = 0;

void Config_LoadConfig()
{
	static int loaded = 0;

	if (loaded)
		return;

	loaded = 1;

	// GX configuration
	OGL.fullscreenWidth = 640;
	OGL.fullscreenHeight = 480;
	OGL.windowedWidth = 640;
	OGL.windowedHeight = 480;
	OGL.forceBilinear = glN64_use2xSaiTextures;
	OGL.enable2xSaI = glN64_use2xSaiTextures;
	OGL.fog = 1;
	OGL.textureBitDepth = 1; // normal (16 & 32 bits)
	OGL.frameBufferTextures = glN64_useFrameBufferTextures;
	OGL.usePolygonStipple = 0;
	cache.maxBytes = GX_TEXTURE_CACHE_SIZE;

}

void Config_DoConfig()
{
	Config_LoadConfig();

}
