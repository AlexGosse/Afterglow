/* The NES engine (FCEUX, as in FCE Ultra GX by Daryl Borth and others, GPL v2 or later) behind core.h.
 * What stands here is what fceugx.cpp, fceuload.cpp, fceusupport.cpp, fceuram.cpp and fceustate.cpp do there, without
 * their menu, drives and screen. GPL v2 or later. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <zlib.h>
#include "core.h"
#include "types.h"
#include "git.h"
#include "file.h"
#include "fceu.h"
#include "driver.h"
#include "input.h"
#include "cart.h"
#include "ines.h"
#include "unif.h"
#include "palette.h"
#include "ppu.h"
#include "sound.h"
#include "state.h"
#include "video.h"
#include "emufile.h"
#include "expand.h"
#include "kernels.h"

#define RATE	32000
#define WIDTH	256
#define HEIGHT	240

extern FCEUGI *GameInfo;
extern uint8 *XBuf;
extern CartInfo iNESCart, UNIFCart;
extern int iNESLoad(const char *name, FCEUFILE *fp, int OverwriteVidMode);
extern int UNIFLoad(const char *name, FCEUFILE *fp);
extern int NSFLoad(const char *name, FCEUFILE *fp);
extern int FDSLoad(const char *name, FCEUFILE *fp);
extern uint8 *FDSBIOS;

/* asked for by the engine */
bool turbo = false, paldeemphswap = false, swapDuty = false;
int eoptions = 0, dendy = 0, KillFCEUXonFrame = 0, FDSSwitchRequested = 0;
int fskip = 0, fskipc = 0, frameskip = 0, turbomode = 0;
static u16 colors[256];
static u8 rgb[256][3];
void FCEUD_SetPalette(uint8 i, uint8 r, uint8 g, uint8 b)
{
	rgb[i][0] = r; rgb[i][1] = g; rgb[i][2] = b;
	colors[i] = (r & 0xF8) << 8 | (g & 0xFC) << 3 | b >> 3;
}
void FCEUD_GetPalette(uint8 i, uint8 *r, uint8 *g, uint8 *b) { *r = rgb[i][0]; *g = rgb[i][1]; *b = rgb[i][2]; }
FILE *FCEUD_UTF8fopen(const char *, const char *) { return NULL; }
EMUFILE_FILE *FCEUD_UTF8_fstream(const char *, const char *) { return NULL; }
bool FCEUD_ShouldDrawInputAids() { return false; }
void FCEUD_PrintError(const char *) {}
void FCEUD_Message(const char *) {}
void FCEUD_VideoChanged() {}
static unsigned int keys[256];
unsigned int *GetKeyboard(void) { return keys; }
FCEUFILE *FCEUD_OpenArchiveIndex(ArchiveScanRecord&, std::string&, int) { return NULL; }
FCEUFILE *FCEUD_OpenArchive(ArchiveScanRecord&, std::string&, std::string*) { return NULL; }
ArchiveScanRecord FCEUD_ScanArchive(std::string) { return ArchiveScanRecord(); }
int FCEUD_SendData(void *, uint32) { return 1; }
int FCEUD_RecvData(void *, uint32) { return 0; }
void FCEUD_NetworkClose(void) {}
void FCEUD_NetplayText(uint8 *) {}
#define NOTHING(f) void f(void) {}
NOTHING(FCEUD_HideMenuToggle)
NOTHING(FCEUD_TurboOn)
NOTHING(FCEUD_TurboOff)
NOTHING(FCEUD_TurboToggle)
NOTHING(FCEUD_SaveStateAs)
NOTHING(FCEUD_LoadStateFrom)
NOTHING(FCEUD_MovieRecordTo)
NOTHING(FCEUD_MovieReplayFrom)
NOTHING(FCEUD_ToggleStatusIcon)
NOTHING(FCEUD_FlushTrace)
NOTHING(FCEUD_DebugBreakpoint)
NOTHING(FCEUD_SoundToggle)
NOTHING(FCEUD_AviRecordTo)
NOTHING(FCEUD_AviStop)
void FCEUI_AviVideoUpdate(const unsigned char *) {}
int FCEUD_ShowStatusIcon(void) { return 0; }
bool FCEUI_AviIsRecording(void) { return false; }
bool FCEUI_AviEnableHUDrecording() { return false; }
void FCEUI_SetAviEnableHUDrecording(bool) {}
bool FCEUI_AviDisableMovieMessages() { return true; }
const char *FCEUD_GetCompilerString() { return NULL; }
void FCEUI_UseInputPreset(int) {}
void FCEUD_SoundVolumeAdjust(int) {}
void FCEUD_SetEmulationSpeed(int) {}
void GetMouseData(uint32 (&)[3]) {}

static u32 joys;	/* a byte for each controller */
static u16 picture[WIDTH * HEIGHT] __attribute__((aligned(32)));
static s16 sound[2 * 2048] __attribute__((aligned(4)));
static u32 extraBefore;
static int diskAt;	/* turning a disk takes a moment: 0 nothing to do */

static bool load(u8 *rom, u32 size, u32, const char *file)
{
	static bool ready = false;
	int result;
	if (!ready && !FCEUI_Initialize())
		return false;
	ready = true;
	FCEUI_SetGameGenie(false);
	FCEUI_SetSoundQuality(1);
	FCEUI_SetSoundVolume(100);
	FCEUI_SetLowPass(0);
	FCEUI_DisableSpriteLimitation(0);
	GameInfo = new FCEUGI();
	GameInfo->filename = strdup(file);
	GameInfo->archiveCount = 0;
	GameInfo->name = 0;
	GameInfo->type = GIT_CART;
	GameInfo->vidsys = (EGIV)2;	/* by the game: NTSC unless it says PAL */
	GameInfo->input[0] = GameInfo->input[1] = SI_UNSET;
	GameInfo->inputfc = SIFC_UNSET;
	GameInfo->cspecial = SIS_NONE;
	FCEUI_Sound(RATE);

	FCEUFILE *fp = new FCEUFILE();
	fp->size = size;
	fp->filename = file;
	fp->mode = FCEUFILE::READ;
	fp->stream = new EMUFILE_MEMFILE(rom, size);
	result = iNESLoad(file, fp, 1);
	if (result == LOADER_INVALID_FORMAT)
		result = UNIFLoad(file, fp);
	/* sound files (NSF) and disks, which need a file of Nintendo's, are for the other emulator */
	delete fp;
	if (result != LOADER_OK)
	{
		GameInfo = 0;
		return false;
	}
	FCEU_ResetVidSys();
	PowerNES();
	FCEU_ResetPalette();
	FCEU_ResetMessages();
	joys = 0;
	FCEUI_SetInputFourscore(false);
	FCEUI_SetInput(0, SI_GAMEPAD, &joys, 0);
	FCEUI_SetInput(1, SI_GAMEPAD, &joys, 0);
	extraBefore = 0;
	diskAt = 0;
	return true;
}

static void close(void)
{
	if (GameInfo)
		FCEUI_CloseGame();
	GameInfo = 0;
}

static float rate(void)
{
	return FCEUI_GetCurrentVidSystem(NULL, NULL) == 1 ? 50.0070f : 60.0988f;
}

static int soundRate(void)
{
	return RATE;
}

static void frame(const u32 pad[4], bool draw, CoreFrame *out)
{
	uint8 *gfx = NULL;
	int32 *wave = NULL, n = 0;
	static bool four = false;
	const bool wantFour = pad[2] || pad[3];
	if (wantFour && !four)	/* only once a third controller is used: some games mind the adapter */
	{
		four = true;
		FCEUI_SetInputFourscore(true);
	}
#if NES_BROADWAY
	joys = nes_pack_pads(pad);
#else
	joys = 0;
	for (int i = 0; i < 4; i++)
	{
		u32 b = pad[i] & 0xFF;	/* the first eight are in the NES's own order */
		/* a real controller can't do this, and it breaks some games */
		if ((b & (CORE_LEFT | CORE_RIGHT)) == (CORE_LEFT | CORE_RIGHT)) b &= ~(CORE_LEFT | CORE_RIGHT);
		if ((b & (CORE_UP | CORE_DOWN)) == (CORE_UP | CORE_DOWN)) b &= ~(CORE_UP | CORE_DOWN);
		joys |= b << (8 * i);
	}
#endif
	if ((pad[0] & CORE_EXTRA) && !extraBefore && GameInfo->type == GIT_VSUNI)
		FCEUI_VSUniCoin();
	extraBefore = pad[0] & CORE_EXTRA;
	FCEUI_Emulate(&gfx, &wave, &n, draw ? 0 : 1);
	if (n > (int)(sizeof(sound) / 4))
		n = sizeof(sound) / 4;
#if NES_BROADWAY
	nes_stereo(sound, wave, n);
#else
	for (int i = 0; i < n; i++)
		sound[i * 2] = sound[i * 2 + 1] = wave[i];
#endif
	out->pixels = NULL;
	if (draw && gfx != NULL)
	{
		NES_Expand(picture, gfx, colors, WIDTH * HEIGHT);
		out->pixels = picture;
	}
	out->width = out->pitch = WIDTH;
	out->height = HEIGHT;
	out->shape = 256.f * (8 / 7.f) / 240;	/* an NES pixel is a little wide */
	out->sound = sound;
	out->samples = n;
}

/* fceuram.cpp: the pieces one after the other */
static u32 pieces(void *data, u32 room, bool in)
{
	CartInfo *cart = GameInfo->type == GIT_VSUNI ? &UNIFCart : &iNESCart;
	u32 at = 0;
	if (GameInfo->type != GIT_CART && GameInfo->type != GIT_VSUNI)
		return 0;
	if (GameInfo->type == GIT_CART && !cart->battery && UNIFCart.battery)
		cart = &UNIFCart;
	if (!cart->battery)
		return 0;
	for (size_t x = 0; x < cart->SaveGame.size(); x++)
	{
		uint8 *p = cart->SaveGame[x].bufptr;
		const u32 n = cart->SaveGame[x].buflen;
		if (p == NULL)
			continue;
		if (data != NULL && at + n > room)
			return in ? at : 0;
		if (data != NULL && in)
			memcpy(p, (u8*)data + at, n);
		else if (data != NULL)
			memcpy((u8*)data + at, p, n);
		at += n;
	}
	return at;
}

static u32 battery(void *to, u32 room)
{
	return pieces(to, room, false);
}

static bool setBattery(const void *from, u32 size)
{
	const u32 want = pieces(NULL, 0, false);
	/* A PocketNES save looks like one but isn't: that stays with the other emulator. */
	if (want == 0 || size < want)
		return false;
	pieces((void*)from, size, true);
	ResetNES();
	return true;
}

static u32 state(void *to, u32 room)
{
	EMUFILE_MEMFILE f(0x40000);
	if (!FCEUSS_SaveMS(&f, Z_BEST_SPEED))
		return 0;
	const u32 n = f.size();
	if (n > room)
		return 0;
	memcpy(to, f.buf(), n);
	return n;
}

static bool setState(const void *from, u32 size)
{
	EMUFILE_MEMFILE f((void*)from, size);
	return FCEUSS_LoadFP(&f, SSLOADPARAM_BACKUP);
}

extern "C" const Core core_nes = { "nes", load, close, ResetNES, rate, soundRate, frame, battery, setBattery, state, setState };
