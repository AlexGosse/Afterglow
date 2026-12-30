/* SPDX-License-Identifier: GPL-2.0-only
 * DSP-1 normalization from ZSNES, see dsp1.h for credits.
 * Align the sign to bit 31, complement negative values for the leading
 * zero count, then discount the sign bit. A sentinel caps the shift for
 * zero and -1. Return coefficient in the high half, shift in the low.
 */
	.text
	.balign 4
	.globl ag_dsp1_norm
	.type ag_dsp1_norm,@function
ag_dsp1_norm:
	slwi 3,3,16
	srawi 4,3,31
	xor 4,4,3
	ori 4,4,0x8000
	cntlzw 4,4
	addi 4,4,-1
	slw 3,3,4
	or 3,3,4
	blr
	.size ag_dsp1_norm,.-ag_dsp1_norm

	.globl ag_dsp1_norm_double
	.type ag_dsp1_norm_double,@function
ag_dsp1_norm_double:
	/* The reference takes a signed short from Product >> 15, ignoring bit 31. */
	slwi 3,3,1
	srawi 4,3,31
	xor 4,4,3
	ori 4,4,1
	cntlzw 4,4
	addi 4,4,-1
	cmpwi 4,4
	slw 3,3,4
	/* DSP1ROM[0x40 - 4] is 1 instead of 16, so the low product
	 * contributes zero at shift four. */
	bne 1f
	clrrwi 3,3,20
1:
	rlwimi 3,4,0,16,31
	blr
	.size ag_dsp1_norm_double,.-ag_dsp1_norm_double
