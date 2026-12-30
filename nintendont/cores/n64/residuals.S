/* Based on Mupen64Plus RSP HLE audio.c, Copyright 2014 Bobby Smiles.
 * GPL-2.0-or-later. Broadway, big-endian EABI. */
#ifndef AFTERGLOW_PORTABLE
	.text
	.globl rdot
	.type rdot,@function
rdot:
	cmpwi 3,0
	beqlr
	slwi 6,3,1
	mtctr 3
	add 5,5,6
	addi 4,4,-2
	li 3,0
.Ldot:
	lhau 7,2(4)
	lhau 8,-2(5)
	mullw 9,7,8
	add 3,3,9
	bdnz .Ldot
	blr
	.size rdot,.-rdot

	.globl adpcm_compute_residuals
	.type adpcm_compute_residuals,@function
adpcm_compute_residuals:
	cmpwi 7,0
	beqlr
	mtctr 7
	lha 8,0(6)
	lha 9,2(6)
	/* Snapshot history before writing output. Each tap reads the current
	 * source so in-place reconstruction keeps the C ordering. */
	.macro residual i
	lha 10,2*\i(5)
	lha 11,16+2*\i(5)
	lha 12,2*\i(4)
	mullw 10,10,8
	mullw 11,11,9
	slwi 12,12,11
	add 10,10,11
	add 10,10,12
	.set k,0
	.rept \i
	lha 11,16+2*k(5)
	lha 12,2*(\i-1-k)(4)
	mullw 11,11,12
	add 10,10,11
	.set k,k+1
	.endr
	srawi 10,10,11
	extsh 11,10
	cmpw 11,10
	beq 1f
	srawi 10,10,31
	xori 10,10,32767
1:	sth 10,2*\i(3)
	bdzlr
	.endm
	.irp index,0,1,2,3,4,5,6,7
	residual \index
	.endr
	blr
	.size adpcm_compute_residuals,.-adpcm_compute_residuals
#endif
