/* The 65C816. The same code (cpuops.h) is made five times, once for each width of the registers, so that no instruction
 * has to ask. Time counts down in "left"; everything else happens in events() once it is used up. */

#if defined(__powerpc__) && (defined(HW_RVL) || defined(GEKKO)) && BIG && !defined(AFTERGLOW_PORTABLE)
#define PPC_IDLE_POLL
_Static_assert(__builtin_offsetof(Cpu, left) == 0 && __builtin_offsetof(Cpu, at) == 4 &&
	__builtin_offsetof(Cpu, rd) == 8 && __builtin_offsetof(Cpu, cost) == 16392,
	"Broadway polling requires the CPU page map and clock layout");
const Cpu *const ag_snes_primary = &C;
extern U32 ag_snes_poll(Cpu *, const U8 *, const U8 *, U32, U32, U32, bool, bool);
#define idleLoop ag_snes_poll
#define IDLE_IMPL __attribute__((noinline)) U32 ag_snes_complex_poll
#else
#define IDLE_IMPL NOINLINE U32 idleLoop
#endif

/* a loop that only waits for memory to change: nobody changes it before the next event, so go there at once.
 * from: the first instruction, to: just behind the branch. Gives how many clocks one round takes, 0: not such a loop. */
IDLE_IMPL(Cpu *c, const U8 *from, const U8 *to, U32 d, U32 db, U32 fs, bool m8, bool x8)
{
	const U8 *p = from;
	U32 clocks = 0;
	bool a = false, status = false;
	while (p < to)
	{
		U32 at = ~0u, n = 0, len = 2;
		const U8 op = *p;
		switch (op)
		{
		case 0xA5: case 0xAD: case 0xAF: a = true; n = m8 ? 1 : 2; break;		/* LDA */
		case 0xA6: case 0xAE: case 0xA4: case 0xAC: n = x8 ? 1 : 2; break;	/* LDX LDY */
		case 0xC5: case 0xCD: case 0xCF: case 0x24: case 0x2C: 			/* CMP BIT */
		case 0x25: case 0x2D: case 0x05: case 0x0D: n = m8 ? 1 : 2; if (!a) return 0; break;	/* AND ORA */
		case 0xE4: case 0xEC: case 0xC4: case 0xCC: n = x8 ? 1 : 2; if (p == from) return 0; break;	/* CPX CPY */
		case 0x29: case 0x09: case 0x49: case 0x89: case 0xC9: if (!a) return 0; len = m8 ? 2 : 3; clocks += len * fs; p += len; continue;
		case 0xE0: case 0xC0: if (p == from) return 0; len = x8 ? 2 : 3; clocks += len * fs; p += len; continue;
		case 0xEA: clocks += fs + 6; p++; continue;
		case 0x10: case 0x30: case 0x50: case 0x70: case 0x90: case 0xB0: case 0xD0: case 0xF0: case 0x80:
			if (p + 2 == to) { clocks += 2 * fs + 6; p += 2; continue; }
			if (op == 0x80) return 0;
			clocks += 2 * fs; p += 2; continue;		/* this one leaves the loop, and it wasn't taken */
		default: return 0;
		}
		switch (op & 0x0F)
		{
		case 0x04: case 0x05: case 0x06: at = (d + p[1]) & 0xFFFF; if (d & 0xFF) clocks += 6; break;
		case 0x0C: case 0x0D: case 0x0E: at = db + LE16(p + 1); len = 3; break;
		case 0x0F: at = LE16(p + 1) | (U32)p[3] << 16; len = 4; break;
		}
		clocks += len * fs;
		if ((at & 0x40FFFF) == 0x4212 && n == 1 && c == &C)
		{
			status = true;
			clocks += 6;
		}
		else
		{
			if (c->rd[at >> 13] == NULL || (at & 0x1FFF) == 0x1FFF)
				return 0;
			clocks += n * c->cost[at >> 13];
		}
		p += len;
	}
	if (p != to)
		return 0;
	if (status && now() < 1096 && c->at > 1096)	/* there the bit for the end of the line changes */
		return clocks | 0x80000000u;
	return clocks;
}
#undef IDLE_IMPL
/* where such a loop may begin */
INLINE bool idleFirst(U8 op)
{
#ifdef PPC_IDLE_POLL
	/* Only A4..A6 and AC..AF are legal. Exclude A7's indirect load. */
	return (op & 0xF4) == 0xA4 && op != 0xA7;
#else
	static const U32 t[8] = { 0, 0, 0, 0, 0, 0x0000F070 /* A4-A6 AC-AF */, 0, 0 };
	return t[op >> 5] >> (op & 31) & 1;
#endif
}

#if defined(__powerpc__) && (defined(HW_RVL) || defined(GEKKO)) && BIG && !defined(AFTERGLOW_PORTABLE)
#define PPC_BLOCK_MOVE
#define PPC_INDEX_LOOP
#define PPC_DECIMAL
#define PPC_SHIFT
#define PPC_COMPARE
#define PPC_LOGIC
#define PPC_STACK
extern U32 ag_snes_decimal(U32 a, U32 v, U32 flags) __attribute__((cold));
extern U32 ag_snes_move(const U8 *src, U8 *dst, U32 limit, I32 left, U32 clocks, I32 step);
extern U32 ag_snes_indexed_copy(const U8 *, U8 *, U32, U32, U32, U32);

/* Batch complete taken LDA abs,X / [AND or EOR #imm] / STA abs,X / INX /
 * [INX] / CPX #end / BNE iterations with 16-bit X. The caller checked
 * the displacement. Leave the ending compare, any partial iteration,
 * and every mapped or page-straddling access to the ordinary handlers.
 * Return clocks consumed in the high word and X:A in the low word. */
NOINLINE U64 indexedCopy(Cpu *c, const U8 *p, U32 db, U32 x, U32 fs,
                        U32 width, U32 length, U32 left)
{
	const U32 extra = length - (11 + width);
	if (p[0] != 0xbd || p[3 + extra] != 0x9d ||
	    p[6 + extra] != 0xe8 || (width == 2 && p[7 + extra] != 0xe8) ||
	    p[length - 5] != 0xe0)
		return 0;
	U32 mask = 0xffff, invert = 0;
	if (extra)
	{
		if (extra != width + 1) return 0;
		const U32 operand = width == 1 ? p[4] : LE16(p + 4);
		if (p[3] == 0x29) mask = operand;
		else if (p[3] == 0x49) invert = operand;
		else return 0;
	}
	const U32 end = LE16(p + length - 4);
	if (end <= x + width)
		return 0;
	const U32 src = (db + LE16(p + 1) + x) & 0xffffff;
	const U32 dst = (db + LE16(p + 4 + extra) + x) & 0xffffff;
	const U8 *from = c->rd[src >> 13];
	U8 *to = c->wr[dst >> 13];
	if (!from || !to)
		return 0;
	from += src & 8191;
	to += dst & 8191;
	const U32 clocks = length * fs + 18 + width * (6 + c->cost[src >> 13] + c->cost[dst >> 13]);
	U32 room = 8192 - (src & 8191);
	if (8192 - (dst & 8191) < room) room = 8192 - (dst & 8191);
	if (end - x - 1 < room) room = end - x - 1;
	U32 copies = left / clocks;
	if (copies > room / width) copies = room / width;
	/* Mirrored pages may point at the instruction stream itself. */
	if (!copies || (uintptr_t)(p + length - 1) - (uintptr_t)to < copies * width + length - 1)
		return 0;
	const U32 value = ag_snes_indexed_copy(from, to, copies, width, invert, mask);
	return (U64)(copies * clocks) << 32 | (x + copies * width) << 16 | value;
}

/* Width-specialized accumulator, index and memory increments/decrements.
 * The addi base must not be r0, which PowerPC interprets as zero. */
#define STEP_REG(reg, step, narrow) __asm__("addi %0,%0,%1\n\tclrlwi %0,%0,%2" \
	: "+b"(reg) : "i"(step), "i"((narrow) ? 24 : 16))

/* Contiguous bank-zero stack accesses only. Split words into bytes to
 * avoid any host alignment assumption about the emulated stack. */
INLINE void stackWrite(U8 *high, U32 word)
{
	U32 tmp;
	__asm__ volatile("srwi %0,%2,8\n\tstb %0,0(%1)\n\tstb %2,-1(%1)"
		: "=&r"(tmp) : "b"(high), "r"(word) : "memory");
}

INLINE U32 stackRead(const U8 *lo)
{
	U32 word, tmp;
	__asm__("lbz %0,0(%2)\n\tlbz %1,1(%2)\n\trlwimi %0,%1,8,16,23"
		: "=&r"(word), "=&r"(tmp) : "b"(lo), "m"(*(const U16u *)lo));
	return word;
}

/* A taken BNE/BPL/BMI -3 can repeat one register-only instruction until
 * the status changes or an event. Charge whole taken pairs here, then undo the
 * final branch when the event precedes it or the branch falls through. */
INLINE U32 indexLoops(U32 limit, I32 *left, U32 clocks)
{
	U32 remaining;
	/* Avoid counting long runs one pair at a time. Round up: the last pair
	 * may cross the event and the caller repairs the partial final pair. */
	if (limit >= 32 && (U32)*left > 31 * clocks)
	{
		U32 count;
		__asm__("divwu %0,%1,%2" : "=r"(count) : "r"((U32)*left - 1), "r"(clocks));
		if (++count > limit) count = limit;
		*left -= count * clocks;
		return count;
	}
	__asm__("mtctr %2\n"
	        "1: subf. %0,%3,%0\n\t"
	        "bdnzt 1,1b\n\t"
	        "mfctr %1"
	        : "+&r"(*left), "=r"(remaining) : "r"(limit), "r"(clocks) : "ctr", "cr0");
	return limit - remaining;
}

/* A resumed branch can have flags unrelated to the counter. Check the
 * first new result before calculating the distance to a sign transition. */
INLINE U32 counterLimit(U32 value, U32 mask, bool dec, U32 branch)
{
	if (branch == 0xD0)
		return (((dec ? value : -value) - 1) & mask) + 1;
	const U32 sign = (mask + 1) >> 1;
	const U32 first = (value + (dec ? -1 : 1)) & mask;
	if (!!(first & sign) != (branch == 0x30)) return 1;
	const U32 offset = first & (sign - 1);
	return 1 + (dec ? offset + 1 : sign - offset);
}
#else
#define STEP_REG(reg, step, narrow) ((reg) = ((reg) + (step)) & ((narrow) ? 0xFF : 0xFFFF))
#endif

#define NAME cpu_E
#define M8 1
#define X8 1
#define EMU 1
#include "cpuops.h"
#define NAME cpu_M1X1
#define M8 1
#define X8 1
#define EMU 0
#include "cpuops.h"
#define NAME cpu_M1X0
#define M8 1
#define X8 0
#define EMU 0
#include "cpuops.h"
#define NAME cpu_M0X1
#define M8 0
#define X8 1
#define EMU 0
#include "cpuops.h"
#define NAME cpu_M0X0
#define M8 0
#define X8 0
#define EMU 0
#include "cpuops.h"

/* Push the interrupt frame in bus order. */
static void interrupt(Cpu *c, U32 vector)
{
	Regs *const r = &c->r;
	U8 *const w = c->low;
	U32 at = (r->e ? 0xFFF0 : 0xFFE0) + vector, i;
#ifdef PPC_STACK
	/* Most stacks are wholly in low RAM. Byte stores also cover odd
	 * addresses. A page-one wrap or split mapping uses the byte loop. */
	if (r->s < c->lowSize && !r->e && r->s >= 3)
	{
		U32 bank, high;
		__asm__ volatile("srwi %0,%3,16\n\t"
		                 "srwi %1,%4,8\n\t"
		                 "stb %0,0(%2)\n\t"
		                 "stb %1,-1(%2)\n\t"
		                 "stb %4,-2(%2)\n\t"
		                 "stb %5,-3(%2)"
		                 : "=&r"(bank), "=&r"(high)
		                 : "b"(w + r->s), "r"(r->k), "r"(r->pc), "r"(r->p) : "memory");
		r->s = (r->s - 4) & 0xffff;
	}
	else if (r->s < c->lowSize && r->e && r->s >= 0x102 && r->s < 0x200)
	{
		U8 *const top = w + r->s;
		stackWrite(top, r->pc);
		top[-2] = (r->p & ~0x10) | 0x20;
		r->s = 0x100 | ((r->s - 3) & 0xff);
	}
	else
#endif
	{
		U8 push[4] = { r->k >> 16, r->pc >> 8, r->pc, r->p };
		if (r->e)
			push[3] = (r->p & ~0x10) | 0x20;
		for (i = r->e ? 1 : 0; i < 4; i++)
		{
			if (r->s < c->lowSize)
				w[r->s] = push[i];
			else if (c->wr[r->s >> 13] != NULL)
				c->wr[r->s >> 13][r->s & 0x1FFF] = push[i];
			r->s = r->e ? 0x100 | ((r->s - 1) & 0xFF) : (r->s - 1) & 0xFFFF;
		}
	}
	r->p = (r->p | F_I) & ~F_D;
	r->k = 0;
	r->pc = c->rd[at >> 13] != NULL ? LE16(c->rd[at >> 13] + (at & 0x1FFF)) : c->rdSlow(at) | c->rdSlow(at + 1) << 8;
	c->left -= 8 * (r->e ? 5 : 6) + 12 + 6;
}

static void cpu_run(Cpu *c)
{
	if (c->r.e)
		cpu_E(c);
	else switch (c->r.p & (F_M | F_X))
	{
	case 0: cpu_M0X0(c); break;
	case F_X: cpu_M0X1(c); break;
	case F_M: cpu_M1X0(c); break;
	default: cpu_M1X1(c); break;
	}
}

/* runs until its time is over; the caller then has a look at what happens */
static void cpu_go(Cpu *c)
{
	while (c->left > 0)
	{
		const U32 p = c->r.p;
		if (c->hold && (c->nmi || c->irq) && !c->wai && c->left > 17)
		{
			const I32 rest = c->left - 17;		/* two short instructions or one long one still come first */
			c->hold = 0;
			c->left -= rest;
			c->at -= rest;
			cpu_run(c);
			c->left += rest;
			c->at += rest;
			continue;
		}
		c->hold = 0;
		if (c->nmi || (c->irq && (!(p & F_I) || c->wai)))
		{
			if (c->wai)
			{
				c->wai = 0;
				c->left -= 12;
			}
			if (c->nmi)
			{
				c->nmi = 0;
				interrupt(c, 0x0A);
				continue;
			}
			if (!(p & F_I))
			{
				interrupt(c, 0x0E);
				continue;
			}
		}
		if (c->wai || c->stp)
		{
			c->left = 0;
			return;
		}
		cpu_run(c);
	}
}

static void cpu_reset(Cpu *c)
{
	memset(&c->r, 0, sizeof(c->r));
	c->r.s = 0x1FF;
	c->r.e = 1;
	c->r.p = F_M | F_X | F_I;
	c->wai = c->stp = c->nmi = c->irq = 0;
	c->r.pc = c->rd[7] != NULL ? LE16(c->rd[7] + 0x1FFC) : c->rdSlow(0xFFFC) | c->rdSlow(0xFFFD) << 8;
}
