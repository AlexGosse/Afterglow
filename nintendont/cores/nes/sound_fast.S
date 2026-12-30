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
	.macro oscillator name,noise=0,triangle=0,ay=0
	.section .text.\name,"ax",@progbits
	.balign 4
	.globl \name
	.type \name,@function
\name:
	addi 3,3,-4
	.if \ay
	/* Sunsoft 5B (boards/69.cpp) passes timer and phase in r7:r8.
	 * Even a zero timer emits one cycle before its first toggle. */
	cmpwi 7,0
	mr 9,8
	mr 8,7
	bgt .Lready\@
	li 8,1
.Lready\@:
	.endif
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
	.elseif \ay
	cmpwi 9,0
	beq .Lsilent\@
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
	.elseif \ay
	xori 9,9,1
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
	oscillator nes_ay_tone,0,0,1

/* Namco 163, FCE Ultra boards/n106.cpp. Each output cycle sums two
 * successive half-cycles. The timer changes phase AFTER the half-cycle
 * that sees zero, so an even timer splits an output between two samples.
 * r3 wave, r4 cycles, r5 IRAM, r6 controls, r7 phase, r8 timer.
 * Return phase:timer in r3:r4. The controls are frequency, phase limit,
 * volume, starting nibble and timer period, in that order. */
	.macro n163_sample dest
	lwz 11,12(6)
	srwi 12,7,17
	lwz 0,8(6)
	add 11,11,12
	rlwinm 12,11,31,25,31
	rlwinm 11,11,2,29,29
	lbzx 12,5,12
	srw 12,12,11
	clrlwi 12,12,28
	mullw 12,12,0
	srwi \dest,12,16
	.endm

	.section .text.nes_n163,"ax",@progbits
	.balign 4
	.globl nes_n163
	.type nes_n163,@function
nes_n163:
	addi 3,3,-4
	n163_sample 9
.Ln163_span:
	slwi 11,4,1
	cmplw 1,8,11
	mr 10,4
	bge 1,.Ln163_mix
	addi 10,8,1
	srwi 10,10,1
.Ln163_mix:
	slwi 11,10,1
	cmpwi 10,0
	subf 4,10,4
	subf 8,11,8
	beq .Ln163_clock
	slwi. 0,9,1
	mtctr 10
	beq .Ln163_skip
.Ln163_add:
	lwz 11,4(3)
	add 11,11,0
	stwu 11,4(3)
	bdnz .Ln163_add
	b .Ln163_clock
.Ln163_skip:
	slwi 11,10,2
	add 3,3,11
.Ln163_clock:
	bge 1,.Ln163_done
	lwz 11,0(6)
	lwz 12,4(6)
	cmpwi 5,8,0
	add 7,7,11
	/* A shorter waveform can leave a phase several lengths too high. */
.Ln163_wrap:
	cmplw 7,12
	blt .Ln163_fetch
	subf 7,12,7
	b .Ln163_wrap
.Ln163_fetch:
	lwz 8,16(6)
	mr 10,9
	n163_sample 9
	addi 8,8,-1
	bne 5,.Ln163_next
	lwz 11,4(3)
	add 10,10,9
	addi 4,4,-1
	add 11,11,10
	addi 8,8,-1
	stwu 11,4(3)
.Ln163_next:
	cmpwi 4,0
	bne .Ln163_span
.Ln163_done:
	mr 3,7
	mr 4,8
	blr
	.size nes_n163,.-nes_n163

/* The frame sequencer runs after all four waveform callbacks.
 * r3 ENVUNIT[3], r4 PSG, r5 lengths, r6 frequencies,
 * r7 enabled, r8 sweep counters, r9 pending reloads. */
	.macro length off,mask
	lbz 11,\off(4)
	andi. 0,11,\mask
	bne .Lhold\@
	lwz 12,\off(5)
	addic. 12,12,-1
	blt .Lhold\@
	stw 12,\off(5)
.Lhold\@:
	.endm

	.macro sweep ch,off
	lbz 11,\ch(8)
	addic. 11,11,-1
	ble .Lexpired\ch
	lbz 12,\ch(9)
	cmpwi 12,0
	bne .Lreload\ch
	stb 11,\ch(8)
.Lnext\ch:
	.endm

	.macro sweep_update ch,off
.Lexpired\ch:
	lbz 12,1+\off(4)
	andi. 10,12,7
	beq .Lreset\@
	lbz 11,\ch(7)
	cmpwi 11,0
	beq .Lreset\@
	lwz 11,\off(6)
	cmpwi 11,8
	blt .Lreset\@
	srw 10,11,10
	andi. 0,12,8
	beq .Lpositive\@
	subf 11,10,11
	.if \ch == 0
	addi 11,11,-1
	.endif
	b .Lfreq\@
.Lpositive\@:
	add 11,11,10
	cmpwi 11,2048
	bge .Lreset\@
.Lfreq\@:
	stw 11,\off(6)
	b .Lreset\@
.Lreload\ch:
	lbz 12,1+\off(4)
.Lreset\@:
	rlwinm 11,12,28,29,31
	li 0,0
	addi 11,11,1
	stb 0,\ch(9)
	stb 11,\ch(8)
	b .Lnext\ch
	.endm

	.macro envelope off
	lbz 12,2+\off(3)
	addic. 12,12,-1
	ble .Ldecay\off
.Lsave\off:
	stb 12,2+\off(3)
	.endm

	.macro env_drop off
	lbz 11,3+\off(3)
	cmpwi 11,0
	bne .Ldrop\@
	lbz 12,1+\off(3)
	andi. 12,12,2
	beq .Ldivider\@
.Ldrop\@:
	addi 11,11,-1
	clrlwi 11,11,28
	stb 11,3+\off(3)
.Ldivider\@:
	.endm

	.macro env_update off
.Ldecay\off:
	env_drop \off
	lbz 12,\off(3)
	addi 12,12,1
	b .Lsave\off
	.endm

	.macro env_restart off,flag
	cmpwi \flag,0
	beq .Lkeep\@
	li 12,15
	stw 0,4+\off(3)
	stb 12,3+\off(3)
	b .LreloadCounter\@
.Lkeep\@:
	lbz 12,2+\off(3)
	addic. 12,12,-1
	bgt .LsaveCounter\@
	env_drop \off
.LreloadCounter\@:
	lbz 12,\off(3)
	addi 12,12,1
.LsaveCounter\@:
	stb 12,2+\off(3)
	.endm

	.section .text.nes_frame_tick,"ax",@progbits
	.balign 4
	.globl nes_frame_tick
	.type nes_frame_tick,@function
nes_frame_tick:
	length 8,128
	length 12,32
	length 0,32
	sweep 0,0
	length 4,32
	sweep 1,4
	.globl nes_frame_envelopes
	.type nes_frame_envelopes,@function
nes_frame_envelopes:
	lwz 9,4(3)
	lwz 10,12(3)
	lwz 11,20(3)
	or 0,9,10
	or. 0,0,11
	bne .Lrestarts
	envelope 0
	envelope 8
	envelope 16
	blr
	/* Keep ordinary divider ticks straight-line. The rarer reload and
	 * decay paths rejoin at each channel's counter store. */
	sweep_update 0,0
	sweep_update 1,4
.Lrestarts:
	/* Process the flag in r11 first, before using r11 for decay. */
	li 0,0
	env_restart 16,11
	env_restart 8,10
	env_restart 0,9
	blr
	env_update 0
	env_update 8
	env_update 16
	.size nes_frame_envelopes,.-nes_frame_envelopes
	.size nes_frame_tick,.-nes_frame_tick
#endif
