/* The picture. One line at a time, four dots at a time: the colours of a tile's row are put together in two words of
 * four bytes, and the layers are painted over each other from the back to the front. */
typedef struct
{
	U16 vram[0x8000];
	U16 cgram[256];
	U8 oam[544];
	U8 reg[64];			/* as written */
	U16 hofs[4], vofs[4];
	U16 vaddr, vread, vstep;
	U8 scroll1, scroll2, m7prev, cgLow, cgSecond, cgAt;
	U16 oamAt, oamReload;		/* in bytes */
	U8 oamLow;
	I16 m7[4];
	U16 m7x, m7y, m7h, m7v;
	U16 fixed;			/* R at the bottom, as the console has it */
	U8 bus1, bus2, odd, over, interlace, overscan, mosaicFrom;
} Ppu;
static Ppu P;

#define PADX	16
typedef struct { U32 w[(PADX + 256 + 16) / 4]; } LineB;		/* one byte for each dot, with some room beside the picture */
#define AT(l)	((U8*)(l).w + PADX)

static struct
{
	U16 pal[256];			/* RGB555, R on top */
	U32 bits[256][2], flip[256][2];	/* a byte's bits, one in each byte */
#if defined(__powerpc__) && (defined(HW_RVL) || defined(GEKKO)) && BIG && !defined(AFTERGLOW_PORTABLE)
	U32 pairs[256];	/* four 2-bit pixels from a pair of plane nibbles */
#endif
	bool sprites, windows;		/* must be looked at again */
	U8 count[240], list[240][32], tooMany[240];
	LineB win[6];			/* FF: inside */
	bool winAny[6];
	/* the backgrounds of this line */
	struct { U32 c[2 * 34], m[2 * 34]; U8 prio[34]; int first; bool has[2]; } tile[4];
	LineB flatC[2][4], flatP[2][4];	/* [1]: the even half of a picture with 512 dots */
	U8 kind[4];			/* 0: nothing, 1: tile, 2: flat */
	LineB objC, objP;
	int objFrom, objTo;
	U8 objHas;
	LineB pix[2], lay;
	U16 *out;			/* 512 dots a row */
	int width, height;
	U8 wide[240];
	bool anyWide;
} V;
#define OUT_W	512
static U16 outRoom[OUT_W * 480] __attribute__((aligned(4)));

#if defined(__powerpc__) && (defined(HW_RVL) || defined(GEKKO)) && BIG && !defined(AFTERGLOW_PORTABLE)
#define SNES_COLOR_PPC 1
extern void ag_snes_tables(U32 (*)[2], U32 (*)[2], U16 *, const U16 *, U32 *);
extern void ag_snes_dual_window(U8 *, U32, U32, U32, U32, U32, U32);
typedef struct {
	U32 column, big, mapRow, screenBit, y, tileBase, paletteBase;
	const U16 *offsets;
	U32 line, verticalStride;
} BgLine;
extern U32 ag_snes_bg(const U16 *, const U32 (*)[2], const U32 (*)[2], U32 *, U32 *,
	U8 *, U32, const BgLine *);
_Static_assert(sizeof(BgLine) == 40, "SNES background assembly needs ten words");
extern void ag_snes_mode7(U8 *, const U8 *, I32, I32, I32, I32, U32);
extern void ag_snes_ext(const U8 *, U8 *, U8 *);
extern void ag_snes_wide(const U16 *, const U32 (*)[2], const U32 (*)[2], U8 *, U8 *,
	U32, const BgLine *);
extern void ag_snes_split(const U8 *, const U8 *, U8 *, U8 *, U8 *, U8 *);
extern void ag_snes_offsets(U16 *, const U16 *, U32, U32, U32, U32, U32);
extern void ag_snes_find(const U8 *, U8 *, U8 (*)[32], U8 *, const U8 *, const U8 *, U32, U32);
typedef struct {
	U32 line, shift, field, base, next;
	const U8 *width, *height;
	const U32 (*flip)[2];
} SpriteLine;
extern U32 ag_snes_sprites(const U8 *, const U8 *, const U8 *, const U16 *, const U32 (*)[2],
	U8 *, U8 *, const SpriteLine *);
_Static_assert(sizeof(SpriteLine) == 32, "SNES sprite line requires eight 32-bit words");
extern void ag_snes_flatten(U8 *, U8 *, const U32 *, const U8 *);
extern void ag_snes_mosaic(U8 *, U8 *, U32, U32 *, U32 *);
extern void ag_snes_tiles(U8 *, U8 *, const U32 *, const U32 *, const U8 *, const U8 *, U32, U32);
extern void ag_snes_flat(U32 *, U32 *, const U32 *, const U32 *, const U32 *, U32, U32, int);
extern void ag_snes_screen(const LineB *, const void *, const void *, const U8 *, U8 *, U8 *, const U8 *, U32);
#define SCREEN_OFFSET(field, origin) (__builtin_offsetof(__typeof__(V), field) - __builtin_offsetof(__typeof__(V), origin))
_Static_assert(SCREEN_OFFSET(pairs, bits) == 4096, "SNES plane pair lookup follows bits and flip");
_Static_assert(SCREEN_OFFSET(winAny, win) == 1728 && SCREEN_OFFSET(flatP, flatC) == 2304 &&
	sizeof(V.tile[0]) == 588 && SCREEN_OFFSET(tile[0].m, tile) == 272 &&
	SCREEN_OFFSET(tile[0].prio, tile) == 544 && SCREEN_OFFSET(tile[0].first, tile) == 580 &&
	SCREEN_OFFSET(tile[0].has, tile) == 584 && SCREEN_OFFSET(objC, kind) == 4 &&
	SCREEN_OFFSET(objP, kind) == 292 && SCREEN_OFFSET(objFrom, kind) == 580 &&
	SCREEN_OFFSET(objTo, kind) == 584 && SCREEN_OFFSET(objHas, kind) == 588,
	"SNES screen dispatch assumes padded layer and object buffers");
#undef SCREEN_OFFSET
_Static_assert(PADX == 16 && sizeof(LineB) == 288, "SNES mosaic assembly requires padded scanlines");
_Static_assert(sizeof(P.oam) == 544 && sizeof(V.count) == 240 && sizeof(V.tooMany) == 240 &&
	sizeof(V.list[0]) == 32, "SNES object search assumes 128 objects and 32 slots per line");
extern void ag_snes_math(U16 *, const U8 *, const U8 *, const U8 *, const U16 *, U32, U32, U32);
extern void ag_snes_slow(U16 *, const U8 *, const U8 *, const U8 *, const U16 *, U32, const U8 *, U32);
extern void ag_snes_dim(U16 *, U32, U32, U8 *, U32 *);
extern void ag_snes_finish(int *, int *, U16 *, const U8 *, U32, U32, U32, U32);
#else
#define SNES_COLOR_PPC 0
#endif

#define R(n)	P.reg[0x##n]
#define REP(b)	((b) * 0x01010101u)

INLINE U32 opaque7(U32 c)	/* FF for each byte that isn't 0; the bytes are below 80 */
{
	const U32 t = (c + 0x7F7F7F7F) & 0x80808080;
	return t | (t - (t >> 7));
}
INLINE U32 opaque8(U32 c)
{
	const U32 t = (((c & 0x7F7F7F7F) + 0x7F7F7F7F) | c) & 0x80808080;
	return t | (t - (t >> 7));
}

static U16 turn(U16 c)
{
#if SNES_COLOR_PPC
	U32 out;
	__asm__("rlwinm %0,%1,10,17,21\n\t"
	        "rlwimi %0,%1,0,22,26\n\t"
	        "rlwimi %0,%1,22,27,31"
	        : "=&r"(out) : "r"((U32)c));
	return out;
#else
	return (c & 31) << 10 | (c & 0x3E0) | (c >> 10 & 31);
#endif
}

static void ppu_tables(void)
{
#if SNES_COLOR_PPC
	ag_snes_tables(V.bits, V.flip, V.pal, P.cgram, V.pairs);
#else
	int i, k;
	for (i = 0; i < 256; i++)
		for (k = 0; k < 8; k++)
		{
			((U8*)V.bits[i])[k] = i >> (7 - k) & 1;
			((U8*)V.flip[i])[k] = i >> k & 1;
		}
	for (i = 0; i < 256; i++)
		V.pal[i] = turn(P.cgram[i]);
#endif
	V.sprites = V.windows = true;
	V.out = outRoom;
}

static void ppu_reset(void)
{
	memset(&P, 0, sizeof(P));
	P.reg[0] = 0x80;
	P.vstep = 1;
	ppu_tables();
}

static bool ppu_overscan(void) { return R(33) & 4; }
static bool ppu_interlace(void) { return P.interlace; }
static bool ppu_oddField(void) { return P.odd; }

static void ppu_frame(void)
{
	P.odd ^= 1;
	P.over = 0;
	P.mosaicFrom = 1;
	P.interlace = R(33) & 1;
	P.overscan = ppu_overscan();
	V.anyWide = false;
}

static void ppu_vblank(void)
{
	if (!(R(00) & 0x80))
	{
		P.oamAt = P.oamReload;
		if (R(03) & 0x80)
			V.sprites = true;
	}
}

/* ---------------------------------------------------------------- registers */
static bool vramFree(void) { return S.vblank || (R(00) & 0x80); }

INLINE U32 vramAt(void)
{
	const U32 a = P.vaddr;
	switch (R(15) >> 2 & 3)
	{
	case 1: return ((a & 0xFF00) | (a & 0x1F) << 3 | (a >> 5 & 7)) & 0x7FFF;
	case 2: return ((a & 0xFE00) | (a & 0x3F) << 3 | (a >> 6 & 7)) & 0x7FFF;
	case 3: return ((a & 0xFC00) | (a & 0x7F) << 3 | (a >> 7 & 7)) & 0x7FFF;
	}
	return a & 0x7FFF;
}

static void oamWrite(U32 v)
{
	const U32 at = P.oamAt;
	if (at >= 512)
	{
		if (P.oam[512 + (at & 31)] != v)
		{
			P.oam[512 + (at & 31)] = v;
			V.sprites = true;
		}
	}
	else if (at & 1)
	{
		if (P.oam[at - 1] != P.oamLow || P.oam[at] != v)
		{
			P.oam[at - 1] = P.oamLow;
			P.oam[at] = v;
			V.sprites = true;
		}
	}
	else
		P.oamLow = v;
	P.oamAt = (at + 1) & 1023;
}

static void ppu_write(U32 b, U32 v)
{
	switch (b)
	{
	case 0x00:
		if ((R(00) & 0x80) && !(v & 0x80) && 0)
			P.oamAt = P.oamReload;
		break;
	case 0x01: case 0x33:
		if (P.reg[b] != v)
			V.sprites = true;
		break;
	case 0x02: case 0x03:
		if (P.reg[b] != v)
			V.sprites = true;
		P.reg[b] = v;
		P.oamReload = (R(02) | (R(03) & 1) << 8) << 1;
		P.oamAt = P.oamReload;
		return;
	case 0x04: oamWrite(v); return;
	case 0x06:
		if (S.line < 240)
			P.mosaicFrom = S.vblank ? 1 : S.line;
		break;
	case 0x0D:
		P.m7h = v << 8 | P.m7prev;
		P.m7prev = v;	/* and then as the others */
		/* fall through */
	case 0x0F: case 0x11: case 0x13:
		P.hofs[(b - 0x0D) >> 1] = (v << 8 | (P.scroll1 & ~7) | (P.scroll2 & 7)) & 0x3FF;
		P.scroll1 = P.scroll2 = v;
		return;
	case 0x0E:
		P.m7v = v << 8 | P.m7prev;
		P.m7prev = v;
		/* fall through */
	case 0x10: case 0x12: case 0x14:
		P.vofs[(b - 0x0E) >> 1] = (v << 8 | P.scroll1) & 0x3FF;
		P.scroll1 = v;
		return;
	case 0x15:
		P.vstep = (v & 3) == 0 ? 1 : (v & 3) == 1 ? 32 : 128;
		break;
	case 0x16: case 0x17:
		P.vaddr = b & 1 ? (P.vaddr & 0xFF) | v << 8 : (P.vaddr & 0xFF00) | v;
		if (vramFree())
			P.vread = P.vram[vramAt()];
		return;
	case 0x18:
		if (vramFree())
		{
			U16 *const w = &P.vram[vramAt()];
			*w = (*w & 0xFF00) | v;
		}
		if (!(R(15) & 0x80))
			P.vaddr += P.vstep;
		return;
	case 0x19:
		if (vramFree())
		{
			U16 *const w = &P.vram[vramAt()];
			*w = (*w & 0xFF) | v << 8;
		}
		if (R(15) & 0x80)
			P.vaddr += P.vstep;
		return;
	case 0x1B: case 0x1C: case 0x1D: case 0x1E:
		P.m7[b - 0x1B] = v << 8 | P.m7prev;
		P.m7prev = v;
		return;
	case 0x1F: P.m7x = v << 8 | P.m7prev; P.m7prev = v; return;
	case 0x20: P.m7y = v << 8 | P.m7prev; P.m7prev = v; return;
	case 0x21: P.cgAt = v; P.cgSecond = 0; return;
	case 0x22:
		if (P.cgSecond)
		{
			P.cgram[P.cgAt] = (v & 0x7F) << 8 | P.cgLow;
			V.pal[P.cgAt] = turn(P.cgram[P.cgAt]);
			P.cgAt++;
		}
		else
			P.cgLow = v;
		P.cgSecond ^= 1;
		return;
	case 0x23: case 0x24: case 0x25: case 0x26: case 0x27: case 0x28: case 0x29: case 0x2A: case 0x2B:
		if (P.reg[b] != v)
			V.windows = true;
		break;
	case 0x32:
		if (v & 0x20) P.fixed = (P.fixed & ~0x001F) | (v & 31);
		if (v & 0x40) P.fixed = (P.fixed & ~0x03E0) | (v & 31) << 5;
		if (v & 0x80) P.fixed = (P.fixed & ~0x7C00) | (v & 31) << 10;
		return;
	}
	if (b < 0x34)
		P.reg[b] = v;
}

/* a piece of DMA at once, n a multiple of 4. False: byte by byte. */
#ifdef PPC_DMA
extern void ag_dma_vram(U16 *vram, const U8 *from, U32 n, U32 addr, U32 step);
extern void ag_dma_colors(U16 *cgram, U16 *pal, const U8 *from, U32 n, U32 addr);
extern U32 ag_dma_oam(U8 *to, const U8 *from, U32 n);
#endif
static bool ppu_block(U32 b, U32 mode, const U8 *from, U32 n)
{
	U32 i;
#ifdef PPC_DMA
	/* Even pairs leave the latch phase unchanged. An outstanding low
	 * byte must be consumed by the ordinary port path first. */
	if (b == 0x22 && !(mode & 5) && !P.cgSecond && !((uintptr_t)from & 1))
	{
		ag_dma_colors(P.cgram, V.pal, from, n, P.cgAt);
		P.cgAt += n >> 1;
		P.cgLow = from[n - 2];
		return true;
	}
#endif
	if (b == 0x18 && mode == 1 && (R(15) & 0x8C) == 0x80)
	{
		U32 a = P.vaddr;
		const U32 step = P.vstep;
#ifdef PPC_DMA
		if (!((uintptr_t)from & 1))
		{
			if (vramFree())
				ag_dma_vram(P.vram, from, n, a, step);
			P.vaddr = a + (n >> 1) * step;
			return true;
		}
#endif
		if (vramFree())
			for (i = 0; i < n; i += 2, a += step)
				P.vram[a & 0x7FFF] = LE16(from + i);
		else
			a += (n >> 1) * step;
		P.vaddr = a;
		return true;
	}
	if (b == 0x04 && (mode & 5) == 0)
	{
#ifdef PPC_DMA
		/* Low OAM commits pairs. Keep the mirrored high table and
		 * incomplete pairs on oamWrite, including any wrap to zero. */
		if (P.oamAt + n <= 512 && !(((uintptr_t)from | (uintptr_t)P.oam | P.oamAt) & 3))
		{
			if (ag_dma_oam(P.oam + P.oamAt, from, n))
				V.sprites = true;
			P.oamLow = from[n - 2];
			P.oamAt += n;
			return true;
		}
#endif
		for (i = 0; i < n; i++)
			oamWrite(from[i]);
		return true;
	}
	return false;
}

static U32 ppu_read(U32 b)
{
	U32 v;
	switch (b)
	{
	case 0x34: case 0x35: case 0x36:
		return P.bus1 = (U32)(P.m7[0] * (I8)(P.m7[1] >> 8)) >> (b - 0x34) * 8;
	case 0x37:
		if (S.wrio & 0x80)
		{
			S.hLatch = now() >> 2;
			S.vLatch = S.line;
			S.latched = 1;
		}
		return 0x21;
	case 0x38:
		v = P.oam[P.oamAt >= 512 ? 512 + (P.oamAt & 31) : P.oamAt];
		P.oamAt = (P.oamAt + 1) & 1023;
		return P.bus1 = v;
	case 0x39: case 0x3A:
		v = b & 1 ? P.vread & 0xFF : P.vread >> 8;
		if ((R(15) >> 7) == (b == 0x3A))
		{
			if (vramFree())
				P.vread = P.vram[vramAt()];
			P.vaddr += P.vstep;
		}
		return P.bus1 = v;
	case 0x3B:
		if (P.cgSecond)
			v = P.cgram[P.cgAt++] >> 8 | (P.bus2 & 0x80);
		else
			v = P.cgram[P.cgAt] & 0xFF;
		P.cgSecond ^= 1;
		return P.bus2 = v;
	case 0x3C:
		v = S.hSecond ? S.hLatch >> 8 | (P.bus2 & 0xFE) : S.hLatch & 0xFF;
		S.hSecond ^= 1;
		return P.bus2 = v;
	case 0x3D:
		v = S.vSecond ? S.vLatch >> 8 | (P.bus2 & 0xFE) : S.vLatch & 0xFF;
		S.vSecond ^= 1;
		return P.bus2 = v;
	case 0x3E:
		return P.bus1 = P.over | 1 | (P.bus1 & 0x10);
	case 0x3F:
		v = 3 | (cart.pal ? 0x10 : 0) | (P.bus2 & 0x20) | S.latched << 6 | P.odd << 7;
		S.hSecond = S.vSecond = 0;
		if (S.wrio & 0x80)
			S.latched = 0;
		return P.bus2 = v;
	case 0x04: case 0x05: case 0x06: case 0x08: case 0x09: case 0x0A: case 0x14: case 0x15: case 0x16: case 0x18: case 0x19: case 0x1A:
	case 0x24: case 0x25: case 0x26: case 0x28: case 0x29: case 0x2A:
		return P.bus1;
	}
	return 0x21;
}

/* ---------------------------------------------------------------- backgrounds */
/* one row of a tile: vram word address of its first plane */
INLINE void row(U32 at, int bpp, const U32 (*t)[2], U32 *l, U32 *r)
{
	const U16 *const v = P.vram;
	const U32 a = v[at & 0x7FFF];
	U32 x = t[a & 255][0] | t[a >> 8][0] << 1, y = t[a & 255][1] | t[a >> 8][1] << 1;
	if (bpp >= 4)
	{
		const U32 b = v[(at + 8) & 0x7FFF];
		x |= t[b & 255][0] << 2 | t[b >> 8][0] << 3;
		y |= t[b & 255][1] << 2 | t[b >> 8][1] << 3;
	}
	if (bpp == 8)
	{
		const U32 c = v[(at + 16) & 0x7FFF], d = v[(at + 24) & 0x7FFF];
		x |= t[c & 255][0] << 4 | t[c >> 8][0] << 5 | t[d & 255][0] << 6 | t[d >> 8][0] << 7;
		y |= t[c & 255][1] << 4 | t[c >> 8][1] << 5 | t[d & 255][1] << 6 | t[d >> 8][1] << 7;
	}
	*l = x;
	*r = y;
}

/* the entry of the map for this place; big: 16 dots wide or high */
INLINE U32 mapAt(int n, U32 x, U32 y, int bx, int by)
{
	const U32 sc = P.reg[7 + n];
	U32 at = (sc >> 2 << 10) + ((y >> by & 31) << 5);
	if ((sc & 2) && (y >> by & 32))
		at += sc & 1 ? 0x800 : 0x400;
	if ((sc & 1) && (x >> bx & 32))
		at += 0x400;
	return at + (x >> bx & 31);
}

/* a place in the layer: finds its tile's row */
INLINE U32 rowOf(int n, U32 e, U32 x, U32 y, int bpp, bool wide, bool high)
{
	const U32 base = (n & 1 ? P.reg[0x0B + (n >> 1)] >> 4 : P.reg[0x0B + (n >> 1)] & 15) << 12;
	U32 t = e & 0x3FF;
	if (wide && ((x >> 3 ^ e >> 14) & 1))
		t++;
	if (high && ((y >> 3 ^ e >> 15) & 1))
		t += 16;
	return base + (t & 0x3FF) * (bpp * 4) + (e & 0x8000 ? ~y & 7 : y & 7);
}

INLINE U32 palette(int n, U32 e, int bpp)
{
	const U32 p = e >> 10 & 7;
	if (bpp == 8)
		return 0;
	if (bpp == 4)
		return REP(p << 4);
	return REP(((R(05) & 7) == 0 ? n << 5 : 0) + (p << 2));
}

INLINE void bgTiles(int n, int bpp, U32 line, const U16 *offs)	/* offs: a scroll value for each column, in modes 2 and 4 */
{
	const bool big = R(05) >> (4 + n) & 1;
	const int sh = big ? 4 : 3;
	U32 x = P.hofs[n] & ~7, y = line + P.vofs[n], *c = V.tile[n].c, *m = V.tile[n].m;
	V.tile[n].first = -(P.hofs[n] & 7);
#if SNES_COLOR_PPC
	const U32 sc = P.reg[7 + n];
	const BgLine params = {
		x >> 3, big, mapAt(n, 0, offs ? 0 : y, sh, sh) * 2, (sc & 1) << 11, y,
		(P.reg[0x0B + (n >> 1)] >> ((n & 1) * 4) & 15) << 13,
		(R(05) & 7) == 0 ? n << 5 : 0, offs, line, sc & 2 ? 2048u << (sc & 1) : 0
	};
	const U32 has = ag_snes_bg(P.vram, V.bits, V.flip, c, m, V.tile[n].prio, bpp, &params);
	V.tile[n].has[0] = has & 1;
	V.tile[n].has[1] = has & 2;
#else
	U32 i, map = ~0u, e = 0;
	bool lo = false, hi = false;
	for (i = 0; i < 33; i++, x += 8, c += 2, m += 2)
	{
		U32 at, l, r, p, xx = x, yy = y;
		if (offs != NULL)
		{
			xx = offs[i * 2] == 0xFFFF ? x : offs[i * 2] + i * 8;
			yy = offs[i * 2 + 1] == 0xFFFF ? y : offs[i * 2 + 1] + line;
			map = ~0u;
		}
		at = mapAt(n, xx, yy, sh, sh);
		if (at != map)
		{
			map = at;
			e = P.vram[at & 0x7FFF];
		}
		row(rowOf(n, e, xx, yy, bpp, big, big), bpp, e & 0x4000 ? V.flip : V.bits, &l, &r);
		if ((l | r) == 0)
		{
			V.tile[n].prio[i] = 2;
			continue;
		}
		p = palette(n, e, bpp);
		m[0] = bpp == 8 ? opaque8(l) : opaque7(l);
		m[1] = bpp == 8 ? opaque8(r) : opaque7(r);
		c[0] = l | (p & m[0]);
		c[1] = r | (p & m[1]);
		if (e & 0x2000)
		{
			hi = true;
			V.tile[n].prio[i] = 1;
		}
		else
		{
			lo = true;
			V.tile[n].prio[i] = 0;
		}
	}
	V.tile[n].has[0] = lo;
	V.tile[n].has[1] = hi;
#endif
	V.kind[n] = 1;
}

NOINLINE void bg2(int n, U32 line) { bgTiles(n, 2, line, NULL); }
NOINLINE void bg4(int n, U32 line) { bgTiles(n, 4, line, NULL); }
NOINLINE void bg8(int n, U32 line) { bgTiles(n, 8, line, NULL); }

INLINE void prepareOffsets(U16 *o, int n)
{
#if SNES_COLOR_PPC
	ag_snes_offsets(o, P.vram, n, R(05), R(09), P.hofs[2], P.vofs[2]);
#else
	const U32 bit = 0x2000 << n;
	const int sh = R(05) & 0x40 ? 4 : 3;
	const bool four = (R(05) & 7) == 4;
	U32 i;
	o[0] = o[1] = 0xFFFF;
	for (i = 1; i < 33; i++)
	{
		const U32 x = (i - 1) * 8 + (P.hofs[2] & ~7), h = P.vram[mapAt(2, x, P.vofs[2], sh, sh) & 0x7FFF];
		U32 hh = h, vv;
		if (four)
		{
			vv = h & 0x8000 ? h : 0;
			hh = h & 0x8000 ? 0 : h;
		}
		else
			vv = P.vram[mapAt(2, x, P.vofs[2] + 8, sh, sh) & 0x7FFF];
		o[i * 2] = hh & bit ? hh & 0x3F8 : 0xFFFF;
		o[i * 2 + 1] = vv & bit ? vv & 0x3FF : 0xFFFF;
	}
#endif
}

static U16 offsets[4][68];
NOINLINE void bgOffsets(int n, U32 line, int bpp)	/* modes 2 and 4: the third layer moves each column of the others */
{
	U16 *const o = offsets[n];
	prepareOffsets(o, n);
	if (bpp == 2)
		bgTiles(n, 2, line, o);
	else if (bpp == 4)
		bgTiles(n, 4, line, o);
	else
		bgTiles(n, 8, line, o);
}

/* from tiles to one byte for each dot, for what has to be moved around first */
static void flatten(int n)
{
	U8 *c = AT(V.flatC[0][n]) + V.tile[n].first, *p = AT(V.flatP[0][n]) + V.tile[n].first;
#if SNES_COLOR_PPC
	ag_snes_flatten(c, p, V.tile[n].c, V.tile[n].prio);
#else
	int i;
	for (i = 0; i < 33; i++, c += 8, p += 8)
	{
		const U32 q = REP(V.tile[n].prio[i]);
		if (V.tile[n].prio[i] == 2)
			memset(c, 0, 8);
		else
			memcpy(c, &V.tile[n].c[i * 2], 8);
		memcpy(p, &q, 4);
		memcpy(p + 4, &q, 4);
	}
#endif
	V.kind[n] = 2;
}

/* modes 5 and 6: the picture has 512 dots, the main screen has every other one of them */
static void bgWide(int n, U32 line, int bpp, bool offs)
{
	static U8 c[2][16 + 528] __attribute__((aligned(4))), q[2][16 + 528] __attribute__((aligned(4)));
	const bool high = R(05) >> (4 + n) & 1;
	U32 y = line;
	const U32 fine = P.hofs[n] & 7;
	if (P.interlace)
		y = line * 2 + (P.odd ? 1 : 0);
#if SNES_COLOR_PPC
	const U32 sc = P.reg[7 + n];
	/* Mode 6 uses BG3's 8-dot offset map and BG1 enable bit. Each
	 * pair describes both 8-dot halves of one wide map entry. */
	if (offs)
		ag_snes_offsets(offsets[n], P.vram, 0, 2, R(09), P.hofs[2], P.vofs[2]);
	const BgLine params = {
		P.hofs[n] >> 3, high, (sc >> 2) << 11, (sc & 1) << 11, y + P.vofs[n],
		(P.reg[0x0B + (n >> 1)] >> ((n & 1) * 4) & 15) << 13,
		0, offs ? offsets[n] : NULL, y, sc & 2 ? 2048u << (sc & 1) : 0
	};
	ag_snes_wide(P.vram, V.bits, V.flip, c[0], q[0], bpp, &params);
#else
	const int by = high ? 4 : 3;
	U32 i;
	for (i = 0; i < 66; i++)	/* half a tile of the map each: 8 of the 512 */
	{
		U32 xx = (P.hofs[n] & ~7) * 2 + i * 8, yy = y + P.vofs[n], e, l, r;
		if (offs && i >= 2)
		{
			const U32 x = (i / 2 - 1) * 8 + (P.hofs[2] & ~7);
			const U32 h = P.vram[mapAt(2, x, P.vofs[2], 3, 3) & 0x7FFF], v = P.vram[mapAt(2, x, P.vofs[2] + 8, 3, 3) & 0x7FFF];
			if (h & 0x2000)
				xx = (h & 0x3F8) * 2 + i * 8;
			if (v & 0x2000)
				yy = y + (v & 0x3FF);
		}
		e = P.vram[mapAt(n, xx, yy, 4, by) & 0x7FFF];
		if (bpp == 4)
			row(rowOf(n, e, xx, yy, 4, true, high), 4, e & 0x4000 ? V.flip : V.bits, &l, &r);
		else
			row(rowOf(n, e, xx, yy, 2, true, high), 2, e & 0x4000 ? V.flip : V.bits, &l, &r);
		l |= palette(n, e, bpp) & opaque7(l);
		r |= palette(n, e, bpp) & opaque7(r);
		memcpy(c[0] + i * 8, &l, 4);
		memcpy(c[0] + i * 8 + 4, &r, 4);
		memset(q[0] + i * 8, e >> 13 & 1, 8);
	}
#endif
	{
		U8 *const m = AT(V.flatC[0][n]), *const mp = AT(V.flatP[0][n]), *const s = AT(V.flatC[1][n]), *const sp = AT(V.flatP[1][n]);
		const U8 *const from = c[0] + fine * 2, *const fp = q[0] + fine * 2;
#if SNES_COLOR_PPC
		ag_snes_split(from, fp, m, mp, s, sp);
#else
		for (i = 0; i < 256; i++)
		{
			s[i] = from[i * 2];
			sp[i] = fp[i * 2];
			m[i] = from[i * 2 + 1];
			mp[i] = fp[i * 2 + 1];
		}
#endif
	}
	V.kind[n] = 3;
}

static void mosaic(int n, U32 size)
{
	if (V.kind[n] == 1)
		flatten(n);
#if SNES_COLOR_PPC
	const int half = V.kind[n] == 3;
	ag_snes_mosaic(AT(V.flatC[half][n]), AT(V.flatP[half][n]), size,
		half ? V.flatC[0][n].w : NULL, half ? V.flatP[0][n].w : NULL);
#else
	int h;
	U32 i;
	for (h = 0; h < (V.kind[n] == 3 ? 2 : 1); h++)
	{
		U8 *const c = AT(V.flatC[h][n]), *const p = AT(V.flatP[h][n]);
		for (i = 0; i < 256; i++)
		{
			const U32 f = i % size;
			if (f)
			{
				c[i] = c[i - 1];
				p[i] = p[i - 1];
			}
		}
	}
	if (V.kind[n] == 3)	/* both halves show the same */
	{
		V.flatC[0][n] = V.flatC[1][n];
		V.flatP[0][n] = V.flatP[1][n];
	}
#endif
}

NOINLINE void bgMode7(U32 line)
{
	const U32 sel = R(1A);
	const I32 a = P.m7[0], b = P.m7[1], c = P.m7[2], d = P.m7[3];
	const I32 cx = (I32)(P.m7x << 19) >> 19, cy = (I32)(P.m7y << 19) >> 19;
	I32 h = ((I32)(P.m7h << 19) >> 19) - cx, v = ((I32)(P.m7v << 19) >> 19) - cy;
	const I32 y = sel & 2 ? 255 - (I32)line : (I32)line;
	const U8 *const vram = (const U8*)P.vram;
	U8 *const to = AT(V.flatC[0][0]);
	I32 x0, y0, dx = a, dy = c;
#if !SNES_COLOR_PPC
	int i;
#endif
	h = h & 0x2000 ? h | ~1023 : h & 1023;
	v = v & 0x2000 ? v | ~1023 : v & 1023;
	x0 = ((a * h) & ~63) + ((b * v) & ~63) + ((b * y) & ~63) + (cx << 8);
	y0 = ((c * h) & ~63) + ((d * v) & ~63) + ((d * y) & ~63) + (cy << 8);
	if (sel & 1)
	{
		x0 += a * 255;
		y0 += c * 255;
		dx = -dx;
		dy = -dy;
	}
#if SNES_COLOR_PPC
	ag_snes_mode7(to, vram, x0, y0, dx, dy, sel);
#else
	if (!(sel & 0x80))
		for (i = 0; i < 256; i++, x0 += dx, y0 += dy)
		{
			const U32 t = vram[((y0 >> 11 & 127) * 128 + (x0 >> 11 & 127)) * 2 + BIG];
			to[i] = vram[(t * 64 + (y0 >> 8 & 7) * 8 + (x0 >> 8 & 7)) * 2 + !BIG];
		}
	else
		for (i = 0; i < 256; i++, x0 += dx, y0 += dy)
		{
			const bool out = ((x0 | y0) & ~0x3FFFF) != 0;
			const U32 t = out ? 0 : vram[((y0 >> 11 & 127) * 128 + (x0 >> 11 & 127)) * 2 + BIG];
			to[i] = out && !(sel & 0x40) ? 0 : vram[(t * 64 + (y0 >> 8 & 7) * 8 + (x0 >> 8 & 7)) * 2 + !BIG];
		}
#endif
	memset(V.flatP[0][0].w, 0, sizeof(LineB));
	V.kind[0] = 2;
	if (R(33) & 0x40)
	{
		U8 *const e = AT(V.flatC[0][1]), *const p = AT(V.flatP[0][1]);
#if SNES_COLOR_PPC
		ag_snes_ext(to, e, p);
#else
		for (i = 0; i < 256; i++)
		{
			e[i] = to[i] & 0x7F;
			p[i] = to[i] >> 7;
		}
#endif
		V.kind[1] = 2;
	}
}

/* ---------------------------------------------------------------- sprites */
static const U8 objW[8][2] = { {8,16}, {8,32}, {8,64}, {16,32}, {16,64}, {32,64}, {16,32}, {16,32} };
static const U8 objH[8][2] = { {8,16}, {8,32}, {8,64}, {16,32}, {16,64}, {32,64}, {32,64}, {32,32} };

INLINE I32 objX(int i)
{
	const U32 x = P.oam[i * 4] | (P.oam[512 + (i >> 2)] >> (i & 3) * 2 & 1) << 8;
	return x >= 256 ? (I32)x - 512 : (I32)x;
}
INLINE int objLarge(int i) { return P.oam[512 + (i >> 2)] >> ((i & 3) * 2 + 1) & 1; }

NOINLINE void findSprites(void)	/* which ones each line has; only after something changed */
{
	const int size = R(01) >> 5, first = R(03) & 0x80 ? P.oamReload >> 2 & 127 : 0;
#if SNES_COLOR_PPC
	ag_snes_find(P.oam, V.count, V.list, V.tooMany, objW[size], objH[size], first, !!(R(33) & 2));
#else
	int k;
	memset(V.count, 0, sizeof(V.count));
	memset(V.tooMany, 0, sizeof(V.tooMany));
	for (k = 0; k < 128; k++)
	{
		const int i = (first + k) & 127, large = objLarge(i);
		const I32 x = objX(i), y = P.oam[i * 4 + 1];
		int h = objH[size][large], l;
		if (x <= -objW[size][large] && x != -256)
			continue;
		if (R(33) & 2)
			h >>= 1;
		if (y >= 240 && y + h <= 256)
			continue;
		for (l = 0; l < h; l++)
		{
			const int at = (y + l) & 255;
			if (at >= 240)
				continue;
			if (V.count[at] < 32)
				V.list[at][V.count[at]++] = i;
			else
				V.tooMany[at] = 1;
		}
	}
#endif
	V.sprites = false;
}

NOINLINE void sprites(U32 l)	/* l counts from 0 */
{
	const int size = R(01) >> 5;
	const U32 base = (R(01) & 7) << 13, next = ((R(01) >> 3 & 3) + 1) << 12;
	int n;
	if (V.sprites)
		findSprites();
	V.objHas = 0;
	V.objFrom = 256;
	V.objTo = 0;
	n = V.count[l];
	if (V.tooMany[l])
		P.over |= 0x40;
	if (n == 0)
		return;
	memset(V.objC.w, 0, sizeof(LineB));
	memset(V.objP.w, 0x40, sizeof(LineB));
#if SNES_COLOR_PPC
	const SpriteLine line = { l, !!(R(33) & 2), !!((R(33) & 2) && P.odd), base, next,
		objW[size], objH[size], V.flip };
	const U32 info = ag_snes_sprites(P.oam, V.list[l], V.list[l] + n, P.vram, V.bits,
		AT(V.objC), AT(V.objP), &line);
	V.objHas = info & 15;
	P.over |= info & 0x80;
	V.objFrom = (info >> 8) & 511;
	V.objTo = info >> 17;
#else
	int tiles = 0;
	while (n-- > 0)
	{
		const int i = V.list[l][n], large = objLarge(i), w = objW[size][large], h = objH[size][large];
		const U8 *const o = &P.oam[i * 4];
		const U32 at = o[3], prio = REP(at >> 4 & 3), pal = REP(0x80 | (at >> 1 & 7) << 4);
		const I32 x = objX(i);
		const U32 (*const t)[2] = at & 0x40 ? V.flip : V.bits;
		U32 y = (l - o[1]) & 255;
		int col;
		if (R(33) & 2)
			y = y * 2 + (P.odd ? 1 : 0);
		if (at & 0x80)
			y = w == h ? (U32)h - 1 - y : y < (U32)w ? (U32)w - 1 - y : (U32)w + (w - 1) - (y - w);
		for (col = 0; col < w; col += 8)
		{
			const I32 to = x + col;
			U32 tile, a, b, ma, mb;
			U32u *c, *p;
			if (to <= -8 || to >= 256)
				continue;
			if (++tiles > 34)
			{
				P.over |= 0x80;
				break;
			}
			tile = (((o[2] & 0xF0) + (y >> 3 << 4)) & 0xF0) | ((o[2] + ((at & 0x40 ? w - 1 - col : col) >> 3)) & 15);
			row(base + (at & 1 ? next : 0) + tile * 16 + (y & 7), 4, t, &a, &b);
			if ((a | b) == 0)
				continue;
			c = (U32u*)(AT(V.objC) + to);
			p = (U32u*)(AT(V.objP) + to);
			ma = opaque7(a);
			mb = opaque7(b);
			c[0] = (c[0] & ~ma) | a | (pal & ma);
			c[1] = (c[1] & ~mb) | b | (pal & mb);
			p[0] = (p[0] & ~ma) | (prio & ma);
			p[1] = (p[1] & ~mb) | (prio & mb);
			V.objHas |= 1 << (at >> 4 & 3);
			if (to < V.objFrom) V.objFrom = to;
			if (to + 8 > V.objTo) V.objTo = to + 8;
		}
		if (tiles > 34)
			break;
	}
	if (V.objFrom < 0) V.objFrom = 0;
	if (V.objTo > 256) V.objTo = 256;
	V.objFrom &= ~3;
#endif
}

/* ---------------------------------------------------------------- windows */
NOINLINE void makeWindows(void)
{
	const int l1 = R(26), r1 = R(27), l2 = R(28), r2 = R(29);
	int i;
	V.windows = false;
	for (i = 0; i < 6; i++)
	{
		const U32 sel = P.reg[0x23 + (i >> 1)] >> (i & 1 ? 4 : 0) & 15;
		const U32 logic = i < 4 ? R(2A) >> i * 2 & 3 : R(2B) >> (i - 4) * 2 & 3;
		U8 *const w = AT(V.win[i]);
		V.winAny[i] = (sel & 10) != 0;
		if (!(sel & 10))
			continue;
#if SNES_COLOR_PPC
		if ((sel & 10) == 10)
		{
			ag_snes_dual_window(w, sel, logic, l1, r1, l2, r2);
			continue;
		}
#else
		LineB two;
#endif
		if (sel & 2)
		{
			memset(w, sel & 1 ? 0xFF : 0, 256);
			if (l1 <= r1)
				memset(w + l1, sel & 1 ? 0 : 0xFF, r1 - l1 + 1);
		}
		if (sel & 8)
		{
#if SNES_COLOR_PPC
			U8 *const o = w;
#else
			U8 *const o = sel & 2 ? AT(two) : w;
#endif
			memset(o, sel & 4 ? 0xFF : 0, 256);
			if (l2 <= r2)
				memset(o + l2, sel & 4 ? 0 : 0xFF, r2 - l2 + 1);
#if !SNES_COLOR_PPC
			if (sel & 2)
			{
				U32 *const a = (U32*)w, *const b = (U32*)o;
				for (int x = 0; x < 64; x++)
					a[x] = logic == 0 ? a[x] | b[x] : logic == 1 ? a[x] & b[x] : logic == 2 ? a[x] ^ b[x] : ~(a[x] ^ b[x]);
			}
#endif
		}
	}
}

/* ---------------------------------------------------------------- putting it together */
static const U32 *hide;		/* the window that hides the layer being painted, or NULL */
static bool withLay;		/* which layer each dot is from is needed later */

#if !SNES_COLOR_PPC
INLINE void put(U32u *c, U32u *q, U32 v, U32 m, U32 lay, bool two)
{
	if (m == 0xFFFFFFFF)
	{
		*c = v;
		if (two)
			*q = lay;
	}
	else if (m != 0)
	{
		*c = (*c & ~m) | (v & m);
		if (two)
			*q = (*q & ~m) | (lay & m);
	}
}
#endif

INLINE void tilesPaint(int n, U32 prio, int s, bool two, bool win)
{
	U8 *const pix = AT(V.pix[s]) + V.tile[n].first, *const lay = AT(V.lay) + V.tile[n].first;
	const U8 *const h = win ? (const U8*)hide + V.tile[n].first : NULL;
	const U32 id = REP(1u << n), *c = V.tile[n].c, *m = V.tile[n].m;
#if SNES_COLOR_PPC
	ag_snes_tiles(pix, two ? lay : NULL, c, m, V.tile[n].prio, h, id, prio);
#else
	U32 i;
	for (i = 0; i < 33; i++, c += 2, m += 2)
		if (V.tile[n].prio[i] == prio)
		{
			U32 a = m[0], b = m[1];
			if (win)
			{
				a &= ~*(const U32u*)(h + i * 8);
				b &= ~*(const U32u*)(h + i * 8 + 4);
			}
			put((U32u*)(pix + i * 8), (U32u*)(lay + i * 8), c[0], a, id, two);
			put((U32u*)(pix + i * 8 + 4), (U32u*)(lay + i * 8 + 4), c[1], b, id, two);
		}
#endif
}
NOINLINE void tiles00(int n, U32 prio, int s) { tilesPaint(n, prio, s, false, false); }
NOINLINE void tiles10(int n, U32 prio, int s) { tilesPaint(n, prio, s, true, false); }
NOINLINE void tiles01(int n, U32 prio, int s) { tilesPaint(n, prio, s, false, true); }
NOINLINE void tiles11(int n, U32 prio, int s) { tilesPaint(n, prio, s, true, true); }

INLINE void flatPaint(const LineB *cc, const LineB *pp, U32 prio, int s, int from, int to, U32 id, bool two, bool win)
{
	const U32 *const c = (const U32*)(const U8*)((const U8*)cc->w + PADX), *const p = (const U32*)((const U8*)pp->w + PADX);
	U32 *const pix = (U32*)AT(V.pix[s]), *const lay = (U32*)AT(V.lay);
	const U32 q = REP(prio);
#if SNES_COLOR_PPC
	const int begin = from >> 2, end = (to + 3) >> 2;
	ag_snes_flat(pix + begin, two ? lay + begin : NULL, c + begin, p + begin,
		win ? hide + begin : NULL, id, q, end - begin);
#else
	int i;
	for (i = from >> 2; i < (to + 3) >> 2; i++)
	{
		const U32 v = c[i];
		U32 m;
		if (v == 0)
			continue;
		m = opaque8(v) & ~opaque7(p[i] ^ q);
		if (win)
			m &= ~hide[i];
		put((U32u*)&pix[i], (U32u*)&lay[i], v, m, id ? id : v >> 2 & 0x10101010, two);
	}
#endif
}

#if !SNES_COLOR_PPC
static void bg(int n, U32 prio, int s)
{
	const U32 on = P.reg[0x2C + s], mask = P.reg[0x2E + s];
	if (!(on >> n & 1) || V.kind[n] == 0)
		return;
	hide = (mask >> n & 1) && V.winAny[n] ? (const U32*)AT(V.win[n]) : NULL;
	if (V.kind[n] == 1)
	{
		if (!V.tile[n].has[prio])
			return;
		if (hide != NULL)
			(withLay && s == 0 ? tiles11 : tiles01)(n, prio, s);
		else
			(withLay && s == 0 ? tiles10 : tiles00)(n, prio, s);
	}
	else
	{
		const int half = V.kind[n] == 3 && s == 1;
		if (hide != NULL)
			flatPaint(&V.flatC[half][n], &V.flatP[half][n], prio, s, 0, 256, REP(1u << n), s == 0, true);
		else
			flatPaint(&V.flatC[half][n], &V.flatP[half][n], prio, s, 0, 256, REP(1u << n), s == 0, false);
	}
}

static void obj(U32 prio, int s)
{
	if (!(V.objHas >> prio & 1) || !(P.reg[0x2C + s] & 0x10))
		return;
	hide = (P.reg[0x2E + s] & 0x10) && V.winAny[4] ? (const U32*)AT(V.win[4]) : NULL;
	if (hide != NULL)
		flatPaint(&V.objC, &V.objP, prio, s, V.objFrom, V.objTo, 0, s == 0, true);
	else
		flatPaint(&V.objC, &V.objP, prio, s, V.objFrom, V.objTo, 0, s == 0, false);
}

#endif

static void screen(int s)
{
#if SNES_COLOR_PPC
	/* Layer number in bits 0..2 (4 = OBJ), priority above it. */
#define BG(n, p) ((n) + (p) * 8)
#define OBJ(p) BG(4, p)
	static const U8 order[][13] = {
		{BG(3,0),BG(2,0),OBJ(0),BG(3,1),BG(2,1),OBJ(1),BG(1,0),BG(0,0),OBJ(2),BG(1,1),BG(0,1),OBJ(3),255},
		{BG(2,0),OBJ(0),BG(2,1),OBJ(1),BG(1,0),BG(0,0),OBJ(2),BG(1,1),BG(0,1),OBJ(3),255},
		{BG(2,0),OBJ(0),OBJ(1),BG(1,0),BG(0,0),OBJ(2),BG(1,1),BG(0,1),OBJ(3),BG(2,1),255},
		{BG(1,0),OBJ(0),BG(0,0),OBJ(1),BG(1,1),OBJ(2),BG(0,1),OBJ(3),255},
		{OBJ(0),BG(0,0),OBJ(1),OBJ(2),BG(0,1),OBJ(3),255},
		{OBJ(0),BG(0,0),OBJ(1),OBJ(2),OBJ(3),255},
		{BG(1,0),OBJ(0),BG(0,0),OBJ(1),BG(1,1),OBJ(2),OBJ(3),255}
	};
#undef OBJ
#undef BG
	const U32 mode = R(05) & 7;
	const U32 index = mode == 0 ? 0 : mode == 1 ? 1 + !!(R(05) & 8) :
		mode == 7 ? 5 + !!(R(33) & 0x40) : mode == 6 ? 4 : 3;
	ag_snes_screen(V.win, V.tile, V.flatC, V.kind, AT(V.pix[s]), s ? NULL : AT(V.lay),
		order[index], P.reg[0x2C + s] | P.reg[0x2E + s] << 8 | withLay << 16);
#else
	memset(V.pix[s].w, 0, sizeof(LineB));
	if (s == 0)
		memset(V.lay.w, 0x20, sizeof(LineB));
	switch (R(05) & 7)
	{
	case 0:
		bg(3, 0, s); bg(2, 0, s); obj(0, s); bg(3, 1, s); bg(2, 1, s); obj(1, s);
		bg(1, 0, s); bg(0, 0, s); obj(2, s); bg(1, 1, s); bg(0, 1, s); obj(3, s);
		break;
	case 1:
		bg(2, 0, s); obj(0, s);
		if (!(R(05) & 8)) bg(2, 1, s);
		obj(1, s); bg(1, 0, s); bg(0, 0, s); obj(2, s); bg(1, 1, s); bg(0, 1, s); obj(3, s);
		if (R(05) & 8) bg(2, 1, s);
		break;
	case 6:
		obj(0, s); bg(0, 0, s); obj(1, s); obj(2, s); bg(0, 1, s); obj(3, s);
		break;
	case 7:
		if (R(33) & 0x40) bg(1, 0, s);
		obj(0, s); bg(0, 0, s); obj(1, s);
		if (R(33) & 0x40) bg(1, 1, s);
		obj(2, s); obj(3, s);
		break;
	default:
		bg(1, 0, s); obj(0, s); bg(0, 0, s); obj(1, s); bg(1, 1, s); obj(2, s); bg(0, 1, s); obj(3, s);
	}
#endif
}

#if !SNES_COLOR_PPC
INLINE U32 blend(U32 x, U32 y, bool minus, bool half)
{
	if (!minus)
	{
		if (half)
			return (x & y) + (((x ^ y) & 0x7BDE) >> 1);
		else
		{
			const U32 sum = x + y, carry = (sum - ((x ^ y) & 0x0421)) & 0x8420;
			return (sum - carry) | (carry - (carry >> 5));
		}
	}
	else
	{
		const U32 diff = x - y + 0x8420, borrow = (diff - ((x ^ y) & 0x8420)) & 0x8420, r = (diff - borrow) & (borrow - (borrow >> 5));
		return half ? (r & 0x7BDE) >> 1 : r;
	}
}

static U16 direct(U32 c) { return turn((c << 7 & 0x6000) | (c << 4 & 0x380) | (c << 2 & 0x1C)); }

#endif

/* Convert one 256-dot scanline. AT(V.pix[0]) is word aligned, the palette
 * and destination are halfword aligned. Other colour modes stay separate. */
INLINE void paletteLine(U16 *to, const U8 *a, const U16 *pal)
{
#if defined(__powerpc__) && (defined(HW_RVL) || defined(GEKKO)) && BIG && !defined(AFTERGLOW_PORTABLE)
	/* One big-endian word holds four indices. Each rotate selects a byte
	 * and doubles it for lhzx, giving byte offsets 0..510. Window masks
	 * often leave whole spans at index zero. Confirm every word before
	 * filling from the live backdrop colour, including palette changes. */
	U32 v, p0, p1, p2, p3;
	__asm__ volatile (
		"mtctr %[groups]\n\t"
		"1:\n\t"
		"lwz %[v],0(%[src])\n\t"
		"cmpwi %[v],0\n\t"
		"bne 2f\n\t"
		"lwz %[p0],4(%[src])\n\t"
		"lwz %[p1],8(%[src])\n\t"
		"lwz %[p2],12(%[src])\n\t"
		"lwz %[p3],16(%[src])\n\t"
		"or %[p0],%[p0],%[p1]\n\t"
		"or %[p2],%[p2],%[p3]\n\t"
		"lwz %[p1],20(%[src])\n\t"
		"lwz %[p3],24(%[src])\n\t"
		"or %[p0],%[p0],%[p2]\n\t"
		"lwz %[p2],28(%[src])\n\t"
		"or %[p1],%[p1],%[p3]\n\t"
		"or %[p0],%[p0],%[p2]\n\t"
		"or. %[p0],%[p0],%[p1]\n\t"
		"bne 2f\n\t"
		"andi. %[p0],%[dst],3\n\t"
		"bne 2f\n\t"
		"lhz %[p0],0(%[table])\n\t"
		"rlwimi %[p0],%[p0],16,0,15\n\t"
		".irp off,0,4,8,12,16,20,24,28,32,36,40,44,48,52,56,60\n\t"
		"stw %[p0],\\off(%[dst])\n\t"
		".endr\n\t"
		"b 3f\n\t"
		"2:\n\t"
		".irp off,0,4,8,12,16,20,24,28\n\t"
		".if \\off\n\t"
		"lwz %[v],\\off(%[src])\n\t"
		".endif\n\t"
		"rlwinm %[p0],%[v],9,23,30\n\t"
		"rlwinm %[p1],%[v],17,23,30\n\t"
		"rlwinm %[p2],%[v],25,23,30\n\t"
		"lhzx %[p0],%[table],%[p0]\n\t"
		"rlwinm %[p3],%[v],1,23,30\n\t"
		"lhzx %[p1],%[table],%[p1]\n\t"
		"lhzx %[p2],%[table],%[p2]\n\t"
		"lhzx %[p3],%[table],%[p3]\n\t"
		"sth %[p0],2*\\off(%[dst])\n\t"
		"sth %[p1],2*\\off+2(%[dst])\n\t"
		"sth %[p2],2*\\off+4(%[dst])\n\t"
		"sth %[p3],2*\\off+6(%[dst])\n\t"
		".endr\n\t"
		"3:\n\t"
		"addi %[src],%[src],32\n\t"
		"addi %[dst],%[dst],64\n\t"
		"bdnz 1b"
		: [src] "+&b"(a), [dst] "+&b"(to), [v] "=&r"(v),
		  [p0] "=&r"(p0), [p1] "=&r"(p1), [p2] "=&r"(p2), [p3] "=&r"(p3)
		: [groups] "r"(8), [table] "b"(pal) : "ctr", "cr0", "memory");
#else
	for (int n = 0; n < 256; n += 4)
	{
		to[n] = pal[a[n]];
		to[n + 1] = pal[a[n + 1]];
		to[n + 2] = pal[a[n + 2]];
		to[n + 3] = pal[a[n + 3]];
	}
#endif
}

/* with colour math: main and sub screen, or main and one colour */
INLINE void mathLine(U16 *to, U32 which, bool sub, bool minus, bool half)
{
	const U8 *const a = AT(V.pix[0]), *const b = AT(V.pix[1]), *const lay = AT(V.lay);
	const U32 fixed = turn(P.fixed);
	const U16 *const pal = V.pal;
#if SNES_COLOR_PPC
	ag_snes_math(to, a, b, lay, pal, fixed, which, sub | (half << 1) | (minus << 2));
#else
	int i, k;
	for (i = 0; i < 256; i += 4)
	{
		const U32 l = *(const U32*)(lay + i) & which;
		if (l == 0)
		{
			to[i] = pal[a[i]];
			to[i + 1] = pal[a[i + 1]];
			to[i + 2] = pal[a[i + 2]];
			to[i + 3] = pal[a[i + 3]];
			continue;
		}
		for (k = i; k < i + 4; k++)
		{
			U32 c = pal[a[k]];
			if (l == which || (lay[k] & which & 0xFF))
			{
				if (!sub)
					c = blend(c, fixed, minus, half);
				else if (b[k] != 0)
					c = blend(c, pal[b[k]], minus, half);
				else
					c = blend(c, fixed, minus, false);
			}
			to[k] = c;
		}
	}
#endif
}

/* anything else: windows for the colours, direct colours, 512 dots */
NOINLINE void slowLine(U16 *to, bool wide, bool dir)
{
	const U8 *const a = AT(V.pix[0]), *const b = AT(V.pix[1]), *const lay = AT(V.lay), *const w = AT(V.win[5]);
#if SNES_COLOR_PPC
	ag_snes_slow(to, a, b, lay, V.pal, turn(P.fixed), V.winAny[5] ? w : NULL,
		R(31) | (R(30) << 8) | (dir << 16) | (wide << 17));
#else
	const U32 black = R(30) >> 6, none = R(30) >> 4 & 3, which = R(31) & 0x3F;
	const bool sub = R(30) & 2, minus = R(31) & 0x80, half = R(31) & 0x40;
	const U32 fixed = turn(P.fixed);
	int i;
	for (i = 0; i < 256; i++)
	{
		const bool in = V.winAny[5] && w[i];
		const bool clip = black == 3 || (black == 2 && in) || (black == 1 && !in), no = none == 3 || (none == 2 && in) || (none == 1 && !in);
		U32 c = clip ? 0 : dir && lay[i] == 1 ? direct(a[i]) : V.pal[a[i]];
		const U32 other = V.pal[b[i]];
		if (!no && (lay[i] & which))
		{
			const bool there = sub && b[i] != 0;
			const U32 y = there ? other : sub && wide ? V.pal[0] : fixed;
			const bool h = half && !clip && (!sub || there);
			c = minus ? blend(c, y, true, h) : blend(c, y, false, h);
		}
		if (wide)
		{
			to[i * 2] = other;
			to[i * 2 + 1] = c;
		}
		else
			to[i] = c;
	}
#endif
}

INLINE void dimLine(U16 *to, U32 w, U32 bright)
{
	static U8 lut[32];
	static U32 for_ = 99;
#if SNES_COLOR_PPC
	ag_snes_dim(to, w, bright, lut, &for_);
#else
	U32 n;
	if (for_ != bright)
	{
		for (n = 0; n < 32; n++)
			lut[n] = (n * bright + 7) / 15;
		for_ = bright;
	}
	for (n = 0; n < w; n++)
	{
		const U32 c = to[n];
		to[n] = lut[c >> 10 & 31] << 10 | lut[c >> 5 & 31] << 5 | lut[c & 31];
	}
#endif
}

static void ppu_line(U32 line)
{
	const U32 mode = R(05) & 7, bright = R(00) & 15, l = line - 1;
	static const U8 bpp[8][4] = { {2,2,2,2}, {4,4,2,0}, {4,4,0,0}, {8,4,0,0}, {8,2,0,0}, {4,2,0,0}, {4,0,0,0}, {0,0,0,0} };
#if SNES_COLOR_PPC
	static const U8 mask[7] = {15, 7, 3, 3, 3, 3, 1};
#endif
	const U32 used = R(2C) | R(2D);
	const bool hires = mode == 5 || mode == 6, wide = hires || (R(33) & 8);
	U16 *to;
	U32 size = (R(06) >> 4) + 1, row_, mline = line, n;
	bool needSub, dir;
	if (l >= 239)
		return;
	if (!cart.draw)
	{
		if (V.sprites)
			findSprites();
		if (V.tooMany[l] && !(R(00) & 0x80))
			P.over |= 0x40;
		return;
	}
	row_ = P.interlace ? l * 2 + (P.odd ? 1 : 0) : l;
	to = V.out + row_ * OUT_W;
	V.wide[l] = wide;
	if (R(00) & 0x80 || bright == 0)
	{
		memset(to, 0, OUT_W * 2);
		V.wide[l] = 2;		/* black is both */
		return;
	}
	if (wide)
		V.anyWide = true;
	V.kind[0] = V.kind[1] = V.kind[2] = V.kind[3] = 0;
	if (size > 1 && (R(06) & 15))
		mline = line - (line - P.mosaicFrom) % size;
	if (mode == 7)
	{
		if (used & 3)
		{
			bgMode7(R(06) & 1 ? mline : line);
			if (size > 1 && (R(06) & 1))
			{
				mosaic(0, size);
				if (V.kind[1])
					mosaic(1, size);
			}
		}
	}
#if SNES_COLOR_PPC
	/* Only visit enabled backgrounds that exist in this video mode.
	 * Extract the least significant bit first to retain BG1..4 order. */
	else for (U32 active = used & mask[mode]; active; )
	{
		U32 bit;
		__asm__("neg %0,%2\n\t"
		        "and %0,%0,%2\n\t"
		        "cntlzw %1,%0\n\t"
		        "xor %2,%2,%0\n\t"
		        "subfic %1,%1,31"
		        : "=&r"(bit), "=&r"(n), "+r"(active) : : "xer");
		const U32 at = R(06) & bit ? mline : line;
#else
	else for (n = 0; n < 4; n++)
	{
		const U32 at = R(06) >> n & 1 ? mline : line;
		if (!(used >> n & 1) || bpp[mode][n] == 0)
			continue;
#endif
		if (hires)
			bgWide(n, at, bpp[mode][n], mode == 6);
		else if (mode == 2 || mode == 4)
			bgOffsets(n, at, bpp[mode][n]);
		else if (bpp[mode][n] == 2)
			bg2(n, at);
		else if (bpp[mode][n] == 4)
			bg4(n, at);
		else
			bg8(n, at);
		if (size > 1 && (R(06) >> n & 1))
			mosaic(n, size);
	}
	if (used & 0x10)
		sprites(l);
	else
		V.objHas = 0;
	if (V.windows)
		makeWindows();
	{
		const U32 which = R(31) & 0x3F, sel = R(30);
		const bool math = which != 0 && (sel & 0x30) != 0x30;
		dir = (sel & 1) && (mode == 3 || mode == 4 || mode == 7);
		needSub = wide || (math && (sel & 2));
		withLay = math || dir;
		screen(0);
		if (needSub)
			screen(1);
		if (wide || dir || (sel & 0xF0) != 0)
		{
			const bool plain = !wide && !dir && !V.winAny[5] && (sel & 0xC0) != 0xC0 && (sel & 0xC0) != 0x40 && (sel & 0x30) != 0x10;
			if (!plain)
			{
				slowLine(to, wide, dir);
				goto brightness;
			}
		}
		/* With a zero fixed colour and no halving, mathLine(which=0) is a plain lookup. */
		if (!math || (!(sel & 2) && P.fixed == 0 && !(R(31) & 0x40)))
			paletteLine(to, AT(V.pix[0]), V.pal);
		else switch ((sel & 2) >> 1 | (R(31) >> 5 & 6))	/* bit 0: sub, 1: half, 2: minus */
		{
		case 0: mathLine(to, REP(which), false, false, false); break;
		case 1: mathLine(to, REP(which), true, false, false); break;
		case 2: mathLine(to, REP(which), false, false, true); break;
		case 3: mathLine(to, REP(which), true, false, true); break;
		case 4: mathLine(to, REP(which), false, true, false); break;
		case 5: mathLine(to, REP(which), true, true, false); break;
		case 6: mathLine(to, REP(which), false, true, true); break;
		default: mathLine(to, REP(which), true, true, true); break;
		}
	}
brightness:
	if (bright < 15)
		dimLine(to, wide ? 512 : 256, bright);
}

/* the finished picture: lines with 256 dots get as wide as the others */
static void ppu_finish(int *width, int *height)
{
#if SNES_COLOR_PPC
	ag_snes_finish(width, height, V.out, V.wide, P.overscan, !!P.interlace, !!P.odd, V.anyWide);
#else
	const int lines = P.overscan ? 239 : 224;
	int l;
	if (V.anyWide)
		for (l = 0; l < lines; l++)
			if (V.wide[l] == 0)
			{
				U16 *const p = V.out + (P.interlace ? l * 2 + (P.odd ? 1 : 0) : l) * OUT_W;
				int x;
				for (x = 255; x >= 0; x--)
					p[x * 2] = p[x * 2 + 1] = p[x];
			}
	*width = V.anyWide ? 512 : 256;
	*height = P.interlace ? lines * 2 : lines;
#endif
}
