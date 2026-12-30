/* Chips in cartridges: the DSP-1 (Super Mario Kart, Pilotwings and others). Everything else is for the old emulator. */
#include "dsp1.h"

enum { D_COMMAND, D_IN, D_OUT };
static struct { U8 how; } chip;		/* 1: banks 20-3F, 2: banks 60-6F, 3: 6000-7FFF in banks 00-1F */

static bool chip_begin(const U8 *h, int kind)
{
	const U32 map = h[0x15], type = h[0x16];
	chip.how = 0;
	if ((type == 3 && map == 0x30) || (type == 5 && map == 0x20) || (type == 5 && map == 0x30 && h[0x1A] == 0xB2))
		return false;	/* DSP-4, DSP-2, DSP-3 */
	if (kind == LOROM)
		chip.how = cart.romSize > 0x100000 ? 2 : 1;
	else if (kind == HIROM)
		chip.how = 3;
	return chip.how != 0;
}

/* called while the pages are laid out: these must stay empty, so that every access comes here */
static bool chip_there(U32 at)
{
	const U32 bank = at >> 16 & 0x7F, a = at & 0xFFFF;
	switch (chip.how)
	{
	case 1: return bank >= 0x20 && bank < 0x40 && a >= 0x8000;
	case 2: return bank >= 0x60 && bank < 0x70 && a < 0x8000;
	case 3: return bank < 0x20 && a >= 0x6000 && a < 0x8000;
	}
	return false;
}

static bool chip_status(U32 at)
{
	return chip.how == 1 ? (at & 0x4000) != 0 : chip.how == 2 ? (at & 0x4000) != 0 : (at & 0x1000) != 0;
}

static void chip_reset(void)
{
	memset(&D, 0, sizeof(D));
	D.dr = 0x80;
}

/* Both interpolations use the same table entries. */
#if defined(__powerpc__) && (defined(HW_RVL) || defined(GEKKO)) && BIG && !defined(AFTERGLOW_PORTABLE)
extern U32 ag_dsp1_sincos(short, const I16 *, const I16 *);
static void dspSinCos(short a, short *s, short *c)
{
	const U32 pair = ag_dsp1_sincos(a, DSP1_SinTable, DSP1_MulTable);
	*s = pair >> 16;
	*c = (U16)pair;
}
#else
static void dspSinCos(short a, short *s, short *c)
{
	*s = DSP1_Sin(a);
	*c = DSP1_Cos(a);
}
#endif

/* turning by three angles; what the chip keeps are half values */
static void dspMatrix(short (*m)[3], short s, short az, short ay, short ax)
{
	short sz, cz, sy, cy, sx, cx;
	dspSinCos(az, &sz, &cz);
	dspSinCos(ay, &sy, &cy);
	dspSinCos(ax, &sx, &cx);
	s >>= 1;
	m[0][0] = (s * cz >> 15) * cy >> 15;
	m[0][1] = -((s * sz >> 15) * cy >> 15);
	m[0][2] = s * sy >> 15;
	m[1][0] = ((s * sz >> 15) * cx >> 15) + (((s * cz >> 15) * sx >> 15) * sy >> 15);
	m[1][1] = ((s * cz >> 15) * cx >> 15) - (((s * sz >> 15) * sx >> 15) * sy >> 15);
	m[1][2] = -((s * sx >> 15) * cy >> 15);
	m[2][0] = ((s * sz >> 15) * sx >> 15) - (((s * cz >> 15) * cx >> 15) * sy >> 15);
	m[2][1] = ((s * cz >> 15) * sx >> 15) + (((s * sz >> 15) * cx >> 15) * sy >> 15);
	m[2][2] = (s * cx >> 15) * cy >> 15;
}

static short dspLength(int r)
{
	short c, e, pos, a, b, v;
	if (r == 0)
		return 0;
	DSP1_NormalizeDouble(r, &c, &e);
	if (e & 1)
		c = c * 0x4000 >> 15;
	pos = c * 0x40 >> 15;
	a = DSP1ROM[0xD5 + pos];
	b = DSP1ROM[0xD6 + pos];
	v = ((b - a) * (c & 0x1FF) >> 9) + a;
	return v >> (e >> 1);
}

static void dspGyrate(const short *i, short *o)
{
	const short zr = i[0], xr = i[1], yr = i[2], u = i[3], f = i[4], l = i[5];
	short sec, eSec, t, s, c, e, sy, cy, sx, cx;
	dspSinCos(yr, &sy, &cy);
	dspSinCos(xr, &sx, &cx);
	DSP1_Inverse(cx, 0, &sec, &eSec);
	DSP1_NormalizeDouble(u * cy - f * sy, &c, &e);
	e = eSec - e;
	DSP1_Normalize(c * sec >> 15, &c, &e);
	o[0] = zr + DSP1_Truncate(c, e);
	o[1] = xr + (u * sy >> 15) + (f * cy >> 15);
	DSP1_NormalizeDouble(u * cy + f * sy, &c, &e);
	e = eSec - e;
	DSP1_Normalize(sx, &s, &e);
	t = sec * s >> 15;
	DSP1_Normalize(-(c * t >> 15), &c, &e);
	o[2] = yr + DSP1_Truncate(c, e) + l;
}

static void dspTurn(short a, short x, short y, short *ox, short *oy)
{
	short s, c;
	dspSinCos(a, &s, &c);
	*ox = (y * s >> 15) + (x * c >> 15);
	*oy = (y * c >> 15) - (x * s >> 15);
}

/* how many words go in and come out, by the command's low six bits */
static const U8 dspIn[64] = {
	2, 4, 7, 3, 2, 4, 3, 1, 3, 3, 1, 3, 3, 3, 2, 1,  2, 4, 7, 3, 6, 4, 3, 1, 4, 3, 1, 3, 6, 3, 2, 1,
	2, 4, 7, 3, 2, 4, 3, 1, 3, 3, 0, 3, 3, 3, 2, 1,  2, 4, 7, 3, 6, 4, 3, 1, 4, 3, 0, 3, 6, 3, 2, 1 };

static U32 dspDo(U32 cmd)
{
	const short *const i = (const short*)D.in;
	short *const o = (short*)D.out, (*const m)[3] = D.m[(cmd >> 4) % 3];
	int k;
	switch (cmd)
	{
	case 0x00: o[0] = i[0] * i[1] >> 15; return 1;
	case 0x20: o[0] = (i[0] * i[1] >> 15) + 1; return 1;
	case 0x10: case 0x30: DSP1_Inverse(i[0], i[1], &o[0], &o[1]); return 2;
	case 0x04: case 0x24:
	{
		short s, c;
		dspSinCos(i[0], &s, &c);
		o[0] = s * i[1] >> 15;
		o[1] = c * i[1] >> 15;
		return 2;
	}
	case 0x08: { const U32 r = ((U32)(i[0] * i[0]) + (U32)(i[1] * i[1]) + (U32)(i[2] * i[2])) << 1; o[0] = r; o[1] = r >> 16; return 2; }
	case 0x18: case 0x38:
		o[0] = ((I32)((U32)(i[0] * i[0]) + (U32)(i[1] * i[1]) + (U32)(i[2] * i[2]) - (U32)(i[3] * i[3])) >> 15) + (cmd >> 5);
		return 1;
	case 0x28: o[0] = dspLength((U32)(i[0] * i[0]) + (U32)(i[1] * i[1]) + (U32)(i[2] * i[2])); return 1;
	case 0x0C: case 0x2C: dspTurn(i[0], i[1], i[2], &o[0], &o[1]); return 2;
	case 0x1C: case 0x3C:
	{
		short x, y, z;
		dspTurn(i[0], i[3], i[4], &x, &y);
		dspTurn(i[1], i[5], x, &z, &o[0]);
		dspTurn(i[2], y, z, &o[1], &o[2]);
		return 3;
	}
	case 0x02: case 0x12: case 0x22: case 0x32:
		DSP1_Parameter(i[0], i[1], i[2], i[3], i[4], i[5], i[6], &o[0], &o[1], &o[2], &o[3]);
		return 4;
	case 0x0A: case 0x1A: DSP1_Raster(i[0], &o[0], &o[1], &o[2], &o[3]); return 4;
	case 0x06: case 0x16: case 0x26: case 0x36: DSP1_Project(i[0], i[1], i[2], &o[0], &o[1], &o[2]); return 3;
	case 0x0E: case 0x1E: case 0x2E: case 0x3E: DSP1_Target(i[0], i[1], &o[0], &o[1]); return 2;
	case 0x14: case 0x34: dspGyrate(i, o); return 3;
	case 0x01: case 0x05: case 0x31: case 0x35: case 0x11: case 0x15: case 0x21: case 0x25:
		dspMatrix(m, i[0], i[1], i[2], i[3]);
		return 0;
	case 0x0D: case 0x09: case 0x3D: case 0x39: case 0x1D: case 0x19: case 0x2D: case 0x29:
		for (k = 0; k < 3; k++)
			o[k] = (i[0] * m[k][0] >> 15) + (i[1] * m[k][1] >> 15) + (i[2] * m[k][2] >> 15);
		return 3;
	case 0x03: case 0x33: case 0x13: case 0x23:
		for (k = 0; k < 3; k++)
			o[k] = (i[0] * m[0][k] >> 15) + (i[1] * m[1][k] >> 15) + (i[2] * m[2][k] >> 15);
		return 3;
	case 0x0B: case 0x3B: case 0x1B: case 0x2B:
		o[0] = (I32)((U32)(i[0] * m[0][0]) + (U32)(i[1] * m[0][1]) + (U32)(i[2] * m[0][2])) >> 15;
		return 1;
	case 0x07: case 0x0F: o[0] = 0; return 1;		/* its memory is fine */
	case 0x27: case 0x2F: o[0] = 0x100; return 1;	/* and so big */
	}
	o[0] = 0;
	return 1;
}

static void dspOut(void)
{
	D.at = 0;
	D.wantOut = dspDo(D.command);
	D.state = D.wantOut ? D_OUT : D_COMMAND;
	D.dr = D.wantOut ? D.out[0] : 0x80;
}

/* a whole word has gone over the wire while results were waiting */
static void dspNext(void)
{
	if (++D.at < D.wantOut)
		D.dr = D.out[D.at];
	else if ((D.command == 0x0A || D.command == 0x1A) && D.dr != 0x8000)
	{
		D.in[0]++;	/* line after line, until somebody writes 8000 */
		dspOut();
	}
	else
	{
		D.state = D_COMMAND;
		D.dr = 0x80;
	}
}

static U32 chip_read(U32 at)
{
	U32 v;
	if (chip_status(at))
		return 0x80 | (D.half ? 0x10 : 0) | (D.state == D_COMMAND ? 0x04 : 0);
	if (D.state == D_COMMAND)
		return D.dr & 0xFF;
	v = D.half ? D.dr >> 8 : D.dr & 0xFF;
	D.half ^= 1;
	if (!D.half && D.state == D_OUT)
		dspNext();
	return v;
}

static void chip_write(U32 at, U32 v)
{
	if (chip_status(at))
		return;
	if (D.state == D_COMMAND)
	{
		if (v & 0xC0)
			return;		/* 80: nothing to do */
		D.command = v;
		D.half = 0;
		D.at = 0;
		D.wantIn = dspIn[v];
		if (D.wantIn)
			D.state = D_IN;
		return;
	}
	if (!D.half)
	{
		D.dr = (D.dr & 0xFF00) | v;
		D.half = 1;
		return;
	}
	D.dr = (D.dr & 0xFF) | v << 8;
	D.half = 0;
	if (D.state == D_OUT)
		dspNext();
	else
	{
		D.in[D.at++] = D.dr;
		if (D.at == D.wantIn)
			dspOut();
	}
}
