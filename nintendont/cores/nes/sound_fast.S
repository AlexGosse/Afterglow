/* FCE Ultra APU mixer for Broadway. GPL v2 or later, as in sound.cpp.
 * r3 = WaveHi, r4 = cycles, r5 = pulse table, r6 = triangle/noise/DMC table.
 * High bytes select the two nonlinear DAC values. The low halfword
 * carries expansion audio. Reuse r8 until any of these fields changes. */
#if defined(__powerpc__) && (defined(HW_RVL) || defined(GEKKO)) && !defined(AFTERGLOW_PORTABLE)
	.section .text.nes_mix_apu,"ax",@progbits
	.balign 4
	.globl nes_mix_apu
	.type nes_mix_apu,@function

	.macro mix word,cc,offset,store=stw
	beq+ \cc,1f
	rlwinm 0,\word,10,22,29
	rlwinm 4,\word,18,22,29
	lwzx 0,5,0
	lwzx 4,6,4
	clrlwi 8,\word,16
	add 8,8,0
	add 8,8,4
1:	\store 8,\offset(3)
	.endm

nes_mix_apu:
	srwi. 0,4,2
	clrlwi 7,4,30
	mtctr 0
	lwz 8,0(5)
	lwz 0,0(6)
	li 12,0
	add 8,8,0
	addi 3,3,-4
	beq .Ltail
.Lgroup:
	/* Issue all four comparisons before branching. r12 carries the last
	 * packed sample across groups. Use only volatile CR fields. */
	lwz 9,4(3)
	lwz 10,8(3)
	lwz 11,12(3)
	cmpw 0,9,12
	lwz 12,16(3)
	cmpw 1,10,9
	cmpw 5,11,10
	cmpw 6,12,11
	mix 9,0,4
	mix 10,1,8
	mix 11,5,12
	mix 12,6,16,stwu
	bdnz .Lgroup
.Ltail:
	cmpwi 7,0
	beqlr
	mtctr 7
.Lsingle:
	lwz 9,4(3)
	cmpw 9,12
	mr 12,9
	mix 9,0,4,stwu
	bdnz .Lsingle
	blr
	.size nes_mix_apu,.-nes_mix_apu

/* r3 wave, r4 cycles (>0), r5 amplitude, r6 period, r7 duty/tap/scale,
 * r8 timer, r9 phase/LFSR. Return the updated r8:r9 as a 64-bit pair.
 * Pulse, noise and triangle accumulate constant runs, including
 * silent runs that clock the oscillator without accessing the buffer. */
	.macro oscillator name,noise=0,triangle=0
	.section .text.\name,"ax",@progbits
	.balign 4
	.globl \name
	.type \name,@function
\name:
	addi 3,3,-4
	.if \triangle
	cmpwi 6,8
	blt .Lultra
	clrrwi 5,5,16
	.else
	cmpwi 6,5,0
	.endif
.Lrun\@:
	/* A transition occurs iff 1 <= timer <= remaining cycles. CR1
	 * retains that decision until the entire run has been mixed. */
	addi 0,8,-1
	cmplw 1,0,4
	mr 10,8
	bge 1,.Lpartial\@
	subf 4,8,4
	mr 8,6
	b .Lgate\@
.Lpartial\@:
	mr 10,4
	subf 8,4,8
.Lgate\@:
	.if \triangle
	cmpwi 6,5,0
	.elseif \noise
	andi. 0,9,0x4000
	bne .Lsilent\@
	.else
	cmpw 9,7
	bge .Lsilent\@
	.endif
	beq 6,.Lsilent\@
	srwi. 0,10,3
	beq .Ltail\@
	mtctr 0
.Leight\@:
	lwz 11,4(3)
	lwz 12,8(3)
	lwz 0,12(3)
	add 11,11,5
	add 12,12,5
	add 0,0,5
	stw 11,4(3)
	stw 12,8(3)
	stw 0,12(3)
	lwz 11,16(3)
	lwz 12,20(3)
	lwz 0,24(3)
	add 11,11,5
	add 12,12,5
	add 0,0,5
	stw 11,16(3)
	stw 12,20(3)
	stw 0,24(3)
	lwz 11,28(3)
	lwz 12,32(3)
	add 11,11,5
	add 12,12,5
	stw 11,28(3)
	stwu 12,32(3)
	bdnz .Leight\@
.Ltail\@:
	andi. 0,10,7
	beq .Lclock\@
	mtctr 0
.Lone\@:
	lwz 11,4(3)
	add 11,11,5
	stwu 11,4(3)
	bdnz .Lone\@
	b .Lclock\@
.Lsilent\@:
	slwi 0,10,2
	add 3,3,0
.Lclock\@:
	bge 1,.Ldone\@
	cmpwi 4,0
	.if \triangle
	/* Preserve the full step counter even as the waveform wraps.
	 * Bit 4 selects the rising half. Complement the falling half. */
	addi 9,9,1
	rlwinm 11,9,28,31,31
	addi 11,11,-1
	xor 11,9,11
	clrlwi 11,11,28
	mullw 5,11,7
	clrrwi 5,5,16
	.elseif \noise
	srw 11,9,7
	srwi 12,9,14
	xor 11,11,12
	rlwinm 9,9,1,17,30
	rlwimi 9,11,0,31,31
	.else
	addi 9,9,1
	clrlwi 9,9,29
	.endif
	bne .Lrun\@
.Ldone\@:
	mr 3,8
	mr 4,9
	blr
	.if \triangle
	/* Periods 1..7: walk the unrounded ramp directly. The two endpoints
	 * each repeat for one step as the slope changes sign. */
.Lultra:
	andi. 0,9,16
	mtctr 4
	clrrwi 10,5,16
	bne .Lcycle
	neg 7,7
.Lcycle:
	lwz 11,4(3)
	addic. 8,8,-1
	add 11,11,10
	stwu 11,4(3)
	bne .Lkeep
	addi 9,9,1
	mr 8,6
	andi. 0,9,15
	beq .Lturn
	add 5,5,7
	clrrwi 10,5,16
.Lkeep:
	bdnz .Lcycle
	b .Ldone\@
.Lturn:
	neg 7,7
	b .Lkeep
	.endif
	.size \name,.-\name
	.endm

	oscillator nes_pulse,0
	oscillator nes_noise,1
	oscillator nes_triangle,0,1
#endif
