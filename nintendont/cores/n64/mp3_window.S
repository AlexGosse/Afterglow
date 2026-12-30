/* MP3 synthesis window from Mupen64Plus RSP HLE mp3.c, GPL-2.0-or-later.
 * Copyright Bobby Smiles (2014), Richard Goedeken (2009), Hacktarux (2002).
 *
 * r3 history, r4 output, r5 coefficient table, r6 byte phase, r7 gains.
 * Process both halves together: the reverse half uses the same history
 * samples in the opposite bank order, with alternating subtraction.
 */
#ifndef AFTERGLOW_PORTABLE
	.text
	.globl n64_mp3_window
	.type n64_mp3_window,@function
n64_mp3_window:
	stwu 1,-48(1)
	.irp r,14,15,16,17,18,19,20,21,22,23
	stw \r,8+4*(\r-14)(1)
	.endr

	/* The middle output uses only the even or odd taps and a full 32-bit
	 * gain. Resolve it before reusing the phase and gain registers. */
	subf 5,6,5
	andi. 0,6,2
	addi 5,5,32
	lwz 8,0(7)
	lha 9,4(7)
	addi 10,3,512
	addi 11,5,1024
	bne 1f
	srawi 9,8,16
	addi 10,10,2
	addi 11,11,2
1:	li 12,0
	.irp i,0,4,8,12
	lha 14,\i(10)
	lha 15,\i(11)
	lha 16,16+\i(10)
	lha 17,16+\i(11)
	mullw 14,14,15
	mullw 16,16,17
	addi 14,14,0x4000
	addi 16,16,0x4000
	srawi 14,14,15
	srawi 16,16,15
	add 12,12,14
	add 12,12,16
	.endr
	mullw 12,12,8
	srawi 8,8,16
	srwi 12,12,16
	sth 12,32(4)

	/* r5 starts at table[16 - phase/2], r6 at [0x22f + 7*64 - phase/2]. */
	addi 6,5,0x7be
	addi 7,4,62
	li 0,8
	mtctr 0
.Lwindow:
	li 14,0
	li 15,0
	li 16,0
	li 17,0

	/* Each pair contributes to both the forward and reverse accumulator.
	 * Round each product independently before combining it. */
	.macro taps h,f,b,front,back
	lha 10,\h(3)
	lha 11,\f(5)
	lha 12,\b(6)
	lha 18,2+\h(3)
	lha 19,2+\f(5)
	lha 20,2+\b(6)
	mullw 21,10,11
	mullw 22,10,12
	mullw 23,18,19
	mullw 18,18,20
	addi 21,21,0x4000
	addi 22,22,0x4000
	addi 23,23,0x4000
	addi 18,18,0x4000
	srawi 21,21,15
	srawi 22,22,15
	srawi 23,23,15
	srawi 18,18,15
	add \front,\front,21
	add \back,\back,22
	add \front,\front,23
	subf \back,18,\back
	.endm
	.irp i,0,4,8,12,16,20,24,28
	taps \i,\i,64+\i,14,17
	taps 32+\i,64+\i,\i,15,16
	.endr

	/* Reference first narrows each sum to signed 16 bits, then scales
	 * by the signed upper gain half and clamps the final sample. */
	extsh 14,14
	extsh 15,15
	extsh 16,16
	extsh 17,17
	mullw 14,14,8
	mullw 15,15,8
	mullw 16,16,9
	mullw 17,17,9
	.macro store reg,disp,base
	extsh 10,\reg
	cmpw 10,\reg
	beq 1f
	srawi \reg,\reg,31
	xori \reg,\reg,32767
1:	sth \reg,\disp(\base)
	.endm
	store 14,0,4
	store 15,2,4
	store 16,0,7
	store 17,2,7
	addi 3,3,64
	addi 4,4,4
	addi 7,7,-4
	addi 5,5,128
	addi 6,6,-128
	bdnz .Lwindow

	.irp r,14,15,16,17,18,19,20,21,22,23
	lwz \r,8+4*(\r-14)(1)
	.endr
	addi 1,1,48
	blr
	.size n64_mp3_window,.-n64_mp3_window
#endif
