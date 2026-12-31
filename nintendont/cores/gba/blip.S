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

	/* Blip_Synth convolution. Each pair takes mirrored phase
	 * coefficients from the same bank, 64 signed halfwords per row. */
	.macro blip_pair row,left,right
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

	.macro blip_index
	rlwinm 11,6,23,25,30
	rlwinm 12,6,18,14,29
	subf 5,11,31
	add 11,11,8
	add 12,12,10
	.endm

	.macro blip_mix
	blip_index
	blip_pair 0,16,44
	blip_pair 128,20,40
	blip_pair 256,24,36
	blip_pair 384,28,32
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
	neg 9,9
	blip_mix
.Lnoise_next:
	add 6,6,7
	bdnz .Lnoise_tick
	lmw 28,16(1)
	addi 1,1,32
	blr
	.size ag_blip_noise,.-ag_blip_noise

	/* Same resampling arguments as noise, with r3 pointing to the
	 * selected wave bank, r4 packed channel state, r9 unscaled gain.
	 * Return the final unbiased sample. */
	.globl ag_blip_wave
	.type ag_blip_wave,@function
ag_blip_wave:
	stwu 1,-48(1)
	stmw 23,12(1)
	mtctr 5
	addi 31,8,128
	mr 23,9
	srwi 24,4,24
	rlwinm 25,4,16,24,31
	rlwinm 26,4,31,25,31
	rlwinm 27,4,23,25,31
	andi. 0,4,1
	beq .Lwave_high
	lbzx 4,3,26
	b .Lwave_low

	/* Reuse each wave byte for two ticks. Either nibble may end the
	 * slice, and the bank wraps only after the low nibble. */
	.macro wave_sample
	mullw 11,11,25
	srwi 11,11,2
	subf. 9,24,11
	beq 1f
	mr 24,11
	mullw 9,9,23
	blip_mix
1:
	add 6,6,7
	.endm
.Lwave_high:
	lbzx 4,3,26
	srwi 11,4,4
	wave_sample
	bdz .Lwave_end
.Lwave_low:
	clrlwi 11,4,28
	addi 26,26,1
	and 26,26,27
	wave_sample
	bdnz .Lwave_high
.Lwave_end:
	mr 3,24
	lmw 23,12(1)
	addi 1,1,48
	blr
	.size ag_blip_wave,.-ag_blip_wave

	/* Twelve-tap square synthesis. r3 positive edge count, r4 interval
	 * after first edge, r5 full cycle, r6 first timestamp (all Q16),
	 * r7 impulses, r8 scaled delta, r9 destination. */
	.globl ag_blip_square
	.type ag_blip_square,@function
ag_blip_square:
	stwu 1,-32(1)
	stmw 28,16(1)
	mtctr 3
	mr 3,5
	mr 10,9
	mr 9,8
	mr 8,7
	addi 31,8,128
.Lsquare_edge:
	blip_index
	blip_pair 0,8,52
	blip_pair 128,12,48
	blip_pair 256,16,44
	blip_pair 384,20,40
	blip_pair 512,24,36
	blip_pair 640,28,32
	add 6,6,4
	subf 4,4,3
	neg 9,9
	bdnz .Lsquare_edge
	lmw 28,16(1)
	addi 1,1,32
	blr
	.size ag_blip_square,.-ag_blip_square

	/* Single 16-tap PCM transition. Use only volatile registers, as this
	 * runs once per changed FIFO sample. r3 Q16 time, r4 filter bank,
	 * r5 scaled amplitude change, r6 output ring. */
	.macro pcm_pair row,left,right
	lha 0,\row(7)
	lha 9,\row-128(8)
	lwz 10,\left(6)
	lwz 11,\right(6)
	mullw 0,0,5
	mullw 9,9,5
	add 10,10,0
	add 11,11,9
	stw 10,\left(6)
	stw 11,\right(6)
	.endm
	.globl ag_blip_pcm
	.type ag_blip_pcm,@function
ag_blip_pcm:
	rlwinm 7,3,23,25,30
	rlwinm 12,3,18,14,29
	add 8,4,7
	add 6,6,12
	subf 7,7,4
	pcm_pair 128,0,60
	pcm_pair 256,4,56
	pcm_pair 384,8,52
	pcm_pair 512,12,48
	pcm_pair 640,16,44
	pcm_pair 768,20,40
	pcm_pair 896,24,36
	pcm_pair 1024,28,32
	blr
	.size ag_blip_pcm,.-ag_blip_pcm
