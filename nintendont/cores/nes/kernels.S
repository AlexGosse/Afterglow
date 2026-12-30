/* Afterglow NES engine routines for Broadway. GPL v2 or later.
 * Derived from the FCEUX filter.cpp, sound.cpp and Afterglow NES wrapper.
 * All leaf routines use only volatile EABI registers and integer operations.
 */
#if defined(__powerpc__) && (defined(HW_RVL) || defined(GEKKO)) && !defined(AFTERGLOW_PORTABLE)

	.macro function name
	.section .text.\name,"ax",@progbits
	.balign 4
	.globl \name
	.type \name,@function
\name:
	.endm

/* Pack four 32-bit controller states, first player in the low byte.
 * In each lane, select the low bit of an opposing 0x30 or 0xc0 pair
 * when both are down, then clear both bits of that pair. */
	function nes_pack_pads
	lwz 4,0(3)
	lwz 5,4(3)
	lwz 6,8(3)
	lwz 7,12(3)
	lis 8,0x5050
	rlwimi 4,5,8,16,23
	ori 8,8,0x5050
	rlwimi 4,6,16,8,15
	rlwimi 4,7,24,0,7
	srwi 5,4,1
	and 5,5,4
	and 5,5,8
	slwi 6,5,1
	or 5,5,6
	andc 3,4,5
	blr
	.size nes_pack_pads,.-nes_pack_pads

/* r3 = word-aligned stereo buffer, r4 = mono words, r5 = sample count.
 * The wrapper truncates, rather than saturates, each sample to 16 bits. */
	function nes_stereo
	cmpwi 5,0
	blelr
	srwi. 6,5,2
	beq .Lst_tail
	mtctr 6
.Lst_four:
	lwz 6,0(4)
	lwz 7,4(4)
	lwz 8,8(4)
	lwz 9,12(4)
	rlwimi 6,6,16,0,15
	rlwimi 7,7,16,0,15
	rlwimi 8,8,16,0,15
	rlwimi 9,9,16,0,15
	stw 6,0(3)
	stw 7,4(3)
	stw 8,8(3)
	stw 9,12(3)
	addi 3,3,16
	addi 4,4,16
	bdnz .Lst_four
.Lst_tail:
	andi. 5,5,3
	beqlr
	mtctr 5
.Lst_one:
	lwz 6,0(4)
	addi 4,4,4
	rlwimi 6,6,16,0,15
	stw 6,0(3)
	addi 3,3,4
	bdnz .Lst_one
	blr
	.size nes_stereo,.-nes_stereo

/* r3 = WaveHi + current cycle, r4 = cycles, r5 = constant amplitude.
 * Pulse, triangle, noise and PCM channels share this accumulation loop. */
	function nes_add_run
	cmpwi 4,0
	blelr
	srwi. 6,4,3
	beq .Lrun_tail
	mtctr 6
.Lrun_eight:
	lwz 6,0(3)
	lwz 7,4(3)
	lwz 8,8(3)
	lwz 9,12(3)
	lwz 10,16(3)
	lwz 11,20(3)
	lwz 12,24(3)
	lwz 0,28(3)
	add 6,6,5
	add 7,7,5
	add 8,8,5
	add 9,9,5
	add 10,10,5
	add 11,11,5
	add 12,12,5
	add 0,0,5
	stw 6,0(3)
	stw 7,4(3)
	stw 8,8(3)
	stw 9,12(3)
	stw 10,16(3)
	stw 11,20(3)
	stw 12,24(3)
	stw 0,28(3)
	addi 3,3,32
	bdnz .Lrun_eight
.Lrun_tail:
	andi. 4,4,7
	beqlr
	mtctr 4
.Lrun_one:
	lwz 6,0(3)
	add 6,6,5
	stw 6,0(3)
	addi 3,3,4
	bdnz .Lrun_one
	blr
	.size nes_add_run,.-nes_add_run

/* r3 = samples, r4 = length, r5/r6 = position/delta arrays, r7 = capacity.
 * Common path: an unchanged sample needs no output pointer updates.
 * Use the byte distance from the first sample only on a transition. */
	function nes_fir_events
	li 8,0
	cmplwi 4,1
	ble .Levents_done
	lwz 9,0(3)
	mr 10,3
	addi 4,4,-1
	mtctr 4
.Levents_scan:
	lwzu 11,4(10)
	cmpw 11,9
	bne .Levents_changed
	bdnz .Levents_scan
.Levents_done:
	mr 3,8
	blr
.Levents_changed:
	cmplw 8,7
	beq .Levents_full
	subf 12,3,10
	subf 0,9,11
	srwi 12,12,2
	mr 9,11
	stw 12,0(5)
	stw 0,0(6)
	addi 5,5,4
	addi 6,6,4
	addi 8,8,1
	bdnz .Levents_scan
	b .Levents_done
.Levents_full:
	li 3,-1
	blr
	.size nes_fir_events,.-nes_fir_events

/* Two adjacent FIR windows, preserving the original per-pair >> 6.
 * r3/r5 walk the low and high ends of the sample window, r4 the
 * coefficients. Retain the previous samples for the overlapping window.
 * Spill only the two destination pointers, freeing r6/r7 for both sums.
 * Alternate register pairs so each tap's inputs feed the next tap without
 * moving them. The addressing modes also advance the three pointers. */
	.macro tap h0,l1,l0,h1
	lwzu 12,4(4)
	lwzu \h0,-4(5)
	lwzu \l1,4(3)
	add \l0,\h0,\l0
	add \h1,\l1,\h1
	mullw \l0,\l0,12
	mullw \h1,\h1,12
	srawi \l0,\l0,6
	srawi \h1,\h1,6
	add 8,8,\l0
	add 9,9,\h1
	.endm

	function nes_fir_pair
	stwu 1,-16(1)
	stw 6,8(1)
	stw 7,12(1)
	li 8,0
	li 9,0
	srwi. 12,5,1
	beq .Lpair_done
	mr 0,12
	addi 4,4,-4
	slwi 5,5,2
	add 5,3,5
	lwzu 10,4(3)
	lwzu 11,4(5)
	srwi. 12,12,2
	beq .Lpair_tail
	mtctr 12
.Lpair:
	.rept 2
	tap 6,7,10,11
	tap 11,10,7,6
	.endr
	bdnz .Lpair
.Lpair_tail:
	andi. 12,0,2
	beq .Lpair_last
	tap 6,7,10,11
	tap 11,10,7,6
.Lpair_last:
	andi. 12,0,1
	beq .Lpair_done
	tap 6,7,10,11
.Lpair_done:
	lwz 6,8(1)
	lwz 7,12(1)
	stw 8,0(6)
	stw 9,0(7)
	addi 1,1,16
	blr
	.size nes_fir_pair,.-nes_fir_pair
#endif
