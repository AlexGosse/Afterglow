/* The SPC700. Included by apu.c. Reading F0 to FF and writing above FFC0 are the only places that aren't plain memory. */
static const U8 spcClocks[256] = {
	2,8,4,5,3,4,3,6,2,6,5,4,5,4,6,8, 2,8,4,5,4,5,5,6,5,5,6,5,2,2,4,6,
	2,8,4,5,3,4,3,6,2,6,5,4,5,4,5,4, 2,8,4,5,4,5,5,6,5,5,6,5,2,2,3,8,
	2,8,4,5,3,4,3,6,2,6,4,4,5,4,6,6, 2,8,4,5,4,5,5,6,5,5,4,5,2,2,4,3,
	2,8,4,5,3,4,3,6,2,6,4,4,5,4,5,5, 2,8,4,5,4,5,5,6,5,5,5,5,2,2,3,6,
	2,8,4,5,3,4,3,6,2,6,5,4,5,2,4,5, 2,8,4,5,4,5,5,6,5,5,5,5,2,2,12,5,
	3,8,4,5,3,4,3,6,2,6,4,4,5,2,4,4, 2,8,4,5,4,5,5,6,5,5,5,5,2,2,3,4,
	3,8,4,5,4,5,4,7,2,5,6,4,5,2,4,9, 2,8,4,5,5,6,6,7,4,5,5,5,2,2,6,3,
	2,8,4,5,3,4,3,6,2,4,5,3,4,3,4,3, 2,8,4,5,4,5,5,6,3,4,5,4,2,2,4,3 };

static I32 spcOwed;	/* clocks it may still run; below 0: it ran too long */

/* where the clock stands inside an instruction doesn't matter to anything that is heard: at its end */
#define NOW	(end - left)
#define RD(at)	({ const U32 _a = (at); UNLIKELY((_a & 0xFFF0) == 0xF0) ? ioRead(_a, NOW) : ram[_a]; })
#define WR(at, v) do { const U32 _a = (at), _v = (v) & 0xFF; if (UNLIKELY((_a & 0xFFF0) == 0xF0 || _a >= 0xFFC0)) ioWrite(_a, _v, NOW); else ram[_a] = _v; } while (0)
#define RDW_BYTES(at)	({ const U32 _w = (at); const U32 _l = RD(_w); _l | RD((_w & 0xFF00) | ((_w + 1) & 0xFF)) << 8; })
#define WRW_BYTES(at, lo, hi) do { WR(at, lo); WR(((at) & 0xFF00) | (((at) + 1) & 0xFF), hi); } while (0)
#ifdef AG_PPC_DSP
/* A direct-page word wraps within its page. Keep the ordered byte
 * accesses for unaligned pointers and the SPC700 I/O registers. */
INLINE bool spcPlainWord(U32 at)
{
	return !(at & 1) && (at & 0x1F0) != 0xF0;
}

INLINE U32 spcReadWord(U32 at)
{
	U32 result;
	__asm__("lhbrx %0,%1,%2" : "=r"(result) : "b"(A.ram), "r"(at), "m"(A.ram));
	return result;
}
INLINE void spcWriteWord(U32 at, U32 value)
{
	__asm__ volatile("sthbrx %0,%1,%2" :: "r"(value), "b"(A.ram), "r"(at) : "memory");
}
#define RDW(at) ({ const U32 _ptr = (at); LIKELY(spcPlainWord(_ptr)) ? spcReadWord(_ptr) : RDW_BYTES(_ptr); })
#define WRW(at, lo, hi) do { \
	if (LIKELY(spcPlainWord(at))) spcWriteWord((at), ((lo) & 0xFF) | (hi) << 8); \
	else WRW_BYTES(at, lo, hi); \
} while (0)
#else
#define RDW RDW_BYTES
#define WRW WRW_BYTES
#endif
#define F8	ram[pc++ & 0xFFFF]
#define NZ_(v)	(nz = (v) & 0xFF)		/* bit 8 and up: N was set by itself */
#define NOF()	((nz | nz >> 1) & 0x80)
#define PSW()	((NOF()) | v_ << 6 | dp >> 3 | b_ << 4 | h_ << 3 | i_ << 2 | ((nz & 0xFF) == 0 ? 2 : 0) | cy)
#define SETPSW(f) do { const U32 _f = (f); nz = (_f & 0x80 ? 0x100 : 0) | (~_f >> 1 & 1); v_ = _f >> 6 & 1; dp = (_f & 0x20) << 3; b_ = _f >> 4 & 1; h_ = _f >> 3 & 1; i_ = _f >> 2 & 1; cy = _f & 1; } while (0)
#define PSH(v)	(ram[0x100 | sp] = (v), sp = (sp - 1) & 0xFF)
#define POP	(sp = (sp + 1) & 0xFF, ram[0x100 | sp])

#define mDP	(dp | F8)
#define mDPX	(dp | ((F8 + x) & 0xFF))
#define mDPY	(dp | ((F8 + y) & 0xFF))
#define mX	(dp | x)
#define mY	(dp | y)
#define mABS	(pc += 2, LEAT(pc - 2))
#define mABX	((mABS + x) & 0xFFFF)
#define mABY	((mABS + y) & 0xFFFF)
#define mIDX	({ const U32 _i = mDPX; RDW(_i); })
#define mIDY	({ const U32 _i = mDP; (RDW(_i) + y) & 0xFFFF; })
#define LEAT(at) LE16(ram + ((at) & 0xFFFF))

#define oOR(d, s)  (d |= (s), NZ_(d))
#define oAND(d, s) (d &= (s), NZ_(d))
#define oEOR(d, s) (d ^= (s), NZ_(d))
#define oCMP(d, s) do { const U32 _r = (d) - (s); cy = _r >> 31 ^ 1; NZ_(_r); } while (0)
#define oADC(d, s) do { const U32 _s = (s), _r = (d) + _s + cy; v_ = (~((d) ^ _s) & ((d) ^ _r)) >> 7 & 1; h_ = ((d) ^ _s ^ _r) >> 4 & 1; cy = _r >> 8; d = _r & 0xFF; NZ_(d); } while (0)
#define oSBC(d, s) oADC(d, (s) ^ 0xFF)
#define oASL(d) (cy = (d) >> 7, d = ((d) << 1) & 0xFF, NZ_(d))
#define oLSR(d) (cy = (d) & 1, d = (d) >> 1, NZ_(d))
#define oROL(d) do { const U32 _r = (d) << 1 | cy; cy = _r >> 8; d = _r & 0xFF; NZ_(d); } while (0)
#define oROR(d) do { const U32 _r = (d) | cy << 8; cy = _r & 1; d = _r >> 1; NZ_(d); } while (0)
#define oINC(d) (d = ((d) + 1) & 0xFF, NZ_(d))
#define oDEC(d) (d = ((d) - 1) & 0xFF, NZ_(d))

#define N	break
#ifdef AG_PPC_DSP
/* The host cannot change F4..F7 until spcGo returns. A port load or
 * comparison followed by a taken BEQ/BNE back to itself repeats the
 * same register and flag result. Fold only complete periods, retaining
 * the exact instruction where this slice ends and its clock debt. */
INLINE I32 spcPoll(I32 clocks, U32 *pc, U32 period, U32 length)
{
	U32 quotient, elapsed;
	__asm__("divwu %0,%2,%3\n\t"
	        "mullw %1,%0,%3"
	        : "=&r"(quotient), "=r"(elapsed) : "r"(clocks), "r"(period));
	clocks -= (I32)elapsed;
	if (clocks > 4) return clocks - (I32)period;
	if (clocks) {
		*pc -= length;
		clocks -= 4;
	}
	return clocks;
}
#define SPC_POLL(addr, length, period) do { \
	if ((U32)(addr) - 0xF4 < 4 && left > 0 && \
	    ram[pc & 0xFFFF] == ((nz & 255) ? 0xD0 : 0xF0) && \
	    ram[(pc + 1) & 0xFFFF] == 256 - 2 - (length)) \
		left = spcPoll(left, &pc, period, length); \
} while (0)
#else
#define SPC_POLL(addr, length, period) ((void)0)
#endif
/* a group of eight: OR AND EOR CMP ADC SBC lie the same way */
#define GROUP(b, O) \
	case b + 4: O(a, RD(mDP)); N; case b + 5: O(a, RD(mABS)); N; case b + 6: O(a, RD(mX)); N; case b + 7: O(a, RD(mIDX)); N; case b + 8: O(a, F8); N; \
	case b + 9: { const U32 s = RD(mDP), to = mDP; U32 d = RD(to); O(d, s); if (b != 0x60) WR(to, d); } N; \
	case b + 0x14: O(a, RD(mDPX)); N; case b + 0x15: O(a, RD(mABX)); N; case b + 0x16: O(a, RD(mABY)); N; case b + 0x17: O(a, RD(mIDY)); N; \
	case b + 0x18: { const U32 s = F8, to = mDP; U32 d = RD(to); O(d, s); if (b != 0x60) WR(to, d); else SPC_POLL(to, 3, 9); } N; \
	case b + 0x19: { const U32 s = RD(mY), to = mX; U32 d = RD(to); O(d, s); if (b != 0x60) WR(to, d); } N;
#define SHIFT(b, O) \
	case b + 0x0B: { const U32 to = mDP; U32 d = RD(to); O(d); WR(to, d); } N; case b + 0x0C: { const U32 to = mABS; U32 d = RD(to); O(d); WR(to, d); } N; \
	case b + 0x1B: { const U32 to = mDPX; U32 d = RD(to); O(d); WR(to, d); } N; case b + 0x1C: O(a); N;
#define BR(op, yes) case op: if (yes) { pc += 1 + (I8)ram[pc & 0xFFFF]; left -= 2; } else pc++; N;
#define BITS(n) \
	case n << 5 | 0x02: { const U32 to = mDP; WR(to, RD(to) | 1 << n); } N; case n << 5 | 0x12: { const U32 to = mDP; WR(to, RD(to) & ~(1 << n)); } N; \
	case n << 5 | 0x03: { const U32 s = RD(mDP); if (s >> n & 1) { pc += 1 + (I8)ram[pc & 0xFFFF]; left -= 2; } else pc++; } N; \
	case n << 5 | 0x13: { const U32 s = RD(mDP); if (!(s >> n & 1)) { pc += 1 + (I8)ram[pc & 0xFFFF]; left -= 2; } else pc++; } N;
#define TCALL(n) case n << 4 | 1: PSH(pc >> 8 & 0xFF); PSH(pc & 0xFF); pc = LEAT(0xFFDE - n * 2); N;
#define CARRYBIT (at = mABS, bit = at >> 13, RD(at & 0x1FFF) >> bit & 1)

#ifdef AG_PPC_DSP
/* Consume complete taken iterations only. Leave the final decrement,
 * partial iterations and their exact clock debt to the interpreter. */
extern U64 ag_spc_delay(U32 clocks, U32 counter, U32 cost);
#define SPC_DELAY(d, cost) do { \
	const U64 result = ag_spc_delay(left, (d), (cost)); \
	left = result >> 32; (d) = (U32)result; \
} while (0)
#endif

static void spcGo(I32 clocks)
{
	U8 *const ram = A.ram;
	U32 a = A.a, x = A.x, y = A.y, sp = A.sp, pc = A.pc, nz, v_, dp, b_, h_, i_, cy;
	I32 left = spcOwed + clocks;
	const U32 end = A.clock + left;
	SETPSW(A.psw);
	if (A.stopped)
		left = left > 0 ? 0 : left;
	while (left > 0)
	{
		const U32 op = ram[pc++ & 0xFFFF];
		U32 at, bit;
		left -= spcClocks[op];
		switch (op)
		{
		GROUP(0x00, oOR) GROUP(0x20, oAND) GROUP(0x40, oEOR) GROUP(0x60, oCMP) GROUP(0x80, oADC) GROUP(0xA0, oSBC)
		SHIFT(0x00, oASL) SHIFT(0x20, oROL) SHIFT(0x40, oLSR) SHIFT(0x60, oROR) SHIFT(0x80, oDEC) SHIFT(0xA0, oINC)
		BITS(0) BITS(1) BITS(2) BITS(3) BITS(4) BITS(5) BITS(6) BITS(7)
		TCALL(0) TCALL(1) TCALL(2) TCALL(3) TCALL(4) TCALL(5) TCALL(6) TCALL(7) TCALL(8) TCALL(9) TCALL(10) TCALL(11) TCALL(12) TCALL(13) TCALL(14) TCALL(15)
		BR(0x10, !NOF()) BR(0x30, NOF()) BR(0x50, !v_) BR(0x70, v_) BR(0x90, !cy) BR(0xB0, cy) BR(0xF0, (nz & 0xFF) == 0)
#ifdef AG_PPC_DSP
		case 0xD0:
			if (nz & 0xFF)
			{
				const I8 disp = ram[pc & 0xFFFF];
				pc += 1 + disp;
				left -= 2;
				if (disp == -3 && left >= 6)
				{
					/* DEC reg / BNE. The first branch can have been entered
					 * without executing DEC, so do not infer the register from nz. */
					switch (ram[pc & 0xFFFF])
					{
					case 0x1D: if (x != 1) { SPC_DELAY(x, 6); NZ_(x); } break;
					case 0xDC: if (y != 1) { SPC_DELAY(y, 6); NZ_(y); } break;
					case 0x9C: if (a != 1) { SPC_DELAY(a, 6); NZ_(a); } break;
					}
				}
			}
			else pc++;
			N;
#else
		BR(0xD0, (nz & 0xFF) != 0)
#endif
		case 0x2F: pc += 1 + (I8)ram[pc & 0xFFFF]; if (ram[(pc) & 0xFFFF] == 0x2F && ram[(pc + 1) & 0xFFFF] == 0xFE && left > 0) left &= 3; N;

		case 0xE8: a = F8; NZ_(a); N;
		case 0xE6: a = RD(mX); NZ_(a); N;
		case 0xBF: a = RD(mX); x = (x + 1) & 0xFF; NZ_(a); N;
		case 0xE4: at = mDP; a = RD(at); NZ_(a);
			SPC_POLL(at, 2, 7);
			/* most of its time it waits for a timer, or for the other processor */
			if (a == 0 && at >= 0xFD && at <= 0xFF && LE16(ram + (pc & 0xFFFF)) == 0xFCF0) goto timer;
			N;
		case 0xF4: a = RD(mDPX); NZ_(a); N;
		case 0xE5: a = RD(mABS); NZ_(a); N;
		case 0xF5: a = RD(mABX); NZ_(a); N;
		case 0xF6: a = RD(mABY); NZ_(a); N;
		case 0xE7: a = RD(mIDX); NZ_(a); N;
		case 0xF7: a = RD(mIDY); NZ_(a); N;
		case 0xCD: x = F8; NZ_(x); N;
		case 0xF8: x = RD(mDP); NZ_(x); N;
		case 0xF9: x = RD(mDPY); NZ_(x); N;
		case 0xE9: x = RD(mABS); NZ_(x); N;
		case 0x8D: y = F8; NZ_(y); N;
		case 0xEB: at = mDP; y = RD(at); NZ_(y);
			SPC_POLL(at, 2, 7);
			if (y == 0 && at >= 0xFD && at <= 0xFF && LE16(ram + (pc & 0xFFFF)) == 0xFCF0) goto timer;
			N;
		case 0xFB: y = RD(mDPX); NZ_(y); N;
		case 0xEC: y = RD(mABS); NZ_(y); N;
timer:		{
			/* "read, go back if 0" takes 7 clocks: to just before the timer moves, or to the end */
			const int i = at - 0xFD, sh = i == 2 ? 4 : 7;
			I32 until = left;
			if (A.control >> i & 1)
			{
				const U32 target = A.timerTarget[i] ? A.timerTarget[i] : 256, t = NOW;
				const U32 ticks = A.timerDiv[i] < target ? target - A.timerDiv[i] : 1;
				const I32 to = (I32)((((t >> sh) + ticks) << sh) - t);
				if (to < until)
					until = to;
			}
			if (until > 8)
				left -= (until - 1) / 7 * 7;
#ifdef AG_PPC_DSP
			/* Execute the known taken BEQ if the slice has time for it.
			 * The word lookahead uses padding at $ffff, so keep the
			 * normal wrapped instruction fetch at that boundary. */
			if (left > 0 && (pc & 0xffff) != 0xffff)
			{
				pc -= 2;
				left -= 4;
			}
#endif
			N;
		}

		case 0xC6: WR(mX, a); N;
		case 0xAF: WR(mX, a); x = (x + 1) & 0xFF; N;
		case 0xC4: WR(mDP, a); N;
		case 0xD4: WR(mDPX, a); N;
		case 0xC5: WR(mABS, a); N;
		case 0xD5: WR(mABX, a); N;
		case 0xD6: WR(mABY, a); N;
		case 0xC7: WR(mIDX, a); N;
		case 0xD7: WR(mIDY, a); N;
		case 0xD8: WR(mDP, x); N;
		case 0xD9: WR(mDPY, x); N;
		case 0xC9: WR(mABS, x); N;
		case 0xCB: WR(mDP, y); N;
		case 0xDB: WR(mDPX, y); N;
		case 0xCC: WR(mABS, y); N;
		case 0x7D: a = x; NZ_(a); N;
		case 0xDD: a = y; NZ_(a); N;
		case 0x5D: x = a; NZ_(x); N;
		case 0xFD: y = a; NZ_(y); N;
		case 0x9D: x = sp; NZ_(x); N;
		case 0xBD: sp = x; N;
		case 0xFA: { const U32 s = RD(mDP); WR(mDP, s); } N;
		case 0x8F: { const U32 s = F8; WR(mDP, s); } N;

		case 0xC8: oCMP(x, F8); N;
		case 0x3E: at = mDP; oCMP(x, RD(at)); SPC_POLL(at, 2, 7); N;
		case 0x1E: oCMP(x, RD(mABS)); N;
		case 0xAD: oCMP(y, F8); N;
		case 0x7E: at = mDP; oCMP(y, RD(at)); SPC_POLL(at, 2, 7); N;
		case 0x5E: oCMP(y, RD(mABS)); N;
		case 0x3D: oINC(x); N;
		case 0x1D: oDEC(x); N;
		case 0xFC: oINC(y); N;
		case 0xDC: oDEC(y); N;

		case 0xBA: { const U32 w = RDW(mDP); a = w & 0xFF; y = w >> 8; nz = (w >> 7 & 0x100) | (w != 0); } N;
		case 0xDA: at = mDP; WRW(at, a, y); N;
		case 0x3A: case 0x1A: { U32 w; at = mDP; w = (RDW(at) + (op == 0x3A ? 1 : 0xFFFF)) & 0xFFFF; WRW(at, w, w >> 8); nz = (w >> 7 & 0x100) | (w != 0); } N;
		case 0x7A: { const U32 w = RDW(mDP), ya = y << 8 | a, r = ya + w; v_ = (~(ya ^ w) & (ya ^ r)) >> 15 & 1; h_ = (ya ^ w ^ r) >> 12 & 1; cy = r >> 16; a = r & 0xFF; y = r >> 8 & 0xFF; nz = (r >> 7 & 0x100) | ((r & 0xFFFF) != 0); } N;
		case 0x9A: { const U32 w = RDW(mDP) ^ 0xFFFF, ya = y << 8 | a, r = ya + w + 1; v_ = (~(ya ^ w) & (ya ^ r)) >> 15 & 1; h_ = (ya ^ w ^ r) >> 12 & 1; cy = r >> 16; a = r & 0xFF; y = r >> 8 & 0xFF; nz = (r >> 7 & 0x100) | ((r & 0xFFFF) != 0); } N;
		case 0x5A: { const U32 r = (y << 8 | a) - RDW(mDP); cy = r >> 31 ^ 1; nz = (r >> 7 & 0x100) | ((r & 0xFFFF) != 0); } N;
		case 0xCF: { const U32 r = y * a; a = r & 0xFF; y = r >> 8; NZ_(y); } N;
		case 0x9E:
		{
			const U32 ya = y << 8 | a;
			v_ = y >= x;
			h_ = (y & 15) >= (x & 15);
			if (y < x << 1) { a = ya / x; y = ya % x; }
			else { a = 255 - (ya - (x << 9)) / (256 - x); y = x + (ya - (x << 9)) % (256 - x); }
			a &= 0xFF; y &= 0xFF;
			NZ_(a);
		} N;
		case 0xDF: if (a > 0x99 || cy) { a = (a + 0x60) & 0xFF; cy = 1; } if ((a & 15) > 9 || h_) a = (a + 6) & 0xFF; NZ_(a); N;
		case 0xBE: if (a > 0x99 || !cy) { a = (a - 0x60) & 0xFF; cy = 0; } if ((a & 15) > 9 || !h_) a = (a - 6) & 0xFF; NZ_(a); N;
		case 0x9F: a = (a >> 4 | a << 4) & 0xFF; NZ_(a); N;

		case 0x2E: { const U32 s = RD(mDP); if (a != s) { pc += 1 + (I8)ram[pc & 0xFFFF]; left -= 2; } else pc++; } N;
		case 0xDE: { const U32 s = RD(mDPX); if (a != s) { pc += 1 + (I8)ram[pc & 0xFFFF]; left -= 2; } else pc++; } N;
#ifdef AG_PPC_DSP
		case 0x6E:
		{
			U32 s;
			at = mDP;
			s = (RD(at) - 1) & 0xFF;
			WR(at, s);
			if (s != 0)
			{
				const I8 disp = ram[pc & 0xFFFF];
				pc += 1 + disp;
				left -= 2;
				/* DBNZ dp must still issue every I/O access or self-modifying write. */
				if (disp == -3 && left >= 7 && (at & 0xFFF0) != 0xF0 && (U16)(at - pc) >= 3)
				{
					SPC_DELAY(s, 7);
					ram[at] = s;
				}
			}
			else pc++;
		} N;
		case 0xFE:
			y = (y - 1) & 0xFF;
			if (y != 0)
			{
				const I8 disp = ram[pc & 0xFFFF];
				pc += 1 + disp;
				left -= 2;
				if (disp == -2 && left >= 6)
					SPC_DELAY(y, 6);
			}
			else pc++;
			N;
#undef SPC_DELAY
#else
		case 0x6E: { U32 s; at = mDP; s = (RD(at) - 1) & 0xFF; WR(at, s); if (s != 0) { pc += 1 + (I8)ram[pc & 0xFFFF]; left -= 2; } else pc++; } N;
		case 0xFE: y = (y - 1) & 0xFF; if (y != 0) { pc += 1 + (I8)ram[pc & 0xFFFF]; left -= 2; } else pc++; N;
#endif
		case 0x5F: pc = LEAT(pc); N;
		case 0x1F: { const U32 t = (LEAT(pc) + x) & 0xFFFF; pc = RD(t) | RD((t + 1) & 0xFFFF) << 8; } N;
		case 0x3F: { const U32 t = LEAT(pc); pc += 2; PSH(pc >> 8 & 0xFF); PSH(pc & 0xFF); pc = t; } N;
		case 0x4F: { const U32 t = 0xFF00 | F8; PSH(pc >> 8 & 0xFF); PSH(pc & 0xFF); pc = t; } N;
		case 0x0F: PSH(pc >> 8 & 0xFF); PSH(pc & 0xFF); PSH(PSW()); b_ = 1; i_ = 0; pc = LEAT(0xFFDE); N;
		case 0x6F: { const U32 l = POP; pc = l | POP << 8; } N;
		case 0x7F: { U32 f = POP; SETPSW(f); f = POP; pc = f | POP << 8; } N;
		case 0x2D: PSH(a); N;
		case 0x4D: PSH(x); N;
		case 0x6D: PSH(y); N;
		case 0x0D: PSH(PSW()); N;
		case 0xAE: a = POP; N;
		case 0xCE: x = POP; N;
		case 0xEE: y = POP; N;
		case 0x8E: { const U32 f = POP; SETPSW(f); } N;

		case 0x0E: { U32 d; at = mABS; d = RD(at); NZ_(a - d); WR(at, d | a); } N;
		case 0x4E: { U32 d; at = mABS; d = RD(at); NZ_(a - d); WR(at, d & ~a); } N;
		case 0x4A: { const U32 k = CARRYBIT; cy &= k; } N;
		case 0x6A: { const U32 k = CARRYBIT; cy &= k ^ 1; } N;
		case 0x0A: { const U32 k = CARRYBIT; cy |= k; } N;
		case 0x2A: { const U32 k = CARRYBIT; cy |= k ^ 1; } N;
		case 0x8A: { const U32 k = CARRYBIT; cy ^= k; } N;
		case 0xAA: { const U32 k = CARRYBIT; cy = k; } N;
		case 0xEA: { U32 d; at = mABS; d = RD(at & 0x1FFF); WR(at & 0x1FFF, d ^ 1 << (at >> 13)); } N;
		case 0xCA: { U32 d; at = mABS; d = RD(at & 0x1FFF); WR(at & 0x1FFF, (d & ~(1 << (at >> 13))) | cy << (at >> 13)); } N;

		case 0x00: N;
		case 0x60: cy = 0; N;
		case 0x80: cy = 1; N;
		case 0xED: cy ^= 1; N;
		case 0xE0: v_ = h_ = 0; N;
		case 0x20: dp = 0; N;
		case 0x40: dp = 0x100; N;
		case 0xA0: i_ = 1; N;
		case 0xC0: i_ = 0; N;
		case 0xEF: case 0xFF: A.stopped = 1; if (left > 0) left = 0; N;
		}
	}
	A.clock = end - left;
	spcOwed = left;
	A.a = a;
	A.x = x;
	A.y = y;
	A.sp = sp;
	A.pc = pc & 0xFFFF;
	A.psw = PSW();
}
#undef N
#undef SPC_POLL
