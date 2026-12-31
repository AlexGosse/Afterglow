/* SPDX-License-Identifier: LGPL-2.1-or-later
 * Broadway implementation of Stereo_Mixer (Blip_Buffer, Shay Green).
 * Output pairs are signed 16-bit samples and need only halfword alignment.
 */
	.text
	.balign 4

	/* Shift first, then test whether sign-extending the low halfword
	 * changes the value. Keep the common in-range path straight-line. */
	.macro sample result,raw,tmp
	srawi \result,\raw,14
	extsh \tmp,\result
	cmpw \tmp,\result
	beq+ 1f
	srawi \result,\result,31
	xori \result,\result,32767
1:
	.endm

	/* r3 output, r4 frame count, r5 bass shift, r6 deltas, r7 state.
	 * Return the final center accumulator to BLIP_READER_END. */
	.globl ag_blip_mono
	.type ag_blip_mono,@function
ag_blip_mono:
	cmpwi 4,0
	ble .Lmono_end
	mtctr 4
	addi 3,3,-2
	addi 6,6,-4
.Lmono:
	lwzu 8,4(6)
	sraw 9,7,5
	sample 10,7,11
	subf 8,9,8
	sth 10,2(3)
	add 7,7,8
	sthu 10,4(3)
	bdnz .Lmono
.Lmono_end:
	mr 3,7
	blr
	.size ag_blip_mono,.-ag_blip_mono

	/* r6/r7/r8 delta streams, r9 points to [left, right, center].
	 * Sum before rounding. Preserve the 32-bit add and arithmetic shift
	 * semantics of the original PowerPC filter even on clipped samples. */
	.globl ag_blip_stereo
	.type ag_blip_stereo,@function
ag_blip_stereo:
	cmpwi 4,0
	blelr
	stwu 1,-32(1)
	stmw 28,16(1)
	mtctr 4
	addi 3,3,-2
	lwz 10,0(9)
	lwz 11,4(9)
	lwz 12,8(9)
	addi 6,6,-4
	addi 7,7,-4
	addi 8,8,-4
.Lstereo:
	add 28,10,12
	add 29,11,12
	lwzu 30,4(6)
	lwzu 31,4(7)
	sraw 4,10,5
	sraw 0,11,5
	subf 30,4,30
	subf 31,0,31
	add 10,10,30
	add 11,11,31
	lwzu 30,4(8)
	sraw 31,12,5
	sample 28,28,4
	subf 30,31,30
	add 12,12,30
	sth 28,2(3)
	sample 29,29,4
	sthu 29,4(3)
	bdnz .Lstereo
	stw 10,0(9)
	stw 11,4(9)
	stw 12,8(9)
	lmw 28,16(1)
	addi 1,1,32
	blr
	.size ag_blip_stereo,.-ag_blip_stereo

	/* Eight-tap Blip_Synth convolution. Each pair takes mirrored phase
	 * coefficients from the same bank, 64 signed halfwords per row. */
	.macro noise_pair row,left,right
	lha 0,\row(5)
	lha 28,\row(11)
	lwz 29,\left(12)
	lwz 30,\right(12)
	mullw 0,0,9
	mullw 28,28,9
	add 29,29,0
	add 30,30,28
	stw 29,\left(12)
	stw 30,\right(12)
	.endm

	/* r3 LFSR, r4 feedback taps, r5 positive clock count, r6 Q16 time,
	 * r7 Q16 increment, r8 impulses, r9 scaled delta, r10 sample buffer. */
	.globl ag_blip_noise
	.type ag_blip_noise,@function
ag_blip_noise:
	stwu 1,-32(1)
	stmw 28,16(1)
	mtctr 5
	addi 31,8,128
.Lnoise_tick:
	addi 0,3,1
	srwi 3,3,1
	andi. 0,0,2
	andc 3,3,4
	beq .Lnoise_next
	or 3,3,4
	rlwinm 11,6,23,25,30
	rlwinm 12,6,18,14,29
	neg 9,9
	subf 5,11,31
	add 11,11,8
	add 12,12,10
	noise_pair 0,16,44
	noise_pair 128,20,40
	noise_pair 256,24,36
	noise_pair 384,28,32
.Lnoise_next:
	add 6,6,7
	bdnz .Lnoise_tick
	lmw 28,16(1)
	addi 1,1,32
	blr
	.size ag_blip_noise,.-ag_blip_noise
