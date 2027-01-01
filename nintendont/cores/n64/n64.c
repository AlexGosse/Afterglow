/* The Nintendo 64 inside the menu: what is around the parts of Wii64 (Mike Slegeir, sepp256, emu_kidid and others, GPLv2)
 * and glN64 (Orkin) in this folder, in place of Wii64's own program, menus, files, sound and controllers. See ../include/core.h.
 *
 * Unlike the other engines this one draws with the graphics chip itself. A turn of frame() goes on until the N64's TV has
 * drawn one picture; when the game has finished a new one in between, Core_Picture() puts it on the screen. GPLv2. */
#include <gccore.h>
#include <stdbool.h>
#include <stdio.h>
#include <zlib.h>
#include "core.h"
#include "main/winlnxdefs.h"
#include "main/plugin.h"
#include "main/rom.h"
#include "main/ROM-Cache.h"
#include "main/gamehacks.h"
#include "main/timers.h"
#include "main/wii64config.h"
#include "gc_memory/memory.h"
#include "gc_memory/tlb.h"
#include "gc_memory/pif.h"
#include "gc_memory/flashram.h"
#include "gc_memory/Saves.h"
#include "gc_memory/MEM2.h"
#include "r4300/r4300.h"
#include "r4300/macros.h"
#include "r4300/interupt.h"
#include "r4300/Recomp-Cache.h"

/* ------------------------------------------------------------ what Wii64's program knew */
CONTROL Controls[4];
char screenMode = 0, nativeOutput = 0;
rom_header ROM_HEADER;
rom_settings ROM_SETTINGS;
int rom_length;
unsigned int code_size;
void *code_place;
void (*fBRead)(DWORD addr) = NULL;
void (*fBWrite)(DWORD addr, DWORD size) = NULL;
void (*fBGetFrameBufferInfo)(void *p) = NULL;
extern char renderCpuFramebuffer, enablegDPUpdateColorImage;
extern int no_audio_delay;
void gfx_set_window(int x, int y, int width, int height);
void gfx_changed(void);
void gfx_next_picture(void);
void gfx_behind(bool is);
extern unsigned int gfx_left_out;
void cpu_go(void);
void cpu_restart(void);
void init_vi_clock_refresh_rate(void);

int getVmodeAA(void)
{
	extern GXRModeObj *rmode;
	return rmode->aa;
}

#if defined(__powerpc__) && !defined(AFTERGLOW_PORTABLE)
#define N64_NATIVE_IO 1
/* The final core link localizes these names. Verify the plugin ABI at build time. */
_Static_assert(__builtin_offsetof(AUDIO_INFO, AI_DRAM_ADDR_REG) == 32 &&
	__builtin_offsetof(AUDIO_INFO, AI_LEN_REG) == 36 &&
	__builtin_offsetof(AUDIO_INFO, AI_DACRATE_REG) == 48, "audio register offsets");
_Static_assert(sizeof(CorePad) == 8 && __builtin_offsetof(CorePad, x) == 4 &&
	__builtin_offsetof(CorePad, y) == 5 && __builtin_offsetof(CorePad, there) == 6 &&
	sizeof(BUTTONS) == 4 && sizeof(CONTROL) == 12 && PLUGIN_MEMPAK == 2, "controller layout");
AUDIO_INFO audio __asm__("ag_n64_audio");
#else
static AUDIO_INFO audio;
#endif

/* ------------------------------------------------------------ memory */
void *N64_Malloc(size_t size)
{
	void *const p = size <= 8192 ? Core_Near(size) : NULL;
	return p != NULL ? p : Core_Alloc(size);
}

void *N64_Calloc(size_t n, size_t size)
{
	void *const p = N64_Malloc(n * size);
	if (p != NULL)
		memset(p, 0, n * size);
	return p;
}

/* ------------------------------------------------------------ the cartridge
 * It starts with the first pieces. Up to KEEP every piece has a place of its own, which the menu fills while the game runs.
 * Of a bigger one there are the pieces that were used last. */
#define PIECE	0x10000
#define PIECES	(CORE_N64_KEEP / PIECE)
static u8 *rom;
#if defined(__powerpc__) && !defined(AFTERGLOW_PORTABLE)
#if CORE_N64_KEEP != 0x1000000 || CORE_N64_PRELOAD != 0x110000
#error Update the cartridge.S layout to match the cache configuration
#endif
extern int ag_cart_init(u8 *file, u32 size);
#else
static bool whole;
static enum { STRAIGHT, HALVES, WORDS } order;	/* how the file has the bytes */
static s16 placeOf[0x4000000 / PIECE];		/* of a piece of the game, -1: not there */
static s16 holds[PIECES];			/* the piece in a place, -1: none */
static u32 lastUse[PIECES], uses;
#if CORE_N64_PRELOAD < PIECE || CORE_N64_PRELOAD > CORE_N64_KEEP || CORE_N64_PRELOAD % PIECE
#error Invalid N64 preload size
#endif

static void straighten(u8 *p, u32 size)
{
	u32 *w = (u32*)p, *const end = (u32*)(p + (size & ~3));
	if (order == HALVES)
		for (; w < end; w++)
			*w = (*w & 0x00FF00FF) << 8 | (*w >> 8 & 0x00FF00FF);
	else if (order == WORDS)
		for (; w < end; w++)
			*w = __builtin_bswap32(*w);
}

static u8 *pieceAt(u32 at)
{
	const u32 i = at / PIECE;
	int p = placeOf[i];
	if (p < 0)
	{
		if (i < PIECES && holds[i] < 0)
			p = i;
		else
		{
			int j;
			for (p = 0, j = 1; j < PIECES; j++)
				if (lastUse[j] <= lastUse[p])	/* the last one: unused places follow the untouched first pieces */
					p = j;
			if (holds[p] >= 0)
				placeOf[holds[p]] = -1;
		}
		{
			const u32 there = rom_length - i * PIECE, n = there < PIECE ? there : PIECE;
			u8 *const to = rom + p * PIECE;
			if (!Core_Read(i * PIECE, to, n))
				memset(to, 0, n);
			memset(to + n, 0, PIECE - n);
			straighten(to, n);
		}
		holds[p] = i;
		placeOf[i] = p;
	}
	lastUse[p] = ++uses;
	return rom + p * PIECE;
}

void *ROMCache_pointer(u32 at)
{
	static u8 nothing[PIECE] ATTRIBUTE_ALIGN(8);
	if (at >= (u32)rom_length)
		return nothing + (at & (PIECE - 1));
	return whole ? rom + at : pieceAt(at) + (at & (PIECE - 1));
}

void ROMCache_read(u8 *to, u32 at, u32 size)
{
	if (at >= (u32)rom_length)
		return;
	if (size > rom_length - at)
		size = rom_length - at;
	if (whole)
	{
		memcpy(to, rom + at, size);
		return;
	}
	while (size > 0)
	{
		const u32 in = at & (PIECE - 1), n = size < PIECE - in ? size : PIECE - in;
		memcpy(to, pieceAt(at) + in, n);
		to += n;
		at += n;
		size -= n;
	}
}

#endif /* portable cartridge implementation */

static bool has(const char *const *list, int n)
{
	int i;
	for (i = 0; i < n; i++)
		if (memcmp(&ROM_HEADER.Cartridge_ID, list[i], 2) == 0)
			return true;
	return false;
}

/* Which games keep 2 KB on their chip and not 512 bytes, from Wii64's list: the two letters, then the countries. */
static bool bigChip(void)
{
	static const char *const list[] = { "D3J", "D4J", "B7EJPU", "GTJ", "FUEP", "CWEP", "CZJ", "D6J", "DOEJP", "D2J", "3DJ", "MXEJP", "X7E",
		"GCEP", "IMJ", "K4EJP", "NBEP", "MVEJP", "M8EJP", "EVJ", "PPJ", "UBJ", "PDEJP", "R7J", "RZEP", "EPEJP", "YSEJP" };
	u32 i;
	for (i = 0; i < sizeof(list) / sizeof(list[0]); i++)
		if (memcmp(&ROM_HEADER.Cartridge_ID, list[i], 2) == 0 && ROM_HEADER.Country_code != 0 && strchr(list[i] + 2, ROM_HEADER.Country_code) != NULL)
			return true;
	return false;
}

/* The N64 has 4 MB, and 8 with the Expansion Pak. Only games that do something with it get it, because the memory it takes
 * is what makes the others fast: there the recompiled code stays. */
static bool wantsExpansion(void)
{
	static const char *const list[] = { "DO" /* Donkey Kong 64 */, "ZS" /* Majora's Mask */, "PD" /* Perfect Dark */ };
	const u8 *const id = (const u8*)&ROM_HEADER.Cartridge_ID;
	if (has(list, sizeof(list) / sizeof(list[0])))
		return true;
	if (id[0] < '0' || id[0] > 'Z' || id[1] < '0' || id[1] > 'Z')
		return true;	/* homemade: it may want anything */
	return memcmp(id, "SM", 2) == 0 && rom_length > 0x800000;	/* Super Mario 64 with other levels */
}

/* ------------------------------------------------------------ the time */
extern R4300 r4300;
#ifdef N64_NATIVE_IO
bool pal __asm__("ag_n64_pal");
#else
static bool pal;
#endif

void N64_Vertical(void)
{
	r4300.stop = 1;
}

void new_vi(void)
{
	N64_Vertical();
}

void dlist_incomplete(void)
{
}

void new_frame(void)
{
	void (*const hack)(void) = (void (*)(void))GetGameSpecificHack();
	if (hack != NULL)
		hack();
}

void N64_Picture(void)
{
	const bool changed = Core_Picture();
	gfx_next_picture();
	if (changed)
		gfx_changed();	/* something was drawn over it */
}

/* ------------------------------------------------------------ the sound */
#define HEARD	8192		/* pairs in one turn: a quarter of a second */
#ifdef N64_NATIVE_IO
_Static_assert(HEARD == 8192, "io.S sample capacity");
s16 heard[HEARD][2] __asm__("ag_n64_samples") ATTRIBUTE_ALIGN(32);
int heardNow __asm__("ag_n64_count");
int rateNow __asm__("ag_n64_rate") = 32000;
extern void setPads(const CorePad p[4]) __asm__("ag_n64_pads");
#else
static s16 heard[HEARD][2] ATTRIBUTE_ALIGN(32);
static int heardNow = 0, rateNow = 32000;

void aiDacrateChanged(int system)
{
	const int r = (pal ? 49656530 : 48681812) / (*audio.AI_DACRATE_REG + 1);
	(void)system;
	if (r >= 4000 && r <= 96000)
		rateNow = r;
}

void aiLenChanged(void)
{
	const u32 from = *audio.AI_DRAM_ADDR_REG & ram_mask & ~7;
	u32 n = *audio.AI_LEN_REG & 0x3FFF8;
	if (n > ram_size - from)
		n = ram_size - from;
	n /= 4;
	if (n > (u32)(HEARD - heardNow))
		n = HEARD - heardNow;
	memcpy(heard[heardNow], (u8*)rdram + from, n * 4);
	heardNow += n;
}

DWORD aiReadLength(void)
{
	return 0;
}

void processAList(void)
{
}

/* ------------------------------------------------------------ the controllers */
static CorePad pads[4];

void getKeys(int i, BUTTONS *to)
{
	const CorePad *const p = &pads[i];
	const u32 b = p->held;
	to->Value = 0;
	to->A_BUTTON = (b & CORE_A) != 0;
	to->B_BUTTON = (b & CORE_B) != 0;
	to->Z_TRIG = (b & CORE_Z) != 0;
	to->START_BUTTON = (b & CORE_START) != 0;
	to->U_DPAD = (b & CORE_UP) != 0;
	to->D_DPAD = (b & CORE_DOWN) != 0;
	to->L_DPAD = (b & CORE_LEFT) != 0;
	to->R_DPAD = (b & CORE_RIGHT) != 0;
	to->L_TRIG = (b & CORE_L) != 0;
	to->R_TRIG = (b & CORE_R) != 0;
	to->U_CBUTTON = (b & CORE_C_UP) != 0;
	to->D_CBUTTON = (b & CORE_C_DOWN) != 0;
	to->L_CBUTTON = (b & CORE_C_LEFT) != 0;
	to->R_CBUTTON = (b & CORE_C_RIGHT) != 0;
	to->X_AXIS = p->x;
	to->Y_AXIS = p->y;
}

void readController(int i, BYTE *command)
{
}

void controllerCommand(int i, BYTE *command)
{
}

static void setPads(const CorePad p[4])
{
	int i;
	memcpy(pads, p, sizeof(pads));
	for (i = 0; i < 4; i++)
	{
		Controls[i].Present = i == 0 || p[i].there;
		Controls[i].RawData = 0;
		Controls[i].Plugin = PLUGIN_MEMPAK;
	}
}

#endif /* portable audio and controllers */

/* ------------------------------------------------------------ on and off */
static bool opened = false;

static void connect(void)
{
	static int cycles;
	GFX_INFO g;
	RSP_INFO r;
	memset(&g, 0, sizeof(g));
	g.MemoryBswaped = 1;
	g.HEADER = (BYTE*)&ROM_HEADER;
	g.RDRAM = (BYTE*)rdram;
	g.DMEM = (BYTE*)SP_DMEM;
	g.IMEM = (BYTE*)SP_IMEM;
	g.MI_INTR_REG = &MI_register.mi_intr_reg;
	g.DPC_START_REG = &dpc_register.dpc_start;
	g.DPC_END_REG = &dpc_register.dpc_end;
	g.DPC_CURRENT_REG = &dpc_register.dpc_current;
	g.DPC_STATUS_REG = &dpc_register.dpc_status;
	g.DPC_CLOCK_REG = &dpc_register.dpc_clock;
	g.DPC_BUFBUSY_REG = &dpc_register.dpc_bufbusy;
	g.DPC_PIPEBUSY_REG = &dpc_register.dpc_pipebusy;
	g.DPC_TMEM_REG = &dpc_register.dpc_tmem;
	g.VI_STATUS_REG = &vi_register.vi_status;
	g.VI_ORIGIN_REG = &vi_register.vi_origin;
	g.VI_WIDTH_REG = &vi_register.vi_width;
	g.VI_INTR_REG = &vi_register.vi_v_intr;
	g.VI_V_CURRENT_LINE_REG = &vi_register.vi_current;
	g.VI_TIMING_REG = &vi_register.vi_burst;
	g.VI_V_SYNC_REG = &vi_register.vi_v_sync;
	g.VI_H_SYNC_REG = &vi_register.vi_h_sync;
	g.VI_LEAP_REG = &vi_register.vi_leap;
	g.VI_H_START_REG = &vi_register.vi_h_start;
	g.VI_V_START_REG = &vi_register.vi_v_start;
	g.VI_V_BURST_REG = &vi_register.vi_v_burst;
	g.VI_X_SCALE_REG = &vi_register.vi_x_scale;
	g.VI_Y_SCALE_REG = &vi_register.vi_y_scale;
	g.SP_STATUS_REG = &sp_register.sp_status_reg;
	g.CheckInterrupts = check_interupt;
	initiateGFX(g);

	memset(&audio, 0, sizeof(audio));
	audio.AI_DRAM_ADDR_REG = &ai_register.ai_dram_addr;
	audio.AI_LEN_REG = &ai_register.ai_len;
	audio.AI_DACRATE_REG = &ai_register.ai_dacrate;

	memset(&r, 0, sizeof(r));
	r.MemoryBswaped = 1;
	r.RDRAM = (BYTE*)rdram;
	r.DMEM = (BYTE*)SP_DMEM;
	r.IMEM = (BYTE*)SP_IMEM;
	r.MI_INTR_REG = &MI_register.mi_intr_reg;
	r.SP_MEM_ADDR_REG = &sp_register.sp_mem_addr_reg;
	r.SP_DRAM_ADDR_REG = &sp_register.sp_dram_addr_reg;
	r.SP_RD_LEN_REG = &sp_register.sp_rd_len_reg;
	r.SP_WR_LEN_REG = &sp_register.sp_wr_len_reg;
	r.SP_STATUS_REG = &sp_register.sp_status_reg;
	r.SP_DMA_FULL_REG = &sp_register.sp_dma_full_reg;
	r.SP_DMA_BUSY_REG = &sp_register.sp_dma_busy_reg;
	r.SP_PC_REG = &rsp_register.rsp_pc;
	r.SP_SEMAPHORE_REG = &sp_register.sp_semaphore_reg;
	r.DPC_START_REG = &dpc_register.dpc_start;
	r.DPC_END_REG = &dpc_register.dpc_end;
	r.DPC_CURRENT_REG = &dpc_register.dpc_current;
	r.DPC_STATUS_REG = &dpc_register.dpc_status;
	r.DPC_CLOCK_REG = &dpc_register.dpc_clock;
	r.DPC_BUFBUSY_REG = &dpc_register.dpc_bufbusy;
	r.DPC_PIPEBUSY_REG = &dpc_register.dpc_pipebusy;
	r.DPC_TMEM_REG = &dpc_register.dpc_tmem;
	r.CheckInterrupts = check_interupt;
	r.ProcessDlistList = processDList;
	r.ProcessAlistList = processAList;
	r.ProcessRdpList = processRDPList;
	r.ShowCFB = showCFB;
	initiateRSP(r, (DWORD*)&cycles);
}

static u32 room(const u8 *file, u32 size)
{
	/* whole pieces: the rest of the last one is cleared when it comes later than the others */
	return size < CORE_N64_KEEP ? (size + 0xFFFF) & ~0xFFFF : CORE_N64_KEEP;
}

static bool load(u8 *file, u32 size, u32 all, const char *name)
{
#if defined(__powerpc__) && !defined(AFTERGLOW_PORTABLE)
	int i;
	(void)name;
	if (!ag_cart_init(file, size))
		return false;
	rom = file;
#else
	int i;
	const u32 first = *(u32*)file;
	(void)name;
	order = first == 0x80371240 ? STRAIGHT : first == 0x37804012 ? HALVES : WORDS;
	if (order == WORDS && first != 0x40123780)
		return false;
	if (size < 0x1000 || size > 0x4000000)
		return false;
	rom = file;
	rom_length = size;
	whole = size <= CORE_N64_PRELOAD;
	straighten(rom, whole ? size : CORE_N64_PRELOAD);
	if (!whole)
	{
		/* Only the initial read is resident. Fill the rest on demand before evicting. */
		for (i = 0; i < 0x4000000 / PIECE; i++)
			placeOf[i] = i < CORE_N64_PRELOAD / PIECE ? i : -1;
		for (i = 0; i < PIECES; i++)
		{
			holds[i] = placeOf[i];
			lastUse[i] = 0;
		}
		uses = 1;
	}
#endif
	memcpy(&ROM_HEADER, rom, sizeof(ROM_HEADER));
	ROM_SETTINGS.eeprom_16kb = bigChip();
	pal = strchr("DFIPSUXY", ROM_HEADER.Country_code) != NULL && ROM_HEADER.Country_code != 0;
	ram_size = wantsExpansion() ? 0x800000 : 0x400000;
	ram_mask = ram_size - 1;
	/* Translated code can reach 32 KB past either end, see genHostAccess() in MIPS-to-PPC.c. */
	rdram = Core_Near(ram_size + 0x10000);
	if (rdram == NULL)
		return false;
	rdram += 0x8000 / sizeof *rdram;
	/* all that is left is for recompiled code, but for a little that the recompiler needs around it */
	{
		void *const rest = Core_Near(0x180000);
		if (rest == NULL)
			return false;
		code_size = 0x980000;
		code_place = Core_Code(0x200000, &code_size);
		Core_Release(rest);
		if (code_place == NULL)
			return false;
	}
	GameSpecificHackSetup();
	renderCpuFramebuffer = 0;
	{
		/* these read the picture back: Mario Kart 64 shows it on a screen beside the track */
		static const u32 kart[] = { 0xC3B6DE9D, 0x2577C7D4, 0x6BFF4758, 0xC9C3A987, 0x3E5055B6 };
		for (i = 0; i < 5 && kart[i] != ROM_HEADER.CRC1; i++);
		enablegDPUpdateColorImage = i < 5;
	}
	format_mempacks();
	reset_flashram();
	init_flashram();
	init_eeprom();
	memset((void*)SRAM_LO, 0, SRAM_SIZE);
	init_vi_clock_refresh_rate();
	init_memory();
	connect();
	cpu_init();
	opened = false;
	return true;
}

static void leave(void)
{
	/* the memory goes back as a whole, and the next game gets all of this fresh from the card */
}

static void reset(void)
{
	init_memory();
	cpu_init();
	memset(rumbling, 0, sizeof(rumbling));
	gfx_changed();
}

static float rate(void)
{
	return pal ? 50.f : 59.94f;
}

static int soundRate(void)
{
	return rateNow;
}

static void frame(const CorePad pad[4], bool draw, CoreFrame *out)
{
	static int late = 0;	/* its next picture may only start a few turns later */
	late = !draw ? 4 : late > 0 ? late - 1 : 0;
	gfx_behind(late > 0);
	/* how the recompiled code and the drawing turn whole numbers into others */
	CAST_SetGQR2(GQR_TYPE_U8, 8);
	CAST_SetGQR3(GQR_TYPE_U16, 16);
	CAST_SetGQR4(GQR_TYPE_U8, 0);
	CAST_SetGQR5(GQR_TYPE_U16, 0);
	CAST_SetGQR6(GQR_TYPE_S8, 0);
	CAST_SetGQR7(GQR_TYPE_S16, 0);
	if (!opened)
		romOpen_gfx();	/* not in load(): only this thread may use the graphics chip */
	opened = true;
	setPads(pad);
	heardNow = 0;
	r4300.stop = 0;
	cpu_go();
	out->sound = heard[0];
	out->samples = heardNow;
	out->shake = (rumbling[0] != 0) | (rumbling[1] != 0) << 1 | (rumbling[2] != 0) << 2 | (rumbling[3] != 0) << 3;
}

/* ------------------------------------------------------------ what is kept
 * A game keeps its progress on one of three chips, and maybe on the pak in the controller. The file has a word for each
 * that was ever used, and then what is on them. */
#define KEPT_MAGIC	0x41474E36	/* AGN6 */
static const struct { bool *used; u8 *at; u32 size; } chip[] = {
	{ &eepromWritten, eeprom, 0x800 },
	{ &sramWritten, (u8*)SRAM_LO, SRAM_SIZE },
	{ &flashramWritten, (u8*)FLASHRAM_LO, FLASHRAM_SIZE },
	{ &mempakWritten, (u8*)MEMPACK_LO, MEMPACK_SIZE } };
#define CHIPS	4

static u32 battery(void *to, u32 room)
{
	u32 n = 8, used = 0;
	int i;
	for (i = 0; i < CHIPS; i++)
		if (*chip[i].used)
		{
			if (to != NULL && n + chip[i].size <= room)
				memcpy((u8*)to + n, chip[i].at, chip[i].size);
			n += chip[i].size;
			used |= 1 << i;
		}
	if (to != NULL && room >= 8)
	{
		((u32*)to)[0] = KEPT_MAGIC;
		((u32*)to)[1] = used;
	}
	return n;
}

static bool setBattery(const void *from, u32 size)
{
	const u8 *p = from;
	int i;
	if (size >= 8 && ((const u32*)from)[0] == KEPT_MAGIC)
	{
		const u32 used = ((const u32*)from)[1];
		p += 8;
		size -= 8;
		for (i = 0; i < CHIPS; i++)
			if (used & 1 << i)
			{
				if (size < chip[i].size)
					return false;
				memcpy(chip[i].at, p, chip[i].size);
				*chip[i].used = true;
				p += chip[i].size;
				size -= chip[i].size;
			}
		return true;
	}
	return false;
}

/* Wii64 and Not64 have a file for each chip. */
static bool setOld(const char *ending, const void *from, u32 size)
{
	static const char *const endings[CHIPS] = { "eep", "sra", "fla", "mpk" };
	int i;
	for (i = 0; i < CHIPS && strcmp(endings[i], ending) != 0; i++);
	if (i == CHIPS || (size != chip[i].size && !(i == 0 && size == 0x200)))
		return false;
	memcpy(chip[i].at, from, size);
	*chip[i].used = true;
	return true;
}

static void oldName(char *to, u32 room)
{
	static const char where[][2] = { "DG", "EU", "FF", "II", "JJ", "SS", "UA", "YA", "PE", "XE", " E", "!E", "8E", "pE" };
	const u8 c = ROM_HEADER.Country_code;
	const char *region = "Unk";
	char one[2] = { 0 }, name[24] = { 0 };
	int i;
	memcpy(name, ROM_HEADER.Name, 20);
	for (i = strlen(name); i > 0 && name[i - 1] == ' '; i--)
		name[i - 1] = 0;
	for (i = 0; name[i]; i++)
		if (strchr("\\/:*?\"<>|", name[i]) != NULL)
			name[i] = '_';
	if (c == 0)
		region = "Demo";
	else if (c == '7')
		region = "Beta";
	else if (c == 'A')
		region = "JU";
	else
		for (i = 0; i < (int)(sizeof(where) / 2); i++)
			if (c == (u8)where[i][0])
			{
				one[0] = where[i][1];
				region = one;
			}
	snprintf(to, room, "%s(%s)", name, region);
}

/* a state, packed: with it one takes about a MB and not four to eight */
#define STATE_VERSION	0x4E360001
static struct { z_stream z; bool saves, bad; } pack;

static void part(void *at, u32 size)
{
	if (pack.bad || size == 0)
		return;
	if (pack.saves)
	{
		pack.z.next_in = at;
		pack.z.avail_in = size;
		while (pack.z.avail_in > 0 && !pack.bad)
			pack.bad = deflate(&pack.z, Z_NO_FLUSH) != Z_OK || (pack.z.avail_out == 0 && pack.z.avail_in > 0);
	}
	else
	{
		pack.z.next_out = at;
		pack.z.avail_out = size;
		while (pack.z.avail_out > 0 && !pack.bad)
		{
			const int r = inflate(&pack.z, Z_NO_FLUSH);
			pack.bad = r != Z_OK && !(r == Z_STREAM_END && pack.z.avail_out == 0);
		}
	}
}

static void tlbPart(unsigned long **table)
{
	int i;
	for (i = 0; i < 1024; i++)
	{
		u32 there = table[i] != table_empty;
		if (there && pack.saves)
		{
			int j;
			for (j = 0; j < 1024 && table[i][j] == 0; j++);
			there = j < 1024;
		}
		part(&there, 4);
		if (there && !pack.bad)
			part(pack.saves ? table[i] : tlb_slot(table, i << 10), 4096);
	}
}

static void parts(void)
{
	static char events[1024];
	u32 n = pack.saves ? save_eventqueue_infos(events) : 0;
	int i;
	part(rdram, ram_size);
	if (!pack.saves)
		tables_clear();
	tlbPart(tlb_r);
	tlbPart(tlb_w);
	part(&rdram_register, sizeof(RDRAM_register));
	part(&MI_register, sizeof(mips_register));
	part(&pi_register, sizeof(PI_register));
	part(&sp_register, sizeof(SP_register));
	part(&rsp_register, sizeof(RSP_register));
	part(&si_register, sizeof(SI_register));
	part(&vi_register, sizeof(VI_register));
	part(&ri_register, sizeof(RI_register));
	part(&ai_register, sizeof(AI_register));
	part(&dpc_register, sizeof(DPC_register));
	part(&dps_register, sizeof(DPS_register));
	part(SP_DMEM, 0x1000);
	part(SP_IMEM, 0x1000);
	part(PIF_RAM, 0x40);
	part(&flashRAMInfo, sizeof(_FlashRAMInfo));
	part(&r4300, sizeof(r4300));
	part(&interrupt_unsafe_state, 4);
	part(&n, 4);
	if (n > sizeof(events))
		pack.bad = true;
	part(events, n);
	for (i = 0; i < CHIPS; i++)
	{
		u32 used = *chip[i].used;
		part(&used, 4);
		*chip[i].used = used;
		if (used)
			part(chip[i].at, chip[i].size);
	}
	if (!pack.saves && !pack.bad)
	{
		set_fpr_pointers(Status);
		load_eventqueue_infos(events);
	}
}

static u32 state(void *to, u32 room)
{
	u32 *const head = to;
	if (room < 0x10000)
		return 0;
	memset(&pack, 0, sizeof(pack));
	pack.saves = true;
	if (deflateInit(&pack.z, 1) != Z_OK)
		return 0;
	pack.z.next_out = (u8*)to + 16;
	pack.z.avail_out = room - 16;
	parts();
	if (!pack.bad)
		pack.bad = deflate(&pack.z, Z_FINISH) != Z_STREAM_END;
	deflateEnd(&pack.z);
	head[0] = STATE_VERSION;
	head[1] = ram_size;
	head[2] = ROM_HEADER.CRC1;
	head[3] = ROM_HEADER.CRC2;
	return pack.bad ? 0 : 16 + pack.z.total_out;
}

static bool setState(const void *from, u32 size)
{
	const u32 *const head = from;
	if (size < 32 || head[0] != STATE_VERSION || head[1] != ram_size || head[2] != ROM_HEADER.CRC1 || head[3] != ROM_HEADER.CRC2)
		return false;
	memset(&pack, 0, sizeof(pack));
	if (inflateInit(&pack.z) != Z_OK)
		return false;
	pack.z.next_in = (u8*)from + 16;
	pack.z.avail_in = size - 16;
	parts();
	inflateEnd(&pack.z);
	if (pack.bad)
		reset();	/* half of it is there: better from the start than a crash */
	cpu_restart();
	aiDacrateChanged(0);
	memset(rumbling, 0, sizeof(rumbling));
	gfx_changed();
	return !pack.bad;
}

static void window(int x, int y, int w, int h)
{
	gfx_set_window(x, y, w, h);
	if (opened)
		gfx_changed();
}

static const char *report(void)
{
	static char s[200];
	snprintf(s, sizeof(s), " pc %08lx last %08lx count %08lx stop %d out %u vi %lx %lx sp %lx", r4300.pc, r4300.last_pc, Count, r4300.stop,
		gfx_left_out, vi_register.vi_origin, vi_register.vi_status, sp_register.sp_status_reg);
	return s;
}

const Core core_n64 = { "n64", load, leave, reset, rate, soundRate, NULL, battery, setBattery, state, setState, room,
	FIXED_SIZE, frame, window, oldName, setOld, report };
