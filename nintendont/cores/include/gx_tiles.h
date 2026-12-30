/* Afterglow, GPLv2. Upload four scanlines as 4x4 big-endian GX RGB565 tiles.
 * The caller owns the entire cached, non-overlapping output and flushes it
 * after the last strip. On Broadway a tile occupies exactly one cache line.
 */
#ifndef AFTERGLOW_GX_TILES_H
#define AFTERGLOW_GX_TILES_H

#include <stdbool.h>
#include <stdint.h>

static inline bool Core_TileStrip(uint32_t *to, const uint16_t *const row[4],
                                 int width, bool five)
{
#if defined(__powerpc__) && (defined(HW_RVL) || defined(GEKKO)) && !defined(AFTERGLOW_PORTABLE)
	if (width <= 0 || (width & 3) || ((uintptr_t)to & 31) ||
	    (((uintptr_t)row[0] | (uintptr_t)row[1] |
	      (uintptr_t)row[2] | (uintptr_t)row[3]) & (five ? 3 : 7)))
		return false;

	const uint16_t *r0 = row[0], *r1 = row[1], *r2 = row[2], *r3 = row[3];
	if (!five)
	{
		/* NES already supplies RGB565. Load and store four pixels at a time
		 * through the FPRs as raw 64-bit words, without any FP arithmetic. */
		double a, b, c, d;
		__asm__ volatile (
			"mtctr %[tiles]\n\t"
			"1: dcbz 0,%[dst]\n\t"
			"lfd %[a],0(%[r0])\n\t" "lfd %[b],0(%[r1])\n\t"
			"lfd %[c],0(%[r2])\n\t" "lfd %[d],0(%[r3])\n\t"
			"addi %[r0],%[r0],8\n\t" "stfd %[a],0(%[dst])\n\t"
			"addi %[r1],%[r1],8\n\t" "stfd %[b],8(%[dst])\n\t"
			"addi %[r2],%[r2],8\n\t" "stfd %[c],16(%[dst])\n\t"
			"addi %[r3],%[r3],8\n\t" "stfd %[d],24(%[dst])\n\t"
			"addi %[dst],%[dst],32\n\t"
			"bdnz 1b"
			: [dst] "+&b"(to), [r0] "+&b"(r0), [r1] "+&b"(r1),
			  [r2] "+&b"(r2), [r3] "+&b"(r3), [a] "=&f"(a),
			  [b] "=&f"(b), [c] "=&f"(c), [d] "=&f"(d)
			: [tiles] "r"(width / 4) : "ctr", "memory");
		return true;
	}

	/* Each pair of RGB555 pixels shifts left together. Replace blue and
	 * green's low bit in each lane, including the bit crossing the boundary.
	 * Interleave both words to avoid consecutive dependent rotates. */
#define AG_PACK_555 \
	"slwi %[p],%[a],1\n\t" "slwi %[q],%[b],1\n\t" \
	"rlwimi %[p],%[a],0,11,15\n\t" "rlwimi %[q],%[b],0,11,15\n\t" \
	"rlwimi %[p],%[a],0,27,31\n\t" "rlwimi %[q],%[b],0,27,31\n\t" \
	"rlwimi %[p],%[a],28,10,10\n\t" "rlwimi %[q],%[b],28,10,10\n\t" \
	"rlwimi %[p],%[a],28,26,26\n\t" "rlwimi %[q],%[b],28,26,26\n\t"

#define AG_TILE_ROW(src, off0, off1) \
	"lwz %[a],0(%[" #src "])\n\t" \
	"lwz %[b],4(%[" #src "])\n\t" \
	"addi %[" #src "],%[" #src "],8\n\t" \
	AG_PACK_555 \
	"stw %[p]," #off0 "(%[dst])\n\t" \
	"stw %[q]," #off1 "(%[dst])\n\t"

	/* Allocate each fully overwritten line without first fetching old
	 * pixels. Early-clobber also protects repeated rows on the bottom tile. */
	uint32_t a, b, p, q;
	__asm__ volatile (
		"mtctr %[tiles]\n\t"
		"1: dcbz 0,%[dst]\n\t"
		AG_TILE_ROW(r0,  0,  4)
		AG_TILE_ROW(r1,  8, 12)
		AG_TILE_ROW(r2, 16, 20)
		AG_TILE_ROW(r3, 24, 28)
		"addi %[dst],%[dst],32\n\t"
		"bdnz 1b"
		: [dst] "+&b"(to), [r0] "+&b"(r0), [r1] "+&b"(r1),
		  [r2] "+&b"(r2), [r3] "+&b"(r3), [a] "=&r"(a),
		  [b] "=&r"(b), [p] "=&r"(p), [q] "=&r"(q)
		: [tiles] "r"(width / 4) : "ctr", "memory");
#undef AG_TILE_ROW
#undef AG_PACK_555
	return true;
#else
	(void)to; (void)row; (void)width; (void)five;
	return false;
#endif
}
#endif
