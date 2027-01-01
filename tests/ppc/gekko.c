/* A small model of the Wii's processor (Broadway, a PowerPC 750 with paired singles), for tests and for counting.
 * Unicorn knows no paired singles and no times. This one runs user code, big-endian, in one piece of memory:
 * the instructions that the compiler and this repository's routines use; anything else stops it with an error.
 * The clock is an estimate: two instructions a cycle in order, one for each unit, results as late as the manual says,
 * everything in the cache. It is for comparing two versions of a routine, not for predicting a Wii.
 * Built as a shared library by gekko.py. */
#include <math.h>
#include <stdint.h>
#include <string.h>
#include <stdio.h>
typedef uint32_t u32; typedef int32_t s32; typedef uint64_t u64; typedef int64_t s64; typedef uint8_t u8;
typedef struct {
	u32 r[32]; double f[32], p[32]; u32 cr, lr, ctr, xer, pc, gqr[8]; u64 ran, clock; u32 bad, low, size;
	u8 *mem; u32 *hits;	/* hits: instructions run, one counter for each word of the first hitWords words */
	u32 hitLow, hitWords;
	double fpscr;
} Cpu;

static u8 *at(Cpu *c, u32 a, u32 n) { static u8 none[64]; if (a - c->low >= c->size || a - c->low + n > c->size) { if (!c->bad) c->bad = 0xBAD00000u | (c->pc & 0xFFFFF); return none; } return c->mem + (a - c->low); }
static u32 r32(Cpu *c, u32 a) { u32 v; memcpy(&v, at(c, a, 4), 4); return __builtin_bswap32(v); }
static void w32(Cpu *c, u32 a, u32 v) { v = __builtin_bswap32(v); memcpy(at(c, a, 4), &v, 4); }
static u32 r16(Cpu *c, u32 a) { u8 *p = at(c, a, 2); return p[0] << 8 | p[1]; }
static void w16(Cpu *c, u32 a, u32 v) { u8 *p = at(c, a, 2); p[0] = v >> 8; p[1] = v; }
static float f32(u32 v) { float f; memcpy(&f, &v, 4); return f; }
static u32 b32(float f) { u32 v; memcpy(&v, &f, 4); return v; }
static double r64(Cpu *c, u32 a) { u64 v = (u64)r32(c, a) << 32 | r32(c, a + 4); double d; memcpy(&d, &v, 8); return d; }
static u64 b64(double d) { u64 v; memcpy(&v, &d, 8); return v; }
static void w64(Cpu *c, u32 a, double d) { u64 v = b64(d); w32(c, a, v >> 32); w32(c, a + 4, (u32)v); }

static void crSet(Cpu *c, int n, u32 v) { const int s = 28 - 4 * n; c->cr = (c->cr & ~(15u << s)) | v << s; }
static void rec(Cpu *c, u32 v) { crSet(c, 0, (s32)v < 0 ? 8 : v ? 4 : 2); }
static void fcmp(Cpu *c, int n, double a, double b) { crSet(c, n, a != a || b != b ? 1 : a < b ? 8 : a > b ? 4 : 2); }
static u32 mask(int mb, int me) { u32 m = (0xFFFFFFFFu >> mb) & (0xFFFFFFFFu << (31 - me)); return mb <= me ? m : (0xFFFFFFFFu >> mb) | (0xFFFFFFFFu << (31 - me)); }
static u32 rol(u32 v, int n) { return n ? v << n | v >> (32 - n) : v; }

static double qLoad(Cpu *c, u32 *a, u32 q)
{
	const u32 t = q >> 16 & 7; int s = q >> 24 & 63; double v;
	if (s > 31) s -= 64;
	switch (t) {
		case 0: v = f32(r32(c, *a)); *a += 4; return v;
		case 4: v = *at(c, *a, 1); *a += 1; break;
		case 5: v = r16(c, *a); *a += 2; break;
		case 6: v = (signed char)*at(c, *a, 1); *a += 1; break;
		case 7: v = (short)r16(c, *a); *a += 2; break;
		default: c->bad = c->pc; return 0;
	}
	return ldexp(v, -s);
}
static void qStore(Cpu *c, u32 *a, u32 q, double v)
{
	const u32 t = q & 7; int s = q >> 8 & 63; static const double lo[4] = { 0, 0, -128, -32768 }, hi[4] = { 255, 65535, 127, 32767 };
	if (s > 31) s -= 64;
	if (t == 0) { w32(c, *a, b32((float)v)); *a += 4; return; }
	if (t < 4) { c->bad = c->pc; return; }
	v = ldexp(v, s); v = v < lo[t - 4] ? lo[t - 4] : v > hi[t - 4] ? hi[t - 4] : v != v ? 0 : trunc(v);
	if (t & 1) { w16(c, *a, (u32)(s32)v); *a += 2; } else { *at(c, *a, 1) = (u8)(s32)v; *a += 1; }
}

/* units */
enum { IU, IU1, LSU, FPU, BR, SRU };
#define CRX 64
#define CTRX 65
#define LRX 66
#define XERX 67
typedef struct { int unit, late, busy, n, in[5], out[2]; } Use;

/* One instruction. u: what it reads and writes, for the clock. */
static void step(Cpu *c, u32 i, Use *u)
{
	const int op = i >> 26, d = i >> 21 & 31, a = i >> 16 & 31, b = i >> 11 & 31, cc = i >> 6 & 31;
	u32 *const r = c->r; double *const f = c->f, *const p = c->p;
	const s32 imm = (short)i; u32 next = c->pc + 4, ea, v;
	#define IN(x) u->in[u->n++] = (x)
	#define OUT(x) u->out[0] = (x)
	#define BASE (a ? r[a] : 0)
	u->unit = IU; u->late = 1; u->busy = 1; u->n = 0; u->out[0] = u->out[1] = -1;
	switch (op) {
	case 7: IN(a); OUT(d); u->unit = IU1; u->late = u->busy = 3; r[d] = r[a] * imm; break;
	case 8: IN(a); OUT(d); u->out[1] = XERX; { u64 t = (u64)(u32)~r[a] + (u32)imm + 1; r[d] = (u32)t; c->xer = (c->xer & ~0x20000000u) | (u32)(t >> 32) << 29; } break;
	case 10: IN(a); OUT(CRX + 8 + (d >> 2)); { u32 x = i & 65535; crSet(c, d >> 2, r[a] < x ? 8 : r[a] > x ? 4 : 2); } break;
	case 11: IN(a); OUT(CRX + 8 + (d >> 2)); crSet(c, d >> 2, (s32)r[a] < imm ? 8 : (s32)r[a] > imm ? 4 : 2); break;
	case 12: case 13: IN(a); OUT(d); u->out[1] = XERX; { u64 t = (u64)r[a] + (u32)imm; r[d] = (u32)t; c->xer = (c->xer & ~0x20000000u) | (u32)(t >> 32) << 29; if (op == 13) rec(c, r[d]); } break;
	case 14: if (a) IN(a); OUT(d); r[d] = BASE + imm; break;
	case 15: if (a) IN(a); OUT(d); r[d] = BASE + ((u32)imm << 16); break;
	case 16: case 19: {
		int go = 1, xo = i >> 1 & 1023;
		if (op == 19 && xo != 16 && xo != 528) {
			u32 x, y = 0; u->unit = SRU;
			if (xo == 150) return (void)(c->pc = next);
			if (xo == 0) { crSet(c, d >> 2, c->cr >> (28 - 4 * (a >> 2)) & 15); IN(CRX + 8 + (a >> 2)); OUT(CRX + 8 + (d >> 2)); break; }
			x = c->cr >> (31 - a) & 1; y = c->cr >> (31 - b) & 1; IN(CRX + 8 + (a >> 2)); IN(CRX + 8 + (b >> 2)); OUT(CRX + 8 + (d >> 2));
			switch (xo) { case 449: x |= y; break; case 193: x ^= y; break; case 257: x &= y; break; case 33: x = !(x | y); break; case 289: x = !(x ^ y); break; case 129: x &= !y; break; case 417: x |= !y; break; case 225: x = !(x & y); break; default: c->bad = c->pc; }
			c->cr = (c->cr & ~(1u << (31 - d))) | x << (31 - d); break;
		}
		u->unit = BR;
		if (!(d & 4)) { c->ctr--; go = (c->ctr != 0) != (d >> 1 & 1); }
		if (!(d & 16)) { IN(CRX + 8 + (a >> 2)); go &= (c->cr >> (31 - a) & 1) == (u32)(d >> 3 & 1); }
		ea = op == 16 ? c->pc + (short)(i & 0xFFFC) : xo == 16 ? c->lr & ~3u : c->ctr & ~3u;
		if (op == 19) IN(xo == 16 ? LRX : CTRX);
		if (i & 1) c->lr = next;
		if (go) next = ea; break; }
	case 18: u->unit = BR; if (i & 1) c->lr = next; next = c->pc + ((s32)(i << 6) >> 6 & ~3); break;
	case 20: case 21: case 23: {
		u32 m = mask(cc, i >> 1 & 31); IN(d); if (op == 23) IN(b); if (op == 20) IN(a); OUT(a);
		v = rol(r[d], op == 23 ? r[b] & 31 : (u32)b); r[a] = op == 20 ? (r[a] & ~m) | (v & m) : v & m; if (i & 1) { rec(c, r[a]); u->out[1] = CRX + 8; } break; }
	case 24: IN(d); OUT(a); r[a] = r[d] | (i & 65535); break;
	case 25: IN(d); OUT(a); r[a] = r[d] | i << 16; break;
	case 26: IN(d); OUT(a); r[a] = r[d] ^ (i & 65535); break;
	case 27: IN(d); OUT(a); r[a] = r[d] ^ i << 16; break;
	case 28: IN(d); OUT(a); u->out[1] = CRX + 8; rec(c, r[a] = r[d] & (i & 65535)); break;
	case 29: IN(d); OUT(a); u->out[1] = CRX + 8; rec(c, r[a] = r[d] & i << 16); break;
	case 31: {
		const int xo = i >> 1 & 1023, x9 = xo & 511; int arith = 1;
		u64 t;
		switch (x9) {	/* these have an OE bit */
			case 266: IN(a); IN(b); OUT(d); v = r[a] + r[b]; break;
			case 40: IN(a); IN(b); OUT(d); v = r[b] - r[a]; break;
			case 104: IN(a); OUT(d); v = -r[a]; break;
			case 10: IN(a); IN(b); OUT(d); u->out[1] = XERX; t = (u64)r[a] + r[b]; goto carry;
			case 8: IN(a); IN(b); OUT(d); u->out[1] = XERX; t = (u64)(u32)~r[a] + r[b] + 1; goto carry;
			case 138: IN(a); IN(b); IN(XERX); OUT(d); u->out[1] = XERX; t = (u64)r[a] + r[b] + (c->xer >> 29 & 1); goto carry;
			case 136: IN(a); IN(b); IN(XERX); OUT(d); u->out[1] = XERX; t = (u64)(u32)~r[a] + r[b] + (c->xer >> 29 & 1); goto carry;
			case 202: IN(a); IN(XERX); OUT(d); u->out[1] = XERX; t = (u64)r[a] + (c->xer >> 29 & 1); goto carry;
			case 200: IN(a); IN(XERX); OUT(d); u->out[1] = XERX; t = (u64)(u32)~r[a] + (c->xer >> 29 & 1); goto carry;
			case 234: IN(a); IN(XERX); OUT(d); u->out[1] = XERX; t = (u64)r[a] + 0xFFFFFFFFu + (c->xer >> 29 & 1); goto carry;
			case 232: IN(a); IN(XERX); OUT(d); u->out[1] = XERX; t = (u64)(u32)~r[a] + 0xFFFFFFFFu + (c->xer >> 29 & 1);
			carry: v = (u32)t; c->xer = (c->xer & ~0x20000000u) | (u32)(t >> 32 & 1) << 29; break;
			case 235: case 75: case 11: { s32 y = r[b]; IN(a); IN(b); OUT(d); u->unit = IU1;
				u->late = u->busy = y >= -128 && y < 128 ? 2 : y >= -32768 && y < 32768 ? 3 : y >= -8388608 && y < 8388608 ? 4 : 5; if (x9 == 11 && y < 0) u->late = ++u->busy;
				v = x9 == 235 ? r[a] * r[b] : x9 == 75 ? (u32)((s64)(s32)r[a] * y >> 32) : (u32)((u64)r[a] * r[b] >> 32); break; }
			case 459: case 491: IN(a); IN(b); OUT(d); u->unit = IU1; u->late = u->busy = 19;
				v = !r[b] || (x9 == 491 && r[a] == 0x80000000u && r[b] == ~0u) ? 0 : x9 == 459 ? r[a] / r[b] : (u32)((s32)r[a] / (s32)r[b]); break;
			default: arith = 0;
		}
		if (arith) { r[d] = v; if (i & 1) { rec(c, v); if (u->out[1] < 0) u->out[1] = CRX + 8; } break; }
		arith = 1;
		switch (xo) {	/* to rA */
			case 28: v = r[d] & r[b]; break; case 444: v = r[d] | r[b]; break; case 316: v = r[d] ^ r[b]; break;
			case 60: v = r[d] & ~r[b]; break; case 412: v = r[d] | ~r[b]; break; case 124: v = ~(r[d] | r[b]); break;
			case 476: v = ~(r[d] & r[b]); break; case 284: v = ~(r[d] ^ r[b]); break;
			case 24: v = r[b] & 32 ? 0 : r[d] << (r[b] & 31); break; case 536: v = r[b] & 32 ? 0 : r[d] >> (r[b] & 31); break;
			case 922: v = (u32)(s32)(short)r[d]; break; case 954: v = (u32)(s32)(signed char)r[d]; break;
			case 26: v = r[d] ? __builtin_clz(r[d]) : 32; break;
			case 792: case 824: { int n = xo == 824 ? b : (int)(r[b] & 63); s32 x = r[d]; v = (u32)(n > 31 ? x >> 31 : x >> n); u->out[1] = XERX;
				c->xer = (c->xer & ~0x20000000u) | (u32)(x < 0 && (n > 31 || (n && (u32)x << (32 - n)))) << 29; break; }
			default: arith = 0;
		}
		if (arith) { IN(d); if (xo != 824 && xo != 922 && xo != 954 && xo != 26) IN(b); OUT(a); r[a] = v; if (i & 1) { rec(c, v); if (u->out[1] < 0) u->out[1] = CRX + 8; } break; }
		ea = BASE + r[b];
		switch (xo) {
			case 0: IN(a); IN(b); OUT(CRX + 8 + (d >> 2)); crSet(c, d >> 2, (s32)r[a] < (s32)r[b] ? 8 : (s32)r[a] > (s32)r[b] ? 4 : 2); break;
			case 32: IN(a); IN(b); OUT(CRX + 8 + (d >> 2)); crSet(c, d >> 2, r[a] < r[b] ? 8 : r[a] > r[b] ? 4 : 2); break;
			case 19: u->unit = SRU; OUT(d); r[d] = c->cr; break;
			case 144: { int k; u->unit = SRU; IN(d); for (k = 0; k < 8; k++) if (i >> (12 + k) & 1) c->cr = (c->cr & ~(15u << 4 * k)) | (r[d] & 15u << 4 * k); break; }
			case 339: case 467: { const u32 s = a | b << 5; u32 *x = s == 8 ? &c->lr : s == 9 ? &c->ctr : s == 1 ? &c->xer : s >= 912 && s < 920 ? &c->gqr[s - 912] : 0; static u32 dummy;
				if (!x) { c->bad = c->pc; x = &dummy; } u->unit = SRU; u->late = 2;
				if (xo == 339) { OUT(d); r[d] = *x; IN(s == 8 ? LRX : s == 9 ? CTRX : XERX); } else { IN(d); *x = r[d]; OUT(s == 8 ? LRX : s == 9 ? CTRX : XERX); } break; }
			case 23: case 55: case 87: case 119: case 279: case 311: case 343: case 375: case 534: case 535: case 567: case 599: case 631:
				u->unit = LSU; u->late = 2; if (a) IN(a); IN(b); OUT(d);
				if (xo >= 535) { OUT(32 + d); if (xo < 599) f[d] = p[d] = f32(r32(c, ea)); else f[d] = r64(c, ea); }
				else r[d] = xo == 534 ? __builtin_bswap32(r32(c, ea)) : xo < 87 ? r32(c, ea) : xo < 279 ? *at(c, ea, 1) : xo < 343 ? r16(c, ea) : (u32)(s32)(short)r16(c, ea);
				if (xo & 32 && xo != 534) { r[a] = ea; u->out[1] = a; } break;
			case 151: case 183: case 215: case 247: case 407: case 439: case 663: case 695: case 727: case 759: case 983:
				u->unit = LSU; if (a) IN(a); IN(b); IN(xo >= 663 ? 32 + d : d);
				if (xo == 983) w32(c, ea, (u32)b64(f[d])); else if (xo >= 727) w64(c, ea, f[d]); else if (xo >= 663) w32(c, ea, b32((float)f[d]));
				else if (xo < 215) w32(c, ea, r[d]); else if (xo < 407) *at(c, ea, 1) = r[d]; else w16(c, ea, r[d]);
				if (xo & 32 && xo != 983) { r[a] = ea; u->out[1] = a; } break;
			case 1014: u->unit = LSU; memset(at(c, ea & ~31u, 32), 0, 32); break;
			case 86: case 54: case 278: case 246: case 470: case 982: case 598: u->unit = LSU; break;
			default: c->bad = c->pc;
		} break; }
	case 32: case 33: case 34: case 35: case 40: case 41: case 42: case 43: case 48: case 49: case 50: case 51:
		ea = BASE + imm; u->unit = LSU; u->late = 2; if (a) IN(a); OUT(op < 48 ? d : 32 + d); if (op & 1) { r[a] = ea; u->out[1] = a; }
		if (op < 34) r[d] = r32(c, ea); else if (op < 36) r[d] = *at(c, ea, 1); else if (op < 42) r[d] = r16(c, ea); else if (op < 44) r[d] = (u32)(s32)(short)r16(c, ea);
		else if (op < 50) f[d] = p[d] = f32(r32(c, ea)); else f[d] = r64(c, ea); break;
	case 36: case 37: case 38: case 39: case 44: case 45: case 52: case 53: case 54: case 55:
		ea = BASE + imm; u->unit = LSU; if (a) IN(a); IN(op < 48 ? d : 32 + d);
		if (op < 38) w32(c, ea, r[d]); else if (op < 40) *at(c, ea, 1) = r[d]; else if (op < 46) w16(c, ea, r[d]); else if (op < 54) w32(c, ea, b32((float)f[d])); else w64(c, ea, f[d]);
		if (op & 1) { r[a] = ea; u->out[1] = a; } break;
	case 46: ea = BASE + imm; u->unit = LSU; u->late = u->busy = 32 - d; for (int k = d; k < 32; k++, ea += 4) r[k] = r32(c, ea); break;
	case 47: ea = BASE + imm; u->unit = LSU; u->busy = 32 - d; for (int k = d; k < 32; k++, ea += 4) w32(c, ea, r[k]); break;
	case 56: case 57: case 60: case 61: {
		const u32 q = c->gqr[i >> 12 & 7]; const int one = i >> 15 & 1; ea = BASE + ((s32)(i << 20) >> 20); v = ea; u->unit = LSU; if (a) IN(a);
		if (op < 60) { u->late = 3; OUT(32 + d); f[d] = qLoad(c, &v, q); p[d] = one ? 1 : qLoad(c, &v, q); }
		else { IN(32 + d); if ((q & 7) && !one) u->busy = 2; qStore(c, &v, q, f[d]); if (!one) qStore(c, &v, q, p[d]); }
		if (op & 1) { r[a] = ea; u->out[1] = a; } break; }
	case 4: {
		const int xo = i >> 1 & 1023, x5 = xo & 31; double A = f[a], B = f[b], C = f[cc], a1 = p[a], b1 = p[b], c1 = p[cc], x, y;
		u->unit = FPU; u->late = 3;
		if ((xo & 63) == 6 || (xo & 63) == 7 || (xo & 63) == 38 || (xo & 63) == 39) {	/* psq_lx, psq_stx, and with update */
			const u32 q = c->gqr[i >> 7 & 7]; const int one = i >> 10 & 1; ea = v = BASE + r[b]; u->unit = LSU; if (a) IN(a); IN(b);
			if (!(xo & 1)) { OUT(32 + d); f[d] = qLoad(c, &v, q); p[d] = one ? 1 : qLoad(c, &v, q); } else { u->late = 1; IN(32 + d); qStore(c, &v, q, f[d]); if (!one) qStore(c, &v, q, p[d]); }
			if (xo & 32) { r[a] = ea; u->out[1] = a; } break; }
		OUT(32 + d); IN(32 + a); IN(32 + b); IN(32 + cc);
		switch (x5) {
			case 10: x = A + b1; y = c1; break; case 11: x = C; y = A + b1; break;
			case 12: x = A * C; y = a1 * C; break; case 13: x = A * c1; y = a1 * c1; break;
			case 14: x = fma(A, C, B); y = fma(a1, C, b1); break; case 15: x = fma(A, c1, B); y = fma(a1, c1, b1); break;
			case 18: x = A / B; y = a1 / b1; u->late = u->busy = 17; break;
			case 20: x = A - B; y = a1 - b1; break; case 21: x = A + B; y = a1 + b1; break;
			case 23: x = A >= 0 ? C : B; y = a1 >= 0 ? c1 : b1; break;
			case 24: x = 1 / B; y = 1 / b1; break; case 25: x = A * C; y = a1 * c1; break;
			case 28: x = fma(A, C, -B); y = fma(a1, c1, -b1); break; case 29: x = fma(A, C, B); y = fma(a1, c1, b1); break;
			case 30: x = -fma(A, C, -B); y = -fma(a1, c1, -b1); break; case 31: x = -fma(A, C, B); y = -fma(a1, c1, b1); break;
			default:
			switch (xo) {
				case 40: x = -B; y = -b1; break; case 72: x = B; y = b1; break;
				case 136: x = -fabs(B); y = -fabs(b1); break; case 264: x = fabs(B); y = fabs(b1); break;
				case 528: x = A; y = B; break; case 560: x = A; y = b1; break;
				case 592: x = a1; y = B; break; case 624: x = a1; y = b1; break;
				case 0: case 32: fcmp(c, d >> 2, A, B); OUT(CRX + 8 + (d >> 2)); goto done;
				case 64: case 96: fcmp(c, d >> 2, a1, b1); OUT(CRX + 8 + (d >> 2)); goto done;
				default: c->bad = c->pc; goto done;
			}
		}
		f[d] = (float)x; p[d] = (float)y; break; }
	case 59: case 63: {
		const int xo = i >> 1 & 1023, x5 = xo & 31; const double A = f[a], B = f[b], C = f[cc]; double x = 0;
		u->unit = FPU; u->late = op == 59 ? 3 : 3; OUT(32 + d); IN(32 + a); IN(32 + b); IN(32 + cc);
		switch (x5) {
			case 18: x = A / B; u->late = u->busy = op == 59 ? 17 : 31; break;
			case 20: x = A - B; break; case 21: x = A + B; break; case 23: x = A >= 0 ? C : B; break;
			case 24: x = 1 / B; break; case 25: x = A * C; if (op == 63) u->late = 4, u->busy = 2; break; case 26: x = 1 / sqrt(B); break;
			case 28: x = fma(A, C, -B); break; case 29: x = fma(A, C, B); break; case 30: x = -fma(A, C, -B); break; case 31: x = -fma(A, C, B); break;
			default:
			if (op == 59) { c->bad = c->pc; goto done; }
			switch (xo) {
				case 0: case 32: fcmp(c, d >> 2, A, B); OUT(CRX + 8 + (d >> 2)); goto done;
				case 12: x = (float)B; p[d] = x; break;
				case 14: case 15: { const double y = xo == 15 ? trunc(B) : rint(B); s64 k = y != y ? (s64)-2147483648LL : y > 2147483647. ? 2147483647 : y < -2147483648. ? (s64)-2147483648LL : (s64)y; u64 t = 0xFFF8000000000000ull | (u32)k; memcpy(&x, &t, 8); break; }
				case 40: x = -B; break; case 72: x = B; break; case 136: x = -fabs(B); break; case 264: x = fabs(B); break;
				case 583: x = c->fpscr; break; case 711: c->fpscr = B; goto done; case 38: case 70: goto done;
				default: c->bad = c->pc; goto done;
			}
		}
		if (op == 59) { x = (float)x; p[d] = x; }
		f[d] = x; break; }
	default: c->bad = c->pc;
	}
done:
	c->pc = next;
}

/* Runs until stop. 0: it got there, otherwise where it ended. */
u32 gekko_run(Cpu *c, u32 stop, u64 most)
{
	u64 ready[96], unit[6], now = c->clock; int width = 0;
	memset(ready, 0, sizeof ready); memset(unit, 0, sizeof unit);
	while (c->pc != stop && most--)
	{
		Use u; u64 t; int k, n; const u32 pc = c->pc;
		if (c->hits && (pc - c->hitLow) >> 2 < c->hitWords) c->hits[(pc - c->hitLow) >> 2]++;
		step(c, r32(c, pc), &u);
		if (c->bad) { c->pc = pc; return pc ? pc : 1; }
		c->ran++;
		if (u.unit == BR) { if (c->pc != pc + 4 && width) { now++; width = 0; } continue; }	/* folded; what follows comes a cycle later */
		t = now;
		for (k = 0; k < u.n; k++) if (ready[u.in[k]] > t) t = ready[u.in[k]];
		n = u.unit;
		if (n == IU && unit[IU] > t && unit[IU1] <= t) n = IU1; else if (n == IU && unit[IU] > t && unit[IU1] > t) t = unit[IU] < unit[IU1] ? unit[IU] : unit[IU1], n = unit[IU] <= t ? IU : IU1;
		if (unit[n] > t) t = unit[n];
		if (t > now) { now = t; width = 0; }
		unit[n] = now + u.busy;
		for (k = 0; k < 2; k++) if (u.out[k] >= 0) ready[u.out[k]] = now + (k ? 1 : u.late);
		if (++width == 2) { now++; width = 0; }
	}
	c->clock = now;
	return c->pc == stop ? 0 : c->pc;
}
