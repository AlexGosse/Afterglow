/* The Game Boy, Game Boy Color and Game Boy Advance engine (VBA-M, as in Visual Boy Advance GX by Daryl Borth and
 * others) behind core.h. What stands here is what vbasupport.cpp and memmanager.cpp do there, without their menu,
 * drives and screen. GPL v2 or later. */
#include <gccore.h>
#include <ogc/lwp_watchdog.h>
#include <malloc.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <time.h>
#include <zlib.h>
#include "core.h"
#include "stereo.h"
#include "broadway.h"
#include "vbagx.h"
#include "gbaoverrides.h"
#include "drivers/EmulatorAudioDriver.h"
#include "vba/Util.h"
extern "C" {
#include "vba/common/memgzio.h"
}
#include "vba/common/Port.h"
#include "vba/gba/Flash.h"
#include "vba/gba/EEprom.h"
#include "vba/gba/RTC.h"
#include "vba/gba/Sound.h"
#include "vba/gba/GBA.h"
#include "vba/gba/JIT.h"
#include "vba/gba/Globals.h"
#include "vba/gb/gb.h"
#include "vba/gb/gbGlobals.h"
#include "vba/gb/gbCheats.h"
#include "vba/gb/gbSound.h"
#include "vba/gb/gbSGB.h"

#define RATE	32000
#define LOGO	0x104	/* where a Game Boy game has Nintendo's logo */

struct SEmuSettings EmuSettings = { false, true, 0 };
size_t jitArenaSize = 0;

/* ------------------------------------------------------------ asked for by the engine */
extern int gbaSaveType, gbBattery;
extern long soundSampleRate;
int GBAROMSize = 0;
u32 RomIdCode;
#define romSize GBAROMSize
extern bool turboMode, cpuBreakLoop;
void flashAllocate();
void gbCheatsAllocate();
void gbSgbAllocate();

int emulating = 0;
bool frameToRender = true, vbaFrameDone = false;
int systemRedShift, systemGreenShift, systemBlueShift;
int systemSaveUpdateCounter = 0, systemSpeed = 0;
u16 systemColorMap16[0x10000] __attribute__((aligned(4))), systemGbPalette[24];
static bool advance, drawn;
static u32 held[4];
static const EmulatedSystem *machine;

u32 systemGetClock(void)
{
	return ticks_to_millisecs(gettime());
}

/* The engine is told to stop here, so that every call of frame() makes one picture with the newest buttons. */
void systemFrame()
{
	vbaFrameDone = true;
	cpuBreakLoop = true;
}
void systemDrawScreen() { drawn = true; }
bool systemReadJoypads() { return true; }
u32 systemReadJoypad(int which) { return held[which < 0 ? 0 : which]; }
void systemGbBorderOn() {}
void systemGbPrint(u8 *, int, int, int, int, int) {}
void systemMessage(int, const char *, ...) {}
void systemScreenMessage(const char *) {}
void systemSetTitle(const char *) {}
void systemCartridgeRumble(bool) {}
void systemPossibleCartridgeRumble(bool) {}
void updateRumbleFrame() {}
void systemUpdateMotionSensor() {}	/* games with one are for the usual emulator, see load() */
int systemGetSensorX() { return 2047; }
int systemGetSensorY() { return 2047; }
int systemGetSensorZ() { return 0x6C0; }
u8 systemGetSensorDarkness() { return 0xE8; }
extern "C" void *bootmem_calloc(size_t size) { return calloc(1, size); }

/* ------------------------------------------------------------ the sound: pieces of a sixtieth of a second */
#define PIECE	(RATE / 60)
#define PIECES	6
static s16 sound[PIECES * PIECE * 2] __attribute__((aligned(32)));
static int pieces;
class Collect : public EmulatorAudioDriver
{
	public:
		void init() override {}
		void resetAudio() override { pieces = 0; }
		int getUnplayed() override { return 6; }
		double getDynamicRate() override { return 1.0; }	/* play.c does that */
		bool canWrite() override { return pieces < PIECES; }
		u16 *getWriteBuffer() override { return (u16*)sound + pieces * PIECE * 2; }
#ifdef AG_VBA_PPC
		// play.c takes the mixer's native left/right order. Avoid converting
		// to Wii DMA order in flush_samples only to swap the channels back.
		bool wantsLeftFirst() const override { return true; }
		void commitWrite() override { ++pieces; }
#else
		void commitWrite() override	/* it has them the way the Wii's sound chip wants them, right first */
		{
			u32 *p = (u32*)(sound + pieces++ * PIECE * 2);
			ag_gba_stereo(p, PIECE);
		}
#endif
};
static Collect collect;
EmulatorAudioDriver *vbaAudio = &collect;

/* ------------------------------------------------------------ loading */
static void colors(void)
{
	static const u16 green[4] = { 0x1C | 0x1E << 5 | 0x1C << 10, 0x10 | 0x17 << 5 | 0x0B << 10, 0x27 | 0x0C << 5 | 0x0A << 10, 0 };
	int i;
	for (i = 0; i < 24; i++)
		systemGbPalette[i] = green[i & 3];
	systemRedShift = 10;
	systemGreenShift = 5;
	systemBlueShift = 0;
#ifdef AG_VBA_PPC
	ag_gba_map(systemColorMap16);
#else
	for (i = 0; i < 0x10000; i++)
		systemColorMap16[i] = (i & 0x1F) << 10 | (i & 0x3E0) | (i & 0x7C00) >> 10;
#endif
}

static void *fast(u32 size, bool clear = true)	/* main memory is quicker, but there isn't much of it */
{
	void *p = Core_Near(size);
	if (p == NULL)
		p = Core_Alloc(size);
	if (p != NULL && clear)
		memset(p, 0, size);
	return p;
}

/* What the libraries for saving leave in the game: some games only show what they have once they use it. */
enum { NOTHING, EEPROM, SMALL, BIG };
static int marker;
static u32 hadBattery;	/* the size of the one that was read */

static void lookAtRom(u32 *crc)
{
	static const struct { const char *text; int length, is; } is[] = { { "EEPROM_V", 8, EEPROM }, { "SRAM_V", 6, SMALL },
		{ "SRAM_F_V", 8, SMALL }, { "FLASH_V", 7, SMALL }, { "FLASH512_V", 10, SMALL }, { "FLASH1M_V", 9, BIG } };
	int at;
	marker = NOTHING;
	u32 name;
	if (!Core_Look(crc, &name))
	{
		*crc = crc32(crc32(0, NULL, 0), rom, romSize);
		name = 0;
	}
	for (at = name < (u32)romSize ? name : romSize; at + 12 <= romSize && marker == NOTHING; at += 4)
		if (!memcmp(rom + at, "EEPR", 4) || !memcmp(rom + at, "SRAM", 4) || !memcmp(rom + at, "FLAS", 4))
			for (u32 k = 0; k < sizeof(is) / sizeof(is[0]); k++)
				if (memcmp(rom + at, is[k].text, is[k].length) == 0)
				{
					marker = is[k].is;
					break;
				}
}

static bool mirrored(const u8 *p, u32 size)	/* small games that look for themselves further up */
{
	return size > 0xC0 && p[0xAC] == 'F' && size <= 0x800000;
}

static void ownRules(void)	/* ApplyPerImagePreferences() */
{
	const char *const id = (const char*)rom + 0xAC;
	int profile = -1;
	u32 crc, i;
	RomIdCode = rom[0xAC] | rom[0xAD] << 8 | rom[0xAE] << 16 | rom[0xAF] << 24;
	lookAtRom(&crc);
	for (i = 0; i < CRC_COUNT && profile < 0; i++)
		if (crcTable[i].crc32 == crc)
			profile = crcTable[i].profileIndex;
	for (i = 0; i < GAME_ID_COUNT && profile < 0; i++)
		if (strncmp(gameIdTable[i].gameId, id, 4) == 0)
			profile = gameIdTable[i].profileIndex;
	if (profile >= 0 && profile < PROFILE_COUNT)
	{
		const OverrideProfile &p = overrideProfiles[profile];
		if (p.saveType != -1)
			cpuSaveType = p.saveType;
		if (p.rtcEnabled != -1)
			rtcEnable(p.rtcEnabled);
		if (p.mirroringEnabled != -1)
			mirroringEnable = p.mirroringEnabled;
		if (p.flashSize != -1)
			flashSetSize(p.flashSize);
		if (strncmp(id, "V49", 3) == 0)
			rtcEnableWarioRumble(true);
	}
	else if ((id[0] == 'A' || id[0] == 'B') && (id[1] == 'P' || id[1] == 'A') && id[2] != 0 && strchr("ERSDX", id[2]) != NULL)
	{
		cpuSaveType = 3;
		flashSetSize(0x20000);
		rtcEnable(true);
	}
	else if (strncmp(id, "AX4", 3) == 0 || strncmp(id, "A3U", 3) == 0)
	{
		cpuSaveType = 3;
		flashSetSize(0x20000);
	}
	else if (id[0] == 'F')
	{
		cpuSaveType = 1;
		mirroringEnable = true;
	}
	else if (id[0] == 'V')
	{
		cpuSaveType = 2;
		rtcEnableWarioRumble(true);
	}
}

static bool loadAdvance(u8 *from, u32 size, u32 room)
{
	extern u8 *pix;
	const char *const id = (const char*)from + 0xAC;
	u32 *arena;
	u32 most = 0xC00000;
	/* games that want to be tilted or put in the sun: the usual emulator has the Wii Remote's sensors for them */
	if (size < 0x200 || id[0] == 'K' || strncmp(id, "RZW", 3) == 0 || (id[0] == 'U' && id[1] == '3'))
		return false;
	machine = &GBASystem;
	rom = from;
	romSize = size;
	internalRAM = (u8*)fast(0x8000);
	workRAM = (u8*)fast(0x40000);
	vram = (u8*)fast(0x20000);
	paletteRAM = (u8*)fast(0x400);
	oam = (u8*)fast(0x400);
	ioMem = (u8*)fast(0x400);
	bios = (u8*)fast(0x4000);
	pix = (u8*)fast(4 * 241 * 162);
	{
		/* initialize() calls flushCache(), which clears all three tables. */
		BasicBlock *const blocks = (BasicBlock*)fast(HASH_TABLE_SIZE * sizeof(BasicBlock), false);
		BasicBlock **const pages = (BasicBlock**)fast(SMC_MAP_SIZE * sizeof(BasicBlock*), false);
		u8 *const flags = (u8*)fast(SMC_MAP_SIZE, false);
		if (blocks == NULL || pages == NULL || flags == NULL)
			return false;
		arena = (u32*)Core_Code(0x100000, &most);
		if (arena == NULL)
			return false;
		jitArenaSize = most;
		jitCache.initialize(arena, blocks, pages, flags);
	}
	if (workRAM == NULL || bios == NULL || internalRAM == NULL || paletteRAM == NULL || vram == NULL || oam == NULL ||
		pix == NULL || ioMem == NULL)
		return false;
	flashInit();
	eepromInit();
	CPUUpdateRenderBuffers(true);
	soundInit();
	cpuSaveType = 0;
	flashSetSize(0x10000);
	rtcEnable(false);
	rtcEnableWarioRumble(false);
	mirroringEnable = false;
	ownRules();
	if (mirroringEnable && room >= 0x1000000 && size >= 0x10000 && (size & (size - 1)) == 0)
		for (u32 at = size; at < 0x1000000; at += size)
			memcpy(rom + at, rom, size);
	soundReset();
	CPUInit(NULL, false);
	CPUReset();
	soundInit();
	return true;
}

static bool loadGameBoy(u8 *from, u32 size)
{
	if (size < 0x8000 || from[0x147] == 0x22)	/* that one is tilted too */
		return false;
	machine = &GBSystem;
	gbColorFilterAllocate();
	gbCheatsAllocate();
	gbSgbAllocate();
	gbRom = from;
	gbRomSize = size;
	bios = (u8*)calloc(1, 0x100);
	if (!gbUpdateSizes())
		return false;
	soundInit();
	gbEmulatorType = 0;
	gbGetHardwareType();
	gbSoundReset();
	gbSoundSetDeclicking(true);
	gbReset();
	soundInit();
	gbBorderOn = false;
	gbBorderLineSkip = 160;
	gbBorderColumnSkip = gbBorderRowSkip = 0;
	return true;
}

static u32 roomFor(const u8 *from, u32 size)
{
	return mirrored(from, size) ? 0x1000000 + 0x8000 : size + 0x8000;
}

static bool load(u8 *from, u32 size, u32 room, const char *file)
{
	const char *const dot = strrchr(file, '.');
	advance = !(dot != NULL && (strcasecmp(dot, ".gb") == 0 || strcasecmp(dot, ".gbc") == 0 || strcasecmp(dot, ".cgb") == 0 ||
		strcasecmp(dot, ".sgb") == 0 || strcasecmp(dot, ".dmg") == 0));
	soundSampleRate = RATE;
	colors();
	hadBattery = 0;
	flashAllocate();
	if (!(advance ? loadAdvance(from, size, room) : loadGameBoy(from, size)))
		return false;
	emulating = 1;
	return true;
}

static void close(void)
{
	emulating = 0;
	jitCache.destroy();
}

static void reset(void)
{
	machine->emuReset();
}

static float rate(void)
{
	return 59.7275f;
}

static int soundRate(void)
{
	return RATE;
}

static void frame(const u32 pad[4], bool draw, CoreFrame *out)
{
	extern u8 *pix;
	int i;
#ifdef AG_VBA_PPC
	static_assert(CORE_A == 1 && CORE_B == 2 && CORE_SELECT == 4 && CORE_START == 8 &&
		CORE_UP == 16 && CORE_DOWN == 32 && CORE_LEFT == 64 && CORE_RIGHT == 128 &&
		CORE_L == 1024 && CORE_R == 2048, "Update ag_gba_pads for the new button layout");
	ag_gba_pads(pad, held);
#else
	static const u16 is[][2] = { { CORE_A, 1 }, { CORE_B, 2 }, { CORE_SELECT, 4 }, { CORE_START, 8 }, { CORE_RIGHT, 16 },
		{ CORE_LEFT, 32 }, { CORE_UP, 64 }, { CORE_DOWN, 128 }, { CORE_R, 256 }, { CORE_L, 512 } };
	for (i = 0; i < 4; i++)
	{
		u32 b = 0;
		for (u32 k = 0; k < sizeof(is) / sizeof(is[0]); k++)
			if (pad[i] & is[k][0])
				b |= is[k][1];
		/* a real one can't do this, and it breaks some games */
		if ((b & 48) == 48) b &= ~48;
		if ((b & 192) == 192) b &= ~192;
		held[i] = b;
	}
#endif
	drawn = vbaFrameDone = false;
	frameToRender = draw;
	pieces = 0;
	for (i = 0; i < 4 && !vbaFrameDone; i++)	/* a piece is a little less than a picture */
		machine->emuMain(machine->emuCount);
	out->pixels = drawn && draw ? (u16*)pix + (advance ? 242 : 0) : NULL;
	out->five = true;
	out->width = advance ? 240 : 160;
	out->height = advance ? 160 : 144;
	out->pitch = out->width + 2;
	out->shape = (float)out->width / out->height;
	out->tall = 0;
	out->sound = sound;
	out->samples = pieces * PIECE;
}

/* ------------------------------------------------------------ the battery */
#define CLOCK	(10 * sizeof(int) + sizeof(time_t))	/* behind the memory of a Game Boy game with a clock */


static u32 gameBoy(void *to, u32 room)
{
	/* The clock goes on by itself: it only is a change when the game has written something too, or the card would
	 * be written to all the time. The file says when it was, so nothing is lost. */
	static u8 clock[128];
	static u32 last;
	static u8 all[0x20000 + 0x200];
	u32 ram, size, crc;
	const int type = gbRom[0x147];
	if (!gbBattery || gbRamSize > 0x20000)
		return 0;
	size = MemgbWriteBatteryFile((char*)all);
	if (to == NULL || size == 0)
	{
		last = 0;
		return size;
	}
	if (size > room)
		return 0;
	ram = type == 0x0F || type == 0x10 ? size - CLOCK : type == 0xFD ? gbRamSizeMask + 1 : size;
	if (ram > size)
		ram = size;
	memcpy(to, all, size);
	if (size > ram && size - ram <= sizeof(clock))
	{
		crc = crc32(1, all, ram);
		if (crc != last)
			memcpy(clock, all + ram, size - ram);
		last = crc;
		memcpy((u8*)to + ram, clock, size - ram);
	}
	return size;
}

static u32 battery(void *to, u32 room)
{
	int type = gbaSaveType;
	const u8 *from = flashSaveMemory;
	u32 n = 0;
	if (!advance)
		return gameBoy(to, room);
	if (type == 0)
		type = eepromInUse ? 3 : saveType == 1 || saveType == 2 ? saveType : 0;
	if (type == 1)
		n = 0x10000;
	else if (type == 2)
		n = flashSize;
	else if (type == 3)
		n = eepromSize;
	else if (type == 0)	/* it hasn't used it yet */
	{
		n = hadBattery != 0 ? hadBattery : marker == EEPROM ? 512 : marker == SMALL ? 0x10000 : marker == BIG ? 0x20000 : 0;
		if (n == 0x8000)
			n = 0x10000;
	}
	if (type == 3 || n == 512 || n == 0x2000)
		from = eepromData;
	if (n != 0 && to != NULL)
	{
		if (n > room)
			return 0;
		memcpy(to, from, n);
	}
	return n;
}

static bool setBattery(const void *from, u32 size)
{
	if (!advance)
	{
		if (size >= 4 && *(const u32*)from == 0xD831A757)	/* several games' saves in one, by Goomba */
			return false;
		if (size > 0x20000 + 0x200 || !MemgbReadBatteryFile((char*)from, size))
			return false;
		return true;
	}
	if (size == 0x10010 || size == 0x20010 || size == 0x8010 || size == 0x2010 || size == 0x210)	/* a clock that others add */
		size -= 16;
	if (size == 512 || size == 0x2000)
		memcpy(eepromData, from, size);
	else if (size == 0x8000 || size == 0x10000 || size == 0x20000)
	{
		memcpy(flashSaveMemory, from, size);
		flashSetSize(size == 0x20000 ? 0x20000 : 0x10000);
	}
	else
		return false;
	hadBattery = size;
	return true;
}

/* ------------------------------------------------------------ states, the same as Visual Boy Advance GX's */
static u32 state(void *to, u32 room)
{
	u32 n;
	if (!machine->emuWriteMemState((char*)to, room))
		return 0;
	n = memgzDataSize((char*)to) + 8;
	return n <= room ? n : 0;
}

static bool setState(const void *from, u32 size)
{
	return machine->emuReadMemState((char*)from, size);
}

extern "C" const Core core_gba = { "gba", load, close, reset, rate, soundRate, frame, battery, setBattery, state, setState, roomFor };
