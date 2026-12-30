/* Afterglow's own SNES engine behind core.h. The engine itself is engine.c and what it includes.
 * GPL v2 (the DSP-1's arithmetic is from ZSNES, which is GPL v2; the rest may be used under any later version too). */
#include "core.h"
#include "engine.c"

static U8 sram[0x20000];

static bool load(u8 *rom, u32 size, u32 room, const char *file)
{
	return ag_load(rom, size, sram, sizeof(sram));
}

static void close(void)
{
}

static float rate(void)
{
	return cart.pal ? 50.007f : 60.0988f;
}

static int soundRate(void)
{
	return 32040;
}

static void setPads(const u32 pad[4])
{
	if (pad[2] || pad[3])		/* only once a third controller is used: some games mind the adapter */
		cart.four = true;
#ifdef PPC_JOYPADS
	extern void ag_snes_pads(U32 *, const U32 *);
	_Static_assert(CORE_A == 1 && CORE_B == 2 && CORE_SELECT == 4 && CORE_START == 8 &&
		CORE_UP == 16 && CORE_DOWN == 32 && CORE_LEFT == 64 && CORE_RIGHT == 128 &&
		CORE_X == 256 && CORE_Y == 512 && CORE_L == 1024 && CORE_R == 2048, "SNES pad lookup order");
	ag_snes_pads(cart.pad, pad);
#else
	static const u16 is[][2] = { { CORE_B, 0x8000 }, { CORE_Y, 0x4000 }, { CORE_SELECT, 0x2000 }, { CORE_START, 0x1000 },
		{ CORE_UP, 0x800 }, { CORE_DOWN, 0x400 }, { CORE_LEFT, 0x200 }, { CORE_RIGHT, 0x100 },
		{ CORE_A, 0x80 }, { CORE_X, 0x40 }, { CORE_L, 0x20 }, { CORE_R, 0x10 } };
	int i, k;
	for (i = 0; i < 4; i++)
	{
		U32 b = 0;
		for (k = 0; k < (int)(sizeof(is) / sizeof(is[0])); k++)
			if (pad[i] & is[k][0])
				b |= is[k][1];
		/* a real controller can't do this, and it breaks some games */
		if ((b & 0x300) == 0x300) b &= ~0x300;
		if ((b & 0xC00) == 0xC00) b &= ~0xC00;
		cart.pad[i] = b << 16;
	}
#endif
}

static void frame(const u32 pad[4], bool draw, CoreFrame *out)
{
	int w = 0, h = 0;
	setPads(pad);
	ag_frame(draw);
	if (draw)
		ppu_finish(&w, &h);
	out->pixels = w > 0 ? V.out : NULL;
	out->five = true;
	out->pitch = OUT_W;
	out->width = w;
	out->height = h;
	{
		const int lines = h > 240 ? h / 2 : h;
		out->shape = lines > 0 ? 256.f * (8 / 7.f) / lines : 0;	/* a pixel is a little wide */
		out->tall = lines / 240.f;
	}
	out->sound = made[0];
	out->samples = madeN;
}

/* the same file as other SNES emulators have */
static u32 battery(void *to, u32 room)
{
	if (cart.sramSize == 0 || (to != NULL && cart.sramSize > room))
		return 0;
	if (to != NULL)
		memcpy(to, sram, cart.sramSize);
	return cart.sramSize;
}

static bool setBattery(const void *from, u32 size)
{
	const U8 *p = (const U8*)from;
	if (cart.sramSize == 0 || size == 0)
		return false;
	if (size == cart.sramSize + 512)	/* from a copier */
	{
		p += 512;
		size -= 512;
	}
	/* a shorter one is of another emulator, which left the empty end out */
	memcpy(sram, p, size < cart.sramSize ? size : cart.sramSize);
	ag_reset();
	return true;
}

static u32 state(void *to, u32 room)
{
	return ag_state((U8*)to, room);
}

static bool setState(const void *from, u32 size)
{
	return ag_setState((const U8*)from, size);
}

const Core core_snes = { "snes", load, close, ag_reset, rate, soundRate, frame, battery, setBattery, state, setState };
