/* Afterglow NES palette expansion. GPL v2 or later. */
#ifndef AFTERGLOW_NES_EXPAND_H
#define AFTERGLOW_NES_EXPAND_H

#include <stdint.h>

/* The cached output picture is independent of the NES index and palette arrays. */
static inline void NES_Expand(uint16_t *to, const uint8_t *gfx,
                             const uint16_t *colors, unsigned pixels)
{
#if defined(__powerpc__) && (defined(HW_RVL) || defined(GEKKO)) && !defined(AFTERGLOW_PORTABLE)
	if (pixels && !(pixels & 15) && !((uintptr_t)gfx & 3) && !((uintptr_t)to & 31))
	{
		/* A word of big-endian pixel indices becomes four byte offsets
		 * into the halfword palette. Pair colors before storing, allocating
		 * one complete 32-byte Broadway cache line per iteration. */
#define AG_NES_QUAD(input, left, right) \
		"lwz %[v]," #input "(%[src])\n\t" \
		"rlwinm %[a],%[v],9,23,30\n\t" \
		"rlwinm %[b],%[v],17,23,30\n\t" \
		"rlwinm %[c],%[v],25,23,30\n\t" \
		"rlwinm %[d],%[v],1,23,30\n\t" \
		"lhzx %[a],%[lut],%[a]\n\t" \
		"lhzx %[b],%[lut],%[b]\n\t" \
		"lhzx %[c],%[lut],%[c]\n\t" \
		"lhzx %[d],%[lut],%[d]\n\t" \
		"rlwimi %[b],%[a],16,0,15\n\t" \
		"rlwimi %[d],%[c],16,0,15\n\t" \
		"stw %[b]," #left "(%[dst])\n\t" \
		"stw %[d]," #right "(%[dst])\n\t"
		uint32_t v, a, b, c, d;
		__asm__ volatile (
			"mtctr %[lines]\n\t"
			"1: dcbz 0,%[dst]\n\t"
			AG_NES_QUAD(0,  0,  4)
			AG_NES_QUAD(4,  8, 12)
			AG_NES_QUAD(8, 16, 20)
			AG_NES_QUAD(12,24, 28)
			"addi %[src],%[src],16\n\t"
			"addi %[dst],%[dst],32\n\t"
			"bdnz 1b"
			: [dst] "+&b"(to), [src] "+&b"(gfx), [v] "=&r"(v),
			  [a] "=&r"(a), [b] "=&r"(b), [c] "=&r"(c), [d] "=&r"(d)
			: [lut] "b"(colors), [lines] "r"(pixels / 16)
			: "ctr", "memory");
#undef AG_NES_QUAD
		return;
	}
#endif
	for (unsigned i = 0; i < pixels; ++i)
		to[i] = colors[gfx[i]];
}
#endif
