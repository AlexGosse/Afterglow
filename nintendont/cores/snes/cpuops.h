/* Included by cpu.c for each width. M8, X8: the accumulator and the index registers have 8 bits. EMU: like a 6502. */
#if M8
#define AMASK	0xFF
#define ASIGN	0x80
#else
#define AMASK	0xFFFF
#define ASIGN	0x8000
#endif
#if X8
#define XMASK	0xFF
#define XSIGN	0x80
#else
#define XMASK	0xFFFF
#define XSIGN	0x8000
#endif

#define OUT()	(c->left = left)
#define IN()	(left = c->left)
#define COUNT(n) (left -= (n))
#define IDLE	COUNT(6)

/* memory */
#define PAGE(at) ((at) >> 13)
#define RD8(v, at) do { const U32 _a = (at); const U8 *_p = rd[PAGE(_a)]; if (LIKELY(_p != NULL)) { COUNT(cost[PAGE(_a)]); (v) = _p[_a & 0x1FFF]; } \
	else { OUT(); (v) = c->rdSlow(_a); IN(); } } while (0)
#define RD16(v, at) do { const U32 _b = (at); const U8 *_q = rd[PAGE(_b)]; if (LIKELY(_q != NULL && (_b & 0x1FFF) != 0x1FFF)) { COUNT(cost[PAGE(_b)] * 2); (v) = LE16(_q + (_b & 0x1FFF)); } \
	else { U32 _l, _h; RD8(_l, _b); RD8(_h, (_b + 1) & 0xFFFFFF); (v) = _l | _h << 8; } } while (0)
#define WR8(at, v) do { const U32 _a = (at); U8 *_p = wr[PAGE(_a)]; if (LIKELY(_p != NULL)) { COUNT(cost[PAGE(_a)]); _p[_a & 0x1FFF] = (v); } \
	else { OUT(); c->wrSlow(_a, (v) & 0xFF); IN(); } } while (0)
#define WR16(at, v) do { const U32 _b = (at); U8 *_q = wr[PAGE(_b)]; if (LIKELY(_q != NULL && (_b & 0x1FFF) != 0x1FFF)) { COUNT(cost[PAGE(_b)] * 2); PUT16(_q + (_b & 0x1FFF), (U16)(v)); } \
	else { WR8(_b, (v)); WR8((_b + 1) & 0xFFFFFF, (v) >> 8); } } while (0)
/* in bank 0, mostly in its first 8 KB; there the end of the bank leads back to its beginning */
#define RD8Z(v, at) do { const U32 _z = (at); if (LIKELY(_z < lowSize)) { COUNT(8); (v) = low[_z]; } else RD8(v, _z); } while (0)
#define RD16Z(v, at) do { const U32 _zz = (at); if (LIKELY(_zz + 1 < lowSize)) { COUNT(16); (v) = LE16(low + _zz); } \
	else { U32 _m, _n; RD8Z(_m, _zz); RD8Z(_n, (_zz + 1) & 0xFFFF); (v) = _m | _n << 8; } } while (0)
#define WR8Z(at, v) do { const U32 _z = (at); if (LIKELY(_z < lowSize)) { COUNT(8); low[_z] = (v); } else WR8(_z, v); } while (0)
#define WR16Z(at, v) do { const U32 _zz = (at); if (LIKELY(_zz + 1 < lowSize)) { COUNT(16); PUT16(low + _zz, (U16)(v)); } \
	else { WR8Z(_zz, v); WR8Z((_zz + 1) & 0xFFFF, (v) >> 8); } } while (0)

/* the program */
#define PC	((U32)(p - base) & 0xFFFF)
#define JUMP(to) do { const U32 _t = (to) & 0xFFFF, _g = PAGE(k | _t); const U8 *_r = rd[_g]; \
	if (UNLIKELY(_r == NULL)) { OUT(); _r = codeCopy(c, k | _t); IN(); } base = _r - (_t & 0xE000); p = base + _t; fs = cost[_g]; } while (0)

/* the stack */
#if defined(PPC_STACK) && EMU
/* In emulation mode keep page one and replace only its offset. */
#define SPSTEP(delta) do { U32 _tmp; \
	__asm__("addi %0,%1,%2\n\trlwimi %1,%0,0,24,31" \
		: "=&r"(_tmp), "+b"(s) : "i"(delta)); } while (0)
#define SPDEC SPSTEP(-1)
#define SPINC SPSTEP(1)
/* JSL may already have crossed below page one with its bank push. */
#define STACK_DROP_WORD() do { STEP_REG(s, -2, 1); s |= 0x100; } while (0)
#elif EMU
#define SPDEC	(s = 0x100 | ((s - 1) & 0xFF))
#define SPINC	(s = 0x100 | ((s + 1) & 0xFF))
#else
#define SPDEC	(s = (s - 1) & 0xFFFF)
#define SPINC	(s = (s + 1) & 0xFFFF)
#define STACK_DROP_WORD() STEP_REG(s, -2, 0)
#endif
#ifdef PPC_STACK
#define PUSH8(v) do { if (LIKELY(s < lowSize)) { COUNT(8); \
	__asm__ volatile("stbx %0,%1,%2" : : "r"((U32)(v)), "b"(low), "r"(s) : "memory"); \
	} else WR8(s, v); SPDEC; } while (0)
#define PULL8(v) do { SPINC; if (LIKELY(s < lowSize)) { COUNT(8); \
	__asm__("lbzx %0,%1,%2" : "=r"(v) : "b"(low), "r"(s) : "memory"); \
	} else RD8(v, s); } while (0)
#else
#define PUSH8(v)  do { WR8Z(s, v); SPDEC; } while (0)
#define PULL8(v)  do { SPINC; RD8Z(v, s); } while (0)
#endif
#if defined(PPC_STACK) && EMU
#define PUSH16(v) do { const U32 _w = (v); \
	if (LIKELY(s < lowSize && s != 0x100)) { COUNT(16); stackWrite(low + s, _w); SPSTEP(-2); } \
	else { PUSH8(_w >> 8); PUSH8(_w); } } while (0)
#define PULL16(v) do { if (LIKELY(s + 2 < lowSize && s < 0x1FE)) { \
	COUNT(16); (v) = stackRead(low + s + 1); s += 2; } \
	else { U32 _u, _w; PULL8(_u); PULL8(_w); (v) = _u | _w << 8; } } while (0)
#elif EMU
#define PUSH16(v) do { const U32 _w = (v); PUSH8(_w >> 8); PUSH8(_w); } while (0)
#define PULL16(v) do { U32 _u, _w; PULL8(_u); PULL8(_w); (v) = _u | _w << 8; } while (0)
#else
#define PUSH16(v) do { const U32 _w = (v); SPDEC; WR16Z(s, _w); SPDEC; } while (0)
#define PULL16(v) do { SPINC; RD16Z(v, s); SPINC; } while (0)
#endif
/* these don't stay in the first page even like a 6502 */
#ifdef PPC_STACK
#define PUSHN16(v) do { const U32 _w = (v); \
	if (LIKELY(s && s < lowSize)) { COUNT(16); stackWrite(low + s, _w); STACK_DROP_WORD(); } \
	else { WR8Z(s, _w >> 8); STEP_REG(s, -1, 0); WR8Z(s, _w); STEP_REG(s, -1, 0); \
		if (EMU) s = 0x100 | (s & 0xFF); } } while (0)
#else
#define PUSHN16(v) do { const U32 _w = (v); WR8Z(s, _w >> 8); s = (s - 1) & 0xFFFF; WR8Z(s, _w); s = (s - 1) & 0xFFFF; if (EMU) s = 0x100 | (s & 0xFF); } while (0)
#endif

/* flags: zv is zero when Z is set, nv has N in its bit 15 (or 7 of the upper byte), cf is 0 or 1 */
#define NZ8(v)	(zv = (v) & 0xFF, nv = zv << 8)
#define NZ16(v)	(zv = nv = (v) & 0xFFFF)
#if M8
#define NZA NZ8
#define RDA RD8
#define WRA WR8
#define RDAZ RD8Z
#define WRAZ WR8Z
#define IMMA(v) do { (v) = *p++; COUNT(fs * 2); } while (0)
#else
#define NZA NZ16
#define RDA RD16
#define WRA WR16
#define RDAZ RD16Z
#define WRAZ WR16Z
#define IMMA(v) do { (v) = LE16(p); p += 2; COUNT(fs * 3); } while (0)
#endif
#if X8
#define NZX NZ8
#define RDX RD8
#define WRX WR8
#define RDXZ RD8Z
#define WRXZ WR8Z
#define IMMX(v) do { (v) = *p++; COUNT(fs * 2); } while (0)
#else
#define NZX NZ16
#define RDX RD16
#define WRX WR16
#define RDXZ RD16Z
#define WRXZ WR16Z
#define IMMX(v) do { (v) = LE16(p); p += 2; COUNT(fs * 3); } while (0)
#endif

#define FLAGS() (cf | (zv == 0 ? F_Z : 0) | (rest & (F_I | F_D | F_V)) | (M8 ? F_M : 0) | (X8 ? F_X : 0) | (nv >> 8 & 0x80))
/* in: at the start and whenever the flags come from memory */
#define SAVE() do { OUT(); r->a = M8 ? b | a : a; r->x = x; r->y = y; r->s = s; r->d = d; r->db = db; r->k = k; r->pc = PC; r->p = FLAGS(); } while (0)
#define NEWFLAGS(f) do { const U32 _f = (f); SAVE(); setFlags(c, _f); return; } while (0)

/* where the operand is. W: it is written, which always takes the extra cycle */
#define DP()	(COUNT(fs * 2), dl ? IDLE : 0, ea = (d + *p++) & 0xFFFF)
#if EMU
#define DPI(i)	(COUNT(fs * 2 + 6), dl ? IDLE : 0, ea = dl ? (d + *p + (i)) & 0xFFFF : d | ((*p + (i)) & 0xFF), p++)
#define RDPTR(v, at) do { const U32 _y = (at); U32 _u, _w; RD8Z(_u, _y); RD8Z(_w, dl ? (_y + 1) & 0xFFFF : (_y & 0xFF00) | ((_y + 1) & 0xFF)); (v) = _u | _w << 8; } while (0)
#else
#define DPI(i)	(COUNT(fs * 2 + 6), dl ? IDLE : 0, ea = (d + *p + (i)) & 0xFFFF, p++)
#define RDPTR	RD16Z
#endif
#define ABS()	(COUNT(fs * 3), ea = db + LE16(p), p += 2)
#define ABI(i, W) do { const U32 _o = LE16(p); p += 2; COUNT(fs * 3); if (W || !X8 || ((_o & 0xFF) + (i)) > 0xFF) IDLE; ea = (db + _o + (i)) & 0xFFFFFF; } while (0)
#define LNG(i)	(COUNT(fs * 4), ea = (LE16(p) + ((U32)p[2] << 16) + (i)) & 0xFFFFFF, p += 3)
#define IDP()	do { U32 _o; DP(); RDPTR(_o, ea); ea = db + _o; } while (0)
#define IDX()	do { U32 _o; DPI(x); RDPTR(_o, ea); ea = db + _o; } while (0)
#define IDY(W)	do { U32 _o; DP(); RDPTR(_o, ea); if (W || !X8 || ((_o & 0xFF) + y) > 0xFF) IDLE; ea = (db + _o + y) & 0xFFFFFF; } while (0)
#define ILP(i)	do { U32 _o, _k; DP(); RD16Z(_o, ea); RD8Z(_k, (ea + 2) & 0xFFFF); ea = (_o + (_k << 16) + (i)) & 0xFFFFFF; } while (0)
#define SR()	(COUNT(fs * 2 + 6), ea = (s + *p++) & 0xFFFF)
#define ISY()	do { U32 _o; SR(); RD16Z(_o, ea); IDLE; ea = (db + _o + y) & 0xFFFFFF; } while (0)

/* what is done with it */
#ifdef PPC_LOGIC
/* Reads and immediates already have accumulator width. The same value
 * supplies Z directly and the high bit goes to bit 15 of the lazy N. */
#define LOGIC_NZ() do { zv = a; nv = M8 ? a << 8 : a; } while (0)
#define LOGIC(op, v) do { __asm__(op " %0,%0,%1" : "+r"(a) : "r"(v)); LOGIC_NZ(); } while (0)
#define ORA(v) LOGIC("or", v)
#define AND(v) LOGIC("and", v)
#define EOR(v) LOGIC("xor", v)
#define LDA(v) do { a = (v); LOGIC_NZ(); } while (0)
#else
#define ORA(v)	(a |= (v), NZA(a))
#define AND(v)	(a &= (v), NZA(a))
#define EOR(v)	(a ^= (v), NZA(a))
#define LDA(v)	(a = (v), NZA(a))
#endif
#define SETV(yes) (rest = (rest & ~F_V) | ((yes) ? F_V : 0))
#ifdef PPC_DECIMAL
#define BINARY_V(v, sum) __asm__("rlwimi %0,%1,%2,25,25" : "+r"(rest) \
	: "r"(~(a ^ (v)) & (a ^ (sum))), "i"(M8 ? 31 : 23))
#define DECIMAL(v, sub) do { const U32 _packed = ag_snes_decimal(a, v, cf | (sub) | (M8 << 1)); \
	a = _packed & AMASK; cf = (_packed >> 16) & 1; rest = (rest & ~F_V) | ((_packed >> 16) & F_V); } while (0)
#else
#define BINARY_V(v, sum) (rest = (rest & ~F_V) | ((~(a ^ (v)) & (a ^ (sum)) & ASIGN) >> (M8 ? 1 : 9)))
#define DECIMAL(v, sub) do { U32 _cv = cf | (rest & F_V) | (sub); a = decimal(a, v, &_cv, M8); \
	cf = _cv & 1; rest = (rest & ~F_V) | (_cv & F_V); } while (0)
#endif
#define ADC(v)	do { const U32 _v = (v); if (UNLIKELY(rest & F_D)) DECIMAL(_v, 0); \
	else { const U32 _r = a + _v + cf; BINARY_V(_v, _r); cf = _r >> (M8 ? 8 : 16); a = _r & AMASK; } NZA(a); } while (0)
#define SBC(v)	do { const U32 _v = (v) ^ AMASK; if (UNLIKELY(rest & F_D)) DECIMAL(_v, 0x100); \
	else { const U32 _r = a + _v + cf; BINARY_V(_v, _r); cf = _r >> (M8 ? 8 : 16); a = _r & AMASK; } NZA(a); } while (0)
#ifdef PPC_COMPARE
/* Both operands fit the selected width. Their difference can only be
 * zero at equality, so the lazy Z flag needs no width mask. Keep the
 * unsigned no-borrow bit from subfc and place N at bit 15. */
#define COMPARE(reg, val, narrow) do { \
	__asm__("subfc %0,%2,%3\n\tli %1,0\n\taddze %1,%1" \
		: "=r"(zv), "=r"(cf) : "r"(val), "r"(reg) : "xer"); \
	nv = (narrow) ? zv << 8 : zv; \
} while (0)
#define CMP(v) COMPARE(a, v, M8)
#define CPX(v) COMPARE(x, v, X8)
#define CPY(v) COMPARE(y, v, X8)
#define BITV(v) do { \
	__asm__("rlwimi %0,%2,%4,25,25\n\tand %1,%2,%3" \
		: "+&r"(rest), "=r"(zv) : "r"(v), "r"(a), "i"(M8 ? 0 : 24)); \
	nv = M8 ? (v) << 8 : (v); \
} while (0)
#else
#define CMP(v)	do { const U32 _r = a - (v); cf = _r >> 31 ^ 1; NZA(_r); } while (0)
#define CPX(v)	do { const U32 _r = x - (v); cf = _r >> 31 ^ 1; NZX(_r); } while (0)
#define CPY(v)	do { const U32 _r = y - (v); cf = _r >> 31 ^ 1; NZX(_r); } while (0)
#define BITV(v)	do { const U32 _v = (v); zv = a & _v; nv = M8 ? _v << 8 : _v; rest = (rest & ~F_V) | ((_v >> (M8 ? 0 : 8)) & F_V); } while (0)
#endif
#ifdef PPC_SHIFT
/* Keep the outgoing carry separate from the width-limited result. For
 * ROL insert bits 1..width-1 directly above the incoming carry bit. */
#define SHIFT_ASL(v) __asm__("rlwinm %0,%2,%3,31,31\n\trlwinm %1,%2,1,%4,30" \
	: "=&r"(cf), "=r"(v) : "r"(v), "i"(M8 ? 25 : 17), "i"(M8 ? 24 : 16))
#define SHIFT_LSR(v) __asm__("clrlwi %0,%2,31\n\tsrwi %1,%2,1" \
	: "=&r"(cf), "=r"(v) : "r"(v))
#define SHIFT_ROL(v) do { U32 _new = cf; \
	__asm__("rlwimi %0,%2,1,%3,30\n\trlwinm %1,%2,%4,31,31" \
	: "+&r"(_new), "=r"(cf) : "r"(v), "i"(M8 ? 24 : 16), "i"(M8 ? 25 : 17)); \
	(v) = _new; } while (0)
#define SHIFT_ROR(v) __asm__("rlwimi %0,%1,%2,%3,%3\n\tclrlwi %1,%0,31\n\tsrwi %0,%0,1" \
	: "+&r"(v), "+r"(cf) : "i"(M8 ? 8 : 16), "i"(M8 ? 23 : 15))
#define ASL(v) do { SHIFT_ASL(v); NZA(v); } while (0)
#define LSR(v) do { SHIFT_LSR(v); NZA(v); } while (0)
#define ROL(v) do { SHIFT_ROL(v); NZA(v); } while (0)
#define ROR(v) do { SHIFT_ROR(v); NZA(v); } while (0)
/* Avoid indirect dispatch on consecutive accumulator shifts. Stop
 * before fetching across an event boundary. */
#define SHIFT_A(n, F) OP(n) COUNT(fs + 6); SHIFT_##F(a); \
	if (UNLIKELY(left <= 0)) { NZA(a); goto over; } \
	v = *p++; if (v == 0x##n) goto L##n; goto shifted;
#else
#define ASL(v)	(cf = (v) >> (M8 ? 7 : 15) & 1, v = ((v) << 1) & AMASK, NZA(v))
#define LSR(v)	(cf = (v) & 1, v = (v) >> 1, NZA(v))
#define ROL(v)	do { const U32 _o = (v) << 1 | cf; cf = _o >> (M8 ? 8 : 16); v = _o & AMASK; NZA(v); } while (0)
#define ROR(v)	do { const U32 _o = (v) | cf << (M8 ? 8 : 16); cf = _o & 1; v = _o >> 1; NZA(v); } while (0)
#define SHIFT_A(n, F) OP(n) COUNT(fs + 6); F(a); NEXT;
#endif
#define INCM(v)	do { STEP_REG(v, 1, M8); NZA(v); } while (0)
#define DECM(v)	do { STEP_REG(v, -1, M8); NZA(v); } while (0)
#ifdef PPC_COMPARE
/* Test the original value before changing the selected bits in memory. */
#define TSB(v) __asm__("and %0,%1,%2\n\tor %1,%1,%2" : "=&r"(zv), "+r"(v) : "r"(a))
#define TRB(v) __asm__("and %0,%1,%2\n\tandc %1,%1,%2" : "=&r"(zv), "+r"(v) : "r"(a))
#else
#define TSB(v)	(zv = (v) & a, v |= a)
#define TRB(v)	(zv = (v) & a, v &= ~a & AMASK)
#endif

#define OP(n)	L##n:
#define NEXT	do { if (UNLIKELY(left <= 0)) goto over; goto *tab[*p++]; } while (0)
#ifdef PPC_LOGIC
/* Shorten common load/store, load/mask and store/increment dispatch. Reuse the
 * original handlers so mapped accesses and cycle charging stay ordered. */
#define LOAD_NEXT(n, target) do { \
	if (0x##n != 0xA5 && 0x##n != 0xAD && 0x##n != 0xA9 && 0x##n != 0x9D) NEXT; \
	if (UNLIKELY(left <= 0)) goto over; \
	v = *p++; if (v == 0x##target) goto L##target; goto *tab[v]; \
} while (0)
#else
#define LOAD_NEXT(n, target) NEXT
#endif
/* p is behind the instruction's first byte in all of these */
#define ALU(F, dx, sr, dp, dl_, im, ab, lo, iy, id, sy, dx2, ly, ay, ax, lx) \
	OP(dx) IDX(); RDA(v, ea); F(v); NEXT; \
	OP(sr) SR(); RDAZ(v, ea); F(v); NEXT; \
	OP(dp) DP(); RDAZ(v, ea); F(v); LOAD_NEXT(dp, 85); \
	OP(dl_) ILP(0); RDA(v, ea); F(v); NEXT; \
	OP(im) IMMA(v); F(v); LOAD_NEXT(im, 29); \
	OP(ab) ABS(); RDA(v, ea); F(v); LOAD_NEXT(ab, 8D); \
	OP(lo) LNG(0); RDA(v, ea); F(v); NEXT; \
	OP(iy) IDY(0); RDA(v, ea); F(v); NEXT; \
	OP(id) IDP(); RDA(v, ea); F(v); NEXT; \
	OP(sy) ISY(); RDA(v, ea); F(v); NEXT; \
	OP(dx2) DPI(x); RDAZ(v, ea); F(v); NEXT; \
	OP(ly) ILP(y); RDA(v, ea); F(v); NEXT; \
	OP(ay) ABI(y, 0); RDA(v, ea); F(v); NEXT; \
	OP(ax) ABI(x, 0); RDA(v, ea); F(v); NEXT; \
	OP(lx) LNG(x); RDA(v, ea); F(v); NEXT;
#if M8
#define RMWW(at, v) WR8(at, v)
#define RMWWZ(at, v) WR8Z(at, v)
#else	/* the upper byte goes first */
#define RMWW(at, v) do { const U32 _e = (at); if (LIKELY(wr[PAGE(_e)] != NULL)) WR16(_e, v); else { WR8((_e + 1) & 0xFFFFFF, (v) >> 8); WR8(_e, v); } } while (0)
#define RMWWZ(at, v) WR16Z(at, v)
#endif
#define RMW(F, dp, ab, dx, ax) \
	OP(dp) DP(); RDAZ(v, ea); IDLE; F(v); RMWWZ(ea, v); NEXT; \
	OP(ab) ABS(); RDA(v, ea); IDLE; F(v); RMWW(ea, v); NEXT; \
	OP(dx) DPI(x); RDAZ(v, ea); IDLE; F(v); RMWWZ(ea, v); NEXT; \
	OP(ax) ABI(x, 1); RDA(v, ea); IDLE; F(v); RMWW(ea, v); NEXT;
#ifdef PPC_INDEX_LOOP
/* Decode a taken branch once. Keep the post-operand address for the
 * poll recognizer and the 6502 page-crossing clock. */
#define RELATIVE(off, end) do { \
	const U8 *_target; \
	__asm__("lbz %0,0(%3)\n\taddi %1,%3,1\n\textsb %0,%0\n\tadd %2,%1,%0" \
		: "=&r"(off), "=&r"(end), "=r"(_target) : "b"(p), "m"(*p)); \
	if (EMU && ((((U32)((end) - base) + (off)) ^ (U32)((end) - base)) & 0xFF00)) IDLE; \
	p = _target; \
} while (0)
/* Word-stride loops commonly step an index twice, then compare it.
 * Charge each instruction separately before peeking at the next one.
 * The PPC step masks at the selected width and the ordinary CPX/CPY
 * handler computes flags even if the event falls before the branch. */
#define INDEX_STEP(op, reg, delta, cmp, check) do { \
	COUNT(fs + 6); \
	if (left > 0 && *p == (op)) { \
		p++; COUNT(fs + 6); STEP_REG(reg, 2 * (delta), X8); \
	} else STEP_REG(reg, delta, X8); \
	if (left > 0 && *p == (cmp)) { \
		p++; IMMX(v); check(v); \
		if (left <= 0) goto over; \
		v = *p++; if (v == 0xD0) goto LD0; goto *tab[v]; \
	} \
	NZX(reg); NEXT; \
} while (0)
/* Dispatch BNE back to LDA abs,X directly, including the iteration
 * following a batch. Only test the copy pattern on that opcode. */
#define INDEX_LOOP(n) do { \
	if (0x##n == 0xD0 && !X8 && left > 0 && *p == 0xbd) { \
		if ((U32)(_o + (M8 ? 14 : 16)) <= (M8 ? 2 : 3) && \
		    left >= 300 && (PC & 8191) <= 8192 + _o) { \
			const U64 _run = indexedCopy(c, p, db, x, fs, M8 ? 1 : 2, -_o, left); \
			if (_run) { \
				COUNT((U32)(_run >> 32)); x = (U32)_run >> 16; a = (U32)_run & AMASK; \
				CPX((U32)LE16(p - _o - 4)); if (left <= 0) goto over; \
			} \
		} \
		p++; goto LBD; \
	} \
	if ((0x##n == 0xD0 || 0x##n == 0x10 || 0x##n == 0x30) && _o == -3 && left > 0) { \
		const U32 _op = *p; \
		const bool _acc = _op == 0x1A || _op == 0x3A; \
		if (_acc || _op == 0xCA || _op == 0x88 || _op == 0xE8 || _op == 0xC8) { \
			const bool _x = _op == 0xCA || _op == 0xE8, _dec = _op == 0xCA || _op == 0x88 || _op == 0x3A; \
			const U32 _v = _acc ? a : _x ? x : y, _mask = _acc ? AMASK : XMASK; \
			const U32 _limit = counterLimit(_v, _mask, _dec, 0x##n); \
			const I32 _branch = fs * 2 + 6 + (EMU && ((PC & 255) >= 253) ? 6 : 0); \
			const U32 _loops = indexLoops(_limit, &left, fs + 6 + _branch); \
			const U32 _result = (_v + (_dec ? -_loops : _loops)) & _mask; \
			if (_acc) { a = _result; NZA(a); } \
			else { if (_x) x = _result; else y = _result; NZX(_result); } \
			if (left <= -_branch) { left += _branch; p++; } \
			else if (_loops == _limit) { left += _branch - fs * 2; p += 3; } \
			NEXT; \
		} \
	} \
} while (0)
#else
#define RELATIVE(off, end) do { \
	(off) = (I8)*p++; (end) = p; \
	if (EMU && (((PC + (off)) ^ PC) & 0xFF00)) IDLE; p += (off); \
} while (0)
#define INDEX_STEP(op, reg, delta, cmp, check) do { COUNT(fs + 6); STEP_REG(reg, delta, X8); NZX(reg); NEXT; } while (0)
#define INDEX_LOOP(n) ((void)0)
#endif
#define BRANCH(n, yes) OP(n) COUNT(fs * 2); if (yes) { I32 _o; const U8 *_e; IDLE; RELATIVE(_o, _e); \
	INDEX_LOOP(n); \
	if (_o < 0 && _o >= -14 && idleFirst(*p)) { U32 _n; OUT(); _n = idleLoop(c, p, _e, d, db, fs, M8, X8); SKIP(_n); } } else p++; NEXT;
#define SKIP(n) do { const U32 _c = (n) & 0xFFFF; if (_c != 0 && left > 0) { I32 _l = left; if ((n) >> 31) _l -= c->at - 1096; if (_l > 0) left -= ((U32)(_l + _c - 1) / _c) * _c; } } while (0)

static void NAME(Cpu *const c)
{
#define A16(n) &&L##n##0, &&L##n##1, &&L##n##2, &&L##n##3, &&L##n##4, &&L##n##5, &&L##n##6, &&L##n##7, &&L##n##8, &&L##n##9, &&L##n##A, &&L##n##B, &&L##n##C, &&L##n##D, &&L##n##E, &&L##n##F
	static const void *const tab[256] = { A16(0), A16(1), A16(2), A16(3), A16(4), A16(5), A16(6), A16(7), A16(8), A16(9), A16(A), A16(B), A16(C), A16(D), A16(E), A16(F) };
	Regs *const r = &c->r;
	U8 *const *const rd = c->rd, *const *const wr = c->wr;
	const U8 *const cost = c->cost;
	U8 *const low = c->low;
	const U32 lowSize = c->lowSize;
	I32 left = c->left;
	U32 a = r->a & AMASK, x = r->x, y = r->y, s = r->s, d = r->d, db = r->db, k = r->k;
	U32 b = r->a & 0xFF00;	/* the hidden half of the accumulator */
	U32 cf = r->p & 1, zv = ~r->p & F_Z, nv = (r->p & F_N) << 8, rest = r->p;
	bool dl = d & 0xFF;
	U32 v, ea, fs;
	const U8 *p, *base;
	(void)b; (void)v;
	JUMP(r->pc);
	NEXT;

	ALU(ORA, 01, 03, 05, 07, 09, 0D, 0F, 11, 12, 13, 15, 17, 19, 1D, 1F)
	ALU(AND, 21, 23, 25, 27, 29, 2D, 2F, 31, 32, 33, 35, 37, 39, 3D, 3F)
	ALU(EOR, 41, 43, 45, 47, 49, 4D, 4F, 51, 52, 53, 55, 57, 59, 5D, 5F)
	ALU(ADC, 61, 63, 65, 67, 69, 6D, 6F, 71, 72, 73, 75, 77, 79, 7D, 7F)
	ALU(LDA, A1, A3, A5, A7, A9, AD, AF, B1, B2, B3, B5, B7, B9, BD, BF)
	ALU(CMP, C1, C3, C5, C7, C9, CD, CF, D1, D2, D3, D5, D7, D9, DD, DF)
	ALU(SBC, E1, E3, E5, E7, E9, ED, EF, F1, F2, F3, F5, F7, F9, FD, FF)
	OP(81) IDX(); WRA(ea, a); NEXT;
	OP(83) SR(); WRAZ(ea, a); NEXT;
	OP(85) DP(); WRAZ(ea, a); NEXT;
	OP(87) ILP(0); WRA(ea, a); NEXT;
	OP(8D) ABS(); WRA(ea, a); NEXT;
	OP(8F) LNG(0); WRA(ea, a); NEXT;
	OP(91) IDY(1); WRA(ea, a); NEXT;
	OP(92) IDP(); WRA(ea, a); NEXT;
	OP(93) ISY(); WRA(ea, a); NEXT;
	OP(95) DPI(x); WRAZ(ea, a); NEXT;
	OP(97) ILP(y); WRA(ea, a); NEXT;
	OP(99) ABI(y, 1); WRA(ea, a); NEXT;
	OP(9D) ABI(x, 1); WRA(ea, a); LOAD_NEXT(9D, E8);
	OP(9F) LNG(x); WRA(ea, a); NEXT;

	RMW(ASL, 06, 0E, 16, 1E)
	RMW(ROL, 26, 2E, 36, 3E)
	RMW(LSR, 46, 4E, 56, 5E)
	RMW(ROR, 66, 6E, 76, 7E)
	RMW(DECM, C6, CE, D6, DE)
	RMW(INCM, E6, EE, F6, FE)
	OP(04) DP(); RDAZ(v, ea); IDLE; TSB(v); RMWWZ(ea, v); NEXT;
	OP(0C) ABS(); RDA(v, ea); IDLE; TSB(v); RMWW(ea, v); NEXT;
	OP(14) DP(); RDAZ(v, ea); IDLE; TRB(v); RMWWZ(ea, v); NEXT;
	OP(1C) ABS(); RDA(v, ea); IDLE; TRB(v); RMWW(ea, v); NEXT;
	SHIFT_A(0A, ASL)
	SHIFT_A(2A, ROL)
	SHIFT_A(4A, LSR)
	SHIFT_A(6A, ROR)
#ifdef PPC_SHIFT
shifted:
	if (v == 0x0a) goto L0A;
	if (v == 0x4a) goto L4A;
	if (v == 0x2a) goto L2A;
	if (v == 0x6a) goto L6A;
	NZA(a);
	goto *tab[v];
#endif
	OP(1A) COUNT(fs + 6); INCM(a); NEXT;
	OP(3A) COUNT(fs + 6); DECM(a); NEXT;

	OP(24) DP(); RDAZ(v, ea); BITV(v); NEXT;
	OP(2C) ABS(); RDA(v, ea); BITV(v); NEXT;
	OP(34) DPI(x); RDAZ(v, ea); BITV(v); NEXT;
	OP(3C) ABI(x, 0); RDA(v, ea); BITV(v); NEXT;
	OP(89) IMMA(v); zv = a & v; NEXT;

	OP(64) DP(); WRAZ(ea, 0); NEXT;
	OP(74) DPI(x); WRAZ(ea, 0); NEXT;
	OP(9C) ABS(); WRA(ea, 0); NEXT;
	OP(9E) ABI(x, 1); WRA(ea, 0); NEXT;

	OP(A2) IMMX(x); NZX(x); NEXT;
	OP(A6) DP(); RDXZ(x, ea); NZX(x); NEXT;
	OP(AE) ABS(); RDX(x, ea); NZX(x); NEXT;
	OP(B6) DPI(y); RDXZ(x, ea); NZX(x); NEXT;
	OP(BE) ABI(y, 0); RDX(x, ea); NZX(x); NEXT;
	OP(A0) IMMX(y); NZX(y); NEXT;
	OP(A4) DP(); RDXZ(y, ea); NZX(y); NEXT;
	OP(AC) ABS(); RDX(y, ea); NZX(y); NEXT;
	OP(B4) DPI(x); RDXZ(y, ea); NZX(y); NEXT;
	OP(BC) ABI(x, 0); RDX(y, ea); NZX(y); NEXT;
	OP(86) DP(); WRXZ(ea, x); NEXT;
	OP(8E) ABS(); WRX(ea, x); NEXT;
	OP(96) DPI(y); WRXZ(ea, x); NEXT;
	OP(84) DP(); WRXZ(ea, y); NEXT;
	OP(8C) ABS(); WRX(ea, y); NEXT;
	OP(94) DPI(x); WRXZ(ea, y); NEXT;
	OP(E0) IMMX(v); CPX(v); NEXT;
	OP(E4) DP(); RDXZ(v, ea); CPX(v); NEXT;
	OP(EC) ABS(); RDX(v, ea); CPX(v); NEXT;
	OP(C0) IMMX(v); CPY(v); NEXT;
	OP(C4) DP(); RDXZ(v, ea); CPY(v); NEXT;
	OP(CC) ABS(); RDX(v, ea); CPY(v); NEXT;

	OP(E8) INDEX_STEP(0xe8, x, 1, 0xe0, CPX);
	OP(CA) INDEX_STEP(0xca, x, -1, 0xe0, CPX);
	OP(C8) INDEX_STEP(0xc8, y, 1, 0xc0, CPY);
	OP(88) INDEX_STEP(0x88, y, -1, 0xc0, CPY);
	OP(AA) COUNT(fs + 6); x = (M8 ? b | a : a) & XMASK; NZX(x); NEXT;
	OP(A8) COUNT(fs + 6); y = (M8 ? b | a : a) & XMASK; NZX(y); NEXT;
	OP(8A) COUNT(fs + 6); a = x & AMASK; NZA(a); NEXT;
	OP(98) COUNT(fs + 6); a = y & AMASK; NZA(a); NEXT;
	OP(9B) COUNT(fs + 6); y = x; NZX(y); NEXT;
	OP(BB) COUNT(fs + 6); x = y; NZX(x); NEXT;
	OP(BA) COUNT(fs + 6); x = s & XMASK; NZX(x); NEXT;
	OP(9A) COUNT(fs + 6); s = EMU ? 0x100 | (x & 0xFF) : x; NEXT;
	OP(1B) COUNT(fs + 6); s = EMU ? 0x100 | (a & 0xFF) : (M8 ? b | a : a); NEXT;
	OP(3B) COUNT(fs + 6); NZ16(s); a = s & AMASK; b = s & 0xFF00; NEXT;
	OP(5B) COUNT(fs + 6); d = M8 ? b | a : a; dl = d & 0xFF; NZ16(d); NEXT;
	OP(7B) COUNT(fs + 6); NZ16(d); a = d & AMASK; b = d & 0xFF00; NEXT;
	OP(EB) COUNT(fs + 12); if (M8) { v = a; a = b >> 8; b = v << 8; } else a = (a >> 8 | a << 8) & 0xFFFF; NZ8(a); NEXT;

	OP(18) COUNT(fs + 6); cf = 0; NEXT;
	OP(38) COUNT(fs + 6); cf = 1; NEXT;
	OP(D8) COUNT(fs + 6); rest &= ~F_D; NEXT;
	OP(F8) COUNT(fs + 6); rest |= F_D; NEXT;
	OP(B8) COUNT(fs + 6); rest &= ~F_V; NEXT;
	OP(58) COUNT(fs + 6); rest &= ~F_I; if (UNLIKELY(c->irq)) goto leave; NEXT;
	OP(78) COUNT(fs + 6); rest |= F_I; NEXT;
	OP(EA) COUNT(fs + 6); NEXT;
	OP(42) COUNT(fs * 2); p++; NEXT;
	OP(C2) COUNT(fs * 2 + 6); v = *p++; v = FLAGS() & ~v; goto flags;
	OP(E2) COUNT(fs * 2 + 6); v = *p++; v = FLAGS() | v; goto flags;
	OP(28) COUNT(fs + 12); PULL8(v); goto flags;
	OP(FB) COUNT(fs + 6); v = cf; cf = EMU; SAVE(); r->e = v; setFlags(c, r->p); return;
flags:	/* most of the time the widths stay */
	if (EMU || (v & (F_M | F_X)) == ((M8 ? F_M : 0) | (X8 ? F_X : 0)))
	{
		cf = v & 1;
		zv = ~v & F_Z;
		nv = (v & F_N) << 8;
		rest = v;
		if (UNLIKELY(c->irq && !(v & F_I)))
			goto leave;
		NEXT;
	}
	NEWFLAGS(v);

	OP(08) COUNT(fs + 6); v = FLAGS(); if (EMU) v |= 0x30; PUSH8(v); NEXT;
	OP(48) COUNT(fs + 6); if (M8) PUSH8(a); else PUSH16(a); NEXT;
	OP(DA) COUNT(fs + 6); if (X8) PUSH8(x); else PUSH16(x); NEXT;
	OP(5A) COUNT(fs + 6); if (X8) PUSH8(y); else PUSH16(y); NEXT;
	OP(68) COUNT(fs + 12); if (M8) PULL8(a); else PULL16(a); NZA(a); NEXT;
	OP(FA) COUNT(fs + 12); if (X8) PULL8(x); else PULL16(x); NZX(x); NEXT;
	OP(7A) COUNT(fs + 12); if (X8) PULL8(y); else PULL16(y); NZX(y); NEXT;
	OP(8B) COUNT(fs + 6); PUSH8(db >> 16); NEXT;
	OP(4B) COUNT(fs + 6); PUSH8(k >> 16); NEXT;
	OP(0B) COUNT(fs + 6); PUSHN16(d); NEXT;
	OP(AB) COUNT(fs + 12); s = (s + 1) & 0xFFFF; RD8Z(v, s); if (EMU) s = 0x100 | (s & 0xFF); db = v << 16; NZ8(v); NEXT;
	OP(2B) COUNT(fs + 12); s = (s + 1) & 0xFFFF; RD16Z(d, s); s = (s + 1) & 0xFFFF; if (EMU) s = 0x100 | (s & 0xFF); dl = d & 0xFF; NZ16(d); NEXT;
	OP(F4) COUNT(fs * 3); v = LE16(p); p += 2; PUSHN16(v); NEXT;
	OP(D4) DP(); RD16Z(v, ea); PUSHN16(v); NEXT;
	OP(62) COUNT(fs * 3 + 6); v = LE16(p); p += 2; v = (PC + v) & 0xFFFF; PUSHN16(v); NEXT;

	BRANCH(10, !(nv & 0x8000))
	BRANCH(30, nv & 0x8000)
	BRANCH(50, !(rest & F_V))
	BRANCH(70, rest & F_V)
	BRANCH(90, !cf)
	BRANCH(B0, cf)
	BRANCH(D0, zv != 0)
	BRANCH(F0, zv == 0)
	OP(80) COUNT(fs * 2 + 6); { I32 o; const U8 *e; RELATIVE(o, e);
		if (o == -2) SKIP(fs * 2 + 6); else if (o < 0 && o >= -14 && idleFirst(*p)) { U32 n; OUT(); n = idleLoop(c, p, e, d, db, fs, M8, X8); SKIP(n); } } NEXT;
	OP(82) COUNT(fs * 3 + 6); v = LE16(p); p += 2; v += PC; JUMP(v); NEXT;
	OP(4C) COUNT(fs * 3); v = LE16(p); { const bool same = v == ((PC - 1) & 0xFFFF); JUMP(v); if (same) SKIP(fs * 3); } NEXT;
	OP(5C) COUNT(fs * 4); v = LE16(p); k = (U32)p[2] << 16; JUMP(v); NEXT;
	OP(6C) COUNT(fs * 3); ea = LE16(p); RD16Z(v, ea); JUMP(v); NEXT;
	OP(7C) COUNT(fs * 3 + 6); ea = k | ((LE16(p) + x) & 0xFFFF); RD8(v, ea); { U32 h; RD8(h, k | ((ea + 1) & 0xFFFF)); v |= h << 8; } JUMP(v); NEXT;
	OP(DC) COUNT(fs * 3); ea = LE16(p); RD16Z(v, ea); { U32 h; RD8Z(h, (ea + 2) & 0xFFFF); k = h << 16; } JUMP(v); NEXT;
	OP(20) COUNT(fs * 3 + 6); v = LE16(p); PUSH16((PC + 1) & 0xFFFF); JUMP(v); NEXT;
	OP(22) COUNT(fs * 4 + 6); v = LE16(p); { const U32 n = (U32)p[2] << 16, back = (PC + 2) & 0xFFFF; WR8Z(s, k >> 16); s = (s - 1) & 0xFFFF; PUSHN16(back); k = n; } JUMP(v); NEXT;
	OP(FC) COUNT(fs * 3 + 6); ea = k | ((LE16(p) + x) & 0xFFFF); PUSHN16((PC + 1) & 0xFFFF); RD8(v, ea); { U32 h; RD8(h, k | ((ea + 1) & 0xFFFF)); v |= h << 8; } JUMP(v); NEXT;
	OP(60) COUNT(fs + 18); PULL16(v); JUMP(v + 1); NEXT;
	OP(6B) COUNT(fs + 12); s = (s + 1) & 0xFFFF; RD16Z(v, s); s = (s + 2) & 0xFFFF; { U32 h; RD8Z(h, s); k = h << 16; } if (EMU) s = 0x100 | (s & 0xFF); JUMP(v + 1); NEXT;
	OP(40) COUNT(fs + 12); PULL8(v); { U32 to; PULL16(to); if (!EMU) { U32 h; PULL8(h); k = h << 16; } JUMP(to); } goto flags;

#ifdef PPC_BLOCK_MOVE
	OP(54) v = 1; goto move;
	OP(44) v = -1;
move:	{
		const I32 step = (I32)v;
		const U32 to = (U32)p[0] << 16, from = (U32)p[1] << 16;
		const U32 src = from | x, dst = to | y;
		U32 n = M8 ? b | a : a, moved = 1;
		db = to;
		/* Each byte normally re-fetches the opcode and both banks. Batch only
		 * direct memory, stopping at either page/index wrap or the next event. */
		if (n && rd[PAGE(src)] && wr[PAGE(dst)])
		{
			const U32 mask = XMASK & 0x1FFF, end = step > 0 ? mask : 0;
			const U32 rx = (x & mask) ^ end, ry = (y & mask) ^ end;
			const U32 room = rx < ry ? rx : ry;
			const U32 last = n < room ? n : room;
			U8 *out = wr[PAGE(dst)] + (y & 0x1FFF);
			/* Physical aliases can rewrite the instruction itself. */
			if ((uintptr_t)(p + 1) - (uintptr_t)(step > 0 ? out : out - last) > last + 2)
			{
				const U32 clocks = fs * 3 + 12 + cost[PAGE(src)] + cost[PAGE(dst)];
				moved = ag_snes_move(rd[PAGE(src)] + (x & 0x1FFF), out, last + 1, left, clocks, step);
				COUNT(moved * clocks);
				goto movedBytes;
			}
		}
		COUNT(fs * 3 + 12);
		RD8(v, src);
		WR8(dst, v);
movedBytes:
		x = (x + step * moved) & XMASK;
		y = (y + step * moved) & XMASK;
		n = (n - moved) & 0xFFFF;
		a = n & AMASK;
		b = n & 0xFF00;
		if (n == 0xFFFF) p += 2; else p--;
	} NEXT;
#else
	OP(54) { const U32 to = (U32)p[0] << 16, from = (U32)p[1] << 16; db = to; COUNT(fs * 3 + 12); RD8(v, from | x); WR8(to | y, v); x = (x + 1) & XMASK; y = (y + 1) & XMASK; goto move; }
	OP(44) { const U32 to = (U32)p[0] << 16, from = (U32)p[1] << 16; db = to; COUNT(fs * 3 + 12); RD8(v, from | x); WR8(to | y, v); x = (x - 1) & XMASK; y = (y - 1) & XMASK; }
move:	{ U32 n = M8 ? b | a : a; n = (n - 1) & 0xFFFF; a = n & AMASK; b = n & 0xFF00; if (n == 0xFFFF) p += 2; else p--; } NEXT;
#endif

	OP(00) v = 0x06; goto soft;
	OP(02) v = 0x04;
soft:	COUNT(fs * 2); p++; if (!EMU) PUSH8(k >> 16); PUSH16(PC); { U32 f = FLAGS(); if (EMU) f |= 0x30; PUSH8(f); } rest = (rest | F_I) & ~F_D; k = 0;
	{ const U32 at = EMU ? (v == 6 ? 0xFFFE : 0xFFF4) : 0xFFE0 + v; RD16(v, at); } JUMP(v); NEXT;
	OP(CB) COUNT(fs + 12); c->wai = 1; goto leave;
	OP(DB) COUNT(fs + 12); c->stp = 1; goto leave;

over:
leave:
	SAVE();
}

#undef NAME
#undef M8
#undef X8
#undef EMU
#undef AMASK
#undef ASIGN
#undef XMASK
#undef XSIGN
#undef SPDEC
#undef SPINC
#undef SPSTEP
#undef STACK_DROP_WORD
#undef PUSH8
#undef PULL8
#undef PUSH16
#undef PULL16
#undef NZA
#undef RDA
#undef WRA
#undef RDAZ
#undef WRAZ
#undef IMMA
#undef NZX
#undef RDX
#undef WRX
#undef RDXZ
#undef WRXZ
#undef IMMX
#undef DPI
#undef RDPTR
#undef RMWW
#undef RMWWZ
/* the rest is the same each time, and saying it again is no error */
