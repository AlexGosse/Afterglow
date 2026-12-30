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

/* r3 signed angle, r4 sine table, r5 fractional scale table.
 * Return sine in the upper half and cosine in the lower half.
 * The DSP-1 interpolates on the absolute angle then negates sine. */
	.globl ag_dsp1_sincos
	.type ag_dsp1_sincos,@function
ag_dsp1_sincos:
	cmpwi 3,-32768
	srawi 6,3,31
	beq 3f
	xor 7,3,6
	subf 7,6,7
	rlwinm 8,7,1,23,30
	rlwinm 7,7,25,24,30
	lhax 8,5,8
	add 4,4,7
	lha 9,0(4)
	lha 10,128(4)
	mullw 11,8,9
	mullw 12,8,10
	srawi 11,11,15
	srawi 12,12,15
	subf 3,11,10
	add 9,9,12
	cmpwi 1,3,-32768
	cmpwi 9,32767
	bge 1,1f
	li 3,-32767
1:
	ble 2f
	li 9,32767
2:
	xor 9,9,6
	subf 9,6,9
	rlwimi 3,9,16,0,15
	blr
3:
	li 3,0
	ori 3,3,0x8000
	blr
	.size ag_dsp1_sincos,.-ag_dsp1_sincos
