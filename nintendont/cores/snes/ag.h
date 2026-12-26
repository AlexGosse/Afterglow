/* Afterglow's own SNES engine. One source file includes all the others (engine.c), so that the compiler sees everything at
 * once; nothing here needs the Wii, and the tests run it on a PC. Made for a processor with few megahertz: things
 * happen when somebody looks at them, whole lines and whole runs of sound at a time.
 * Licence: GPL v2 or later. Knowledge about the console: LakeSnes (MIT, angelo_wf) and ares (ISC, ares team, Near). */
#ifndef __AG_H__
#define __AG_H__
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <stdlib.h>

typedef uint8_t  U8;
typedef int8_t   I8;
typedef uint16_t U16;
typedef int16_t  I16;
typedef uint32_t U32;
typedef int32_t  I32;
typedef uint64_t U64;

#define LIKELY(x)	__builtin_expect(!!(x), 1)
#define UNLIKELY(x)	__builtin_expect(!!(x), 0)
#define INLINE		static inline __attribute__((always_inline))
#define COLD		static __attribute__((noinline, cold))
#define NOINLINE	static __attribute__((noinline))

typedef U16 __attribute__((aligned(1), may_alias)) U16u;
typedef U32 __attribute__((aligned(1), may_alias)) U32u;
#if __BYTE_ORDER__ == __ORDER_BIG_ENDIAN__
#define BIG 1
#define LE16(p)		__builtin_bswap16(*(const U16u*)(p))
#define PUT16(p, v)	(*(U16u*)(p) = __builtin_bswap16(v))
#else
#define BIG 0
#define LE16(p)		(*(const U16u*)(p))
#define PUT16(p, v)	(*(U16u*)(p) = (v))
#endif

/* ---------------------------------------------------------------- the main processor and what is around it */
typedef struct
{
	U32 a, x, y;		/* 16 bits, always whole here */
	U32 s, d;
	U32 db;			/* << 16 */
	U32 k;			/* << 16 */
	U32 pc;
	U32 p;			/* the flags as the processor pushes them */
	U32 e;
} Regs;

enum { F_C = 1, F_Z = 2, F_I = 4, F_D = 8, F_X = 16, F_M = 32, F_V = 64, F_N = 128 };

typedef struct Cpu Cpu;
struct Cpu
{
	I32 left;		/* master clocks until something happens */
	U32 at;			/* when that is, in clocks since the line began */
	U8 *rd[2048], *wr[2048];/* 8 KB each; NULL: rdSlow/wrSlow */
	U8 cost[2048];
	U32 (*rdSlow)(U32 at);	/* these count the time themselves */
	void (*wrSlow)(U32 at, U32 v);
	U8 *low;		/* what is at 0 to 1FFF in bank 0 */
	U32 lowSize;
	Regs r;
	U8 wai, stp, nmi, irq;	/* irq: the line is held */
	U8 inIdle;
	U8 hold;		/* a DMA just ran over an event: the processor is already busy with the next instruction */
};

typedef struct
{
	U8 mode, b, abank, ibank, lines, unused;
	U16 aaddr, size, table;
	U8 on, hon, transfer, done;
} Dma;

typedef struct
{
	/* what a state keeps lies in here; pointers and tables lie outside */
	U8 wram[0x20000];
	U32 wramAt;
	U32 line, frame;
	U64 clock;			/* master clocks at the beginning of this line */
	U32 phase, irqAt;		/* irqAt: ~0: none on this line */
	U8 nmitimen, inNmi, inIrq, vblank, joyBusy, wrio, fast, bus, ends;
	U16 htime, vtime;
	U8 mulA, hdmaOn;
	U16 mulR, divA, divR;
	U16 joy[4];
	U32 joyAt[2];			/* bits already read by hand */
	U8 joyLatch;
	U8 hdmaBegin;
	Dma dma[8];
	U16 hLatch, vLatch;
	U8 hSecond, vSecond, latched;
} Sys;

static Sys S;
static Cpu C;

static struct
{
	U8 *rom, *sram;
	U32 romSize, sramSize, sramMask;	/* sramSize 0: none */
	bool pal, hi, draw;
	U32 lines;		/* in a frame */
	U32 pad[5];		/* as the console reads them, first bit on top */
	bool four;
	int chip;
	bool frameDone;
} cart;
enum { CHIP_NONE, CHIP_DSP1 };

static U32 now(void) { return C.at - C.left; }	/* in this line */

static void ppu_write(U32 at, U32 v);
static U32 ppu_read(U32 at);
static void ppu_line(U32 line);
static void ppu_frame(void);
static void ppu_vblank(void);
static bool ppu_overscan(void);
static bool ppu_interlace(void);
static bool ppu_oddField(void);
static void apu_sync(void);
static U32 apu_read(U32 port);
static void apu_write(U32 port, U32 v);
static void events(void);
static void cpu_reset(Cpu *c);
#endif
