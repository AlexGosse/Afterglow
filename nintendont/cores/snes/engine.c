/* Afterglow's own SNES engine, see ag.h. engine.c is the whole of it; snes.c puts it behind core.h. */
#include "ag.h"
#include "sys.c"
#include "cpu.c"
#include "ppu.c"
#include "apu.c"
#include "chip.c"
#include "state.c"

/* A game from the Satellaview, which was a radio receiver under the console. It has a date where others have sizes. */
static bool fromRadio(const U8 *h)
{
	const U32 month = h[0x16] >> 4, map = h[0x18] & 0xEE;
	return h[0x1A] == 0x33 && map == 0x20 && (h[0x16] & 15) == 0 && month >= 1 && month <= 12 && (h[0x17] & 7) == 0;
}

static bool ag_load(U8 *rom, U32 size, U8 *sram, U32 sramRoom)
{
	static const struct { U32 at; int kind; } places[] = { { 0x7FC0, LOROM }, { 0xFFC0, HIROM }, { 0x40FFC0, EXHIROM } };
	int best = -1000, i, which = 0;
	const U8 *h;
	U32 type, region;
	if ((size & 0x7FFF) == 512)	/* from a copier */
	{
		rom += 512;
		size -= 512;
	}
	if (size < 0x8000 || size > 0x800000)
		return false;
	for (i = 0; i < 3; i++)
	{
		const int n = headerScore(rom, size, places[i].at, places[i].kind);
		if (n > best)
		{
			best = n;
			which = i;
		}
	}
	if (best < 0)
		return false;
	h = rom + places[which].at;
	if (fromRadio(h))
		return false;
	type = h[0x16];
	region = h[0x19];
	memset(&cart, 0, sizeof(cart));
	memset(&chip, 0, sizeof(chip));
	cart.rom = rom;
	cart.romSize = size;
	cart.sram = sram;
	cart.hi = places[which].kind != LOROM;
	cart.pal = (region >= 2 && region <= 12) || region == 17;
	cart.lines = cart.pal ? 312 : 262;
	if (type > 2)	/* something more than memory in the cartridge */
	{
		if (type >= 3 && type <= 5 && !((h[0x15] & 15) == 10) && chip_begin(h, places[which].kind))
			cart.chip = CHIP_DSP1;
		else
			return false;
	}
	if (h[0x18] > 0 && h[0x18] < 9 && type != 0 && type != 3)
		cart.sramSize = 1024u << h[0x18];
	if (cart.sramSize > sramRoom)
		cart.sramSize = sramRoom;
	cart.sramMask = cart.sramSize - 1;
	memset(sram, 0xFF, cart.sramSize);
	apuRate = (U32)((32040.0 * 32) / (cart.pal ? 21281370.0 : 21477272.7) * (1 << 20) + .5);
	memset(&S, 0, sizeof(S));
	memset(&C, 0, sizeof(C));
	C.rdSlow = mainRead;
	C.wrSlow = mainWrite;
	C.low = S.wram;
	C.lowSize = 0x2000;
	mapPages(places[which].kind);
	ppu_reset();
	sys_reset();
	apu_reset();
	chip_reset();
	cart.draw = true;
	return true;
}

static void ag_reset(void)
{
	S.frame = 1;		/* the memory stays */
	ppu_reset();
	sys_reset();
	apu_reset();
	chip_reset();
}

static void ag_frame(bool draw)
{
	cart.draw = draw;
	cart.frameDone = false;
	madeN = 0;
	while (!cart.frameDone)
	{
		cpu_go(&C);
		events();
	}
	apu_sync();
	dspSync(A.clock);
}
