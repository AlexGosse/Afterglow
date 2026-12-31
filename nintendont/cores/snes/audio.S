/* GPL-2.0-or-later. S-DSP BRR decoder. r3 = mirrored sample ring at
 * write position, r4 = four packed nibbles, r5 = block header. */
	.text
	.balign 4
	.globl ag_snes_brr
	.type ag_snes_brr,@function
ag_snes_brr:
	srwi 10,5,4
	cmpwi 1,10,12
	ble 1,.Lscale
	/* Ranges 13..15 yield just the sign times 2048. */
	andi. 4,4,0x8888
	li 10,9
.Lscale:
	andi. 5,5,12
	subfic 10,10,29
	cmpwi 5,5,4
	cmpwi 6,5,8
	rlwinm 6,4,16,0,3
	rlwinm 7,4,20,0,3
	rlwinm 8,4,24,0,3
	rlwinm 9,4,28,0,3
	sraw 6,6,10
	sraw 7,7,10
	sraw 8,8,10
	sraw 9,9,10
	beq .Lraw
	lha 11,22(3)
	lha 12,20(3)
	srawi 11,11,1
	srawi 12,12,1
	beq 5,.Lone
	beq 6,.Ltwo

/* Fold integral terms into each predictor before rounding. For
 * example 2*x + floor(-13*x/64) = floor(115*x/64). The second
 * predictor is independent, so the two products can overlap. */
	.macro sample val,pos,old,older,a,shift,b
	.if \a
	.if \b
	mulli 0,\older,\b
	.endif
	mulli 4,\old,\a
	.if \b
	srawi 0,0,4
	add \val,\val,0
	.endif
	srawi 4,4,\shift
	add \val,\val,4
	.if \b
	/* Only filters 2 and 3 can exceed the signed 16-bit range. */
	extsh 4,\val
	cmpw 4,\val
	beq 1f
	srawi \val,\val,31
	xori \val,\val,0x7fff
1:
	.endif
	.endif
	slwi \val,\val,1
	sth \val,\pos(3)
	sth \val,24+\pos(3)
	.if \a && (\pos != 6)
	extsh \older,\val
	srawi \older,\older,1
	.endif
	.endm

	.macro group a,shift,b
	sample 6,0,11,12,\a,\shift,\b
	sample 7,2,12,11,\a,\shift,\b
	sample 8,4,11,12,\a,\shift,\b
	sample 9,6,12,11,\a,\shift,\b
	blr
	.endm
	group 115,6,-13
.Ltwo:
	group 61,5,-15
.Lone:
	group 15,4,0
.Lraw:
	group 0,0,0
	.size ag_snes_brr,.-ag_snes_brr

/* Stereo echo and final mix for a run of unchanged DSP registers.
 * r3 RAM, r4 &echoAt, r5 mix, r6 echo, r7 stereo output, r8 room,
 * r9 run length, r10 DSP. Keep all eight FIR coefficients in registers.
 * CR1: taps 1..7 zero, CR5: all taps zero, CR6: mute clear,
 * CR7: echo writes enabled. */
	.macro coeff reg,offset
	lbz \reg,\offset(10)
	extsb \reg,\reg
	.endm
	.macro saturate reg,tmp
	extsh \tmp,\reg
	cmpw \tmp,\reg
	beq 1f
	srawi \reg,\reg,31
	xori \reg,\reg,0x7fff
1:
	.endm
	.macro tap pos,coef
	lha 10,\pos+4(9)
	lha 0,\pos+36(9)
	mullw 10,10,\coef
	mullw 0,0,\coef
	srawi 10,10,6
	srawi 0,0,6
	add 11,11,10
	add 12,12,0
	.endm
	.globl ag_snes_echo
	.type ag_snes_echo,@function
ag_snes_echo:
	cmpwi 9,0
	beqlr
	stwu 1,-80(1)
	stmw 14,8(1)
	mtctr 9
	lbz 9,0x6c(10)
	andi. 0,9,64
	cmpwi 6,0,0
	andi. 0,9,32
	cmpwi 7,0,0
	coeff 14,15
	coeff 15,31
	coeff 16,47
	coeff 17,63
	coeff 18,79
	coeff 19,95
	coeff 20,111
	coeff 21,127
	or 11,16,17
	or 12,18,19
	or 0,20,21
	or 9,15,11
	or 12,12,0
	or 9,9,12
	cmpwi 1,9,0
	or 9,9,14
	cmpwi 5,9,0
	coeff 22,12
	coeff 23,28
	coeff 24,44
	coeff 25,60
	coeff 26,13
	lbz 27,68(4)
	lhz 28,0(4)
	lhz 29,2(4)
	lbz 30,0x6d(10)
	lbz 31,0x7d(10)
	slwi 30,30,8
	rlwinm 31,31,11,17,20
	slwi 27,27,1
.LechoFrame:
	add 9,30,28
	addi 27,27,2
	clrlwi 9,9,16
	clrlwi 27,27,28
	lhbrx 11,3,9
	addi 9,9,2
	clrlwi 9,9,16
	lhbrx 12,3,9
	add 9,4,27
	extsh 11,11
	extsh 12,12
	srawi 11,11,1
	srawi 12,12,1
	sth 11,4(9)
	sth 12,36(9)
	sth 11,20(9)
	sth 12,52(9)
	beq 5,.LsilentFir
	lha 11,6(9)
	lha 12,38(9)
	mullw 11,11,14
	mullw 12,12,14
	srawi 11,11,6
	srawi 12,12,6
	beq 1,.LsingleTap
	tap 4,15
	tap 6,16
	tap 8,17
	tap 10,18
	tap 12,19
	tap 14,20
	/* The S-DSP wraps the sum of seven taps before adding the last. */
	extsh 11,11
	extsh 12,12
	tap 16,21
	saturate 11,0
	saturate 12,0
.LroundEcho:
	clrrwi 11,11,1
	clrrwi 12,12,1
.Lfeedback:
	bne 7,.Loutput
	mullw 9,11,26
	lwz 0,0(6)
	mullw 10,12,26
	srawi 9,9,7
	extsh 9,9
	add 9,9,0
	lwz 0,128(6)
	srawi 10,10,7
	extsh 10,10
	add 10,10,0
	saturate 9,0
	saturate 10,0
	add 0,30,28
	clrrwi 9,9,1
	clrrwi 10,10,1
	clrlwi 0,0,16
	sthbrx 9,3,0
	add 9,30,28
	addi 9,9,2
	clrlwi 9,9,16
	sthbrx 10,3,9
.Loutput:
	cmpwi 8,0
	beq .LnextEcho
	bne 6,.Lmuted
	lwz 9,0(5)
	lwz 10,128(5)
	mullw 11,11,24
	mullw 12,12,25
	mullw 9,9,22
	mullw 10,10,23
	srawi 11,11,7
	srawi 12,12,7
	srawi 9,9,7
	srawi 10,10,7
	add 11,11,9
	add 12,12,10
	saturate 11,0
	saturate 12,0
	sth 11,0(7)
	sth 12,2(7)
	b .LadvanceOutput
.Lmuted:
	li 0,0
	sth 0,0(7)
	sth 0,2(7)
.LadvanceOutput:
	addi 7,7,4
	addi 8,8,-1
.LnextEcho:
	cmpwi 28,0
	bne .LholdLength
	mr 29,31
.LholdLength:
	addi 28,28,4
	clrlwi 28,28,16
	cmplw 28,29
	blt .LholdOffset
	li 28,0
.LholdOffset:
	addi 5,5,4
	addi 6,6,4
	bdnz .LechoFrame
	srwi 27,27,1
	sth 28,0(4)
	sth 29,2(4)
	stb 27,68(4)
	lmw 14,8(1)
	addi 1,1,80
	blr
.LsilentFir:
	li 11,0
	li 12,0
	b .Lfeedback
.LsingleTap:
	extsh 11,11
	extsh 12,12
	b .LroundEcho
	.size ag_snes_echo,.-ag_snes_echo

/* Add one completed voice to the dry and optional echo accumulators.
 * r3 samples, r4 count, r5 mix, r6 echo or NULL, r7/r8 signed volumes.
 * Saturation must happen after each individual voice. */
	.macro accumulate base
	lwz 11,0(\base)
	lwz 12,128(\base)
	add 11,11,9
	add 12,12,10
	saturate 11,0
	saturate 12,0
	stw 11,0(\base)
	stw 12,128(\base)
	.endm
	.macro mixrun wet
3:
	lha 9,0(3)
	cmpwi 9,0
	beq 2f
	mullw 10,9,8
	mullw 9,9,7
	srawi 10,10,7
	srawi 9,9,7
	accumulate 5
	.if \wet
	accumulate 6
	.endif
2:
	addi 3,3,2
	addi 5,5,4
	.if \wet
	addi 6,6,4
	.endif
	bdnz 3b
	blr
	.endm
	.globl ag_snes_mix
	.type ag_snes_mix,@function
ag_snes_mix:
	cmpwi 4,0
	beqlr
	or. 0,7,8
	beqlr
	mtctr 4
	cmpwi 6,0
	beq .Ldry
	mixrun 1
.Ldry:
	mixrun 0
	.size ag_snes_mix,.-ag_snes_mix

/* SPC700 delay loops. r3 clocks, r4 byte counter (0 means 256),
 * r5 taken clocks (6 or 7). Return remaining clocks:counter in r3:r4.
 * Do not consume the terminating iteration, whose branch costs less. */
	.globl ag_spc_delay
	.type ag_spc_delay,@function
ag_spc_delay:
	addi 6,4,-1
	clrlwi 6,6,24
	mullw 7,6,5
	cmplw 3,7
	blt .LpartialDelay
	subf 3,7,3
	li 4,1
	blr
.LpartialDelay:
	/* clocks < 255 * 7. Rounded-up 16-bit reciprocals give exact
	 * floor division throughout that range without a hardware divide. */
	cmpwi 5,6
	li 6,10923
	beq .LdelaySix
	li 6,9363
.LdelaySix:
	mullw 6,6,3
	srwi 6,6,16
	mullw 7,6,5
	subf 4,6,4
	clrlwi 4,4,24
	subf 3,7,3
	blr
	.size ag_spc_delay,.-ag_spc_delay

/* The previous voice contributes a signed fraction of the original
 * pitch. Cap the resulting phase without changing the refill test in CR0. */
	.macro modulate_pitch
	lha 12,0(10)
	addi 10,10,2
	srawi 12,12,5
	mullw 12,12,5
	srawi 12,12,10
	add 4,4,12
	cmplwi 1,4,0x7fff
	ble 1,.LphaseOk\@
	li 4,0x7fff
.LphaseOk\@:
	.endm

/* Gaussian interpolation until the next BRR refill or envelope step.
 * r3 ring cursor, r4 phase, r5 pitch, r6 initial envelope, r7 curve,
 * r8 output, r9 positive span, r10 envelope for subsequent samples.
 * Modulated: r10 previous voice, r6 high half is the next envelope.
 * Return frames emitted in r3 and next phase + refill bit 16 in r4. */
	.macro gaussian_run name,modulated
	.globl \name
	.type \name,@function
\name:
	stwu 1,-32(1)
	stmw 28,16(1)
	.if \modulated
	stw 27,12(1)
	srwi 27,6,16
	clrlwi 6,6,16
	.endif
	mtctr 9
	mr 9,8
.Lgauss\@:
	rlwinm 11,4,21,28,30
	rlwinm 28,4,29,23,30
	add 11,3,11
	subf 12,28,7
	add 28,7,28
	lha 29,510(12)
	lha 30,1022(12)
	lha 31,512(28)
	lha 0,0(28)
	lha 12,0(11)
	lha 28,2(11)
	mullw 29,29,12
	lha 12,4(11)
	mullw 30,30,28
	lha 28,6(11)
	mullw 31,31,12
	srawi 29,29,11
	mullw 0,0,28
	srawi 30,30,11
	srawi 31,31,11
	add 29,29,30
	srawi 0,0,11
	add 29,29,31
	/* First three taps wrap, only the fourth can saturate. */
	extsh 29,29
	add 29,29,0
	saturate 29,0
	clrrwi 29,29,1
	mullw 29,29,6
	cmplwi 4,0x4000
	clrlwi 4,4,18
	.if \modulated
	mr 6,27
	.else
	mr 6,10
	.endif
	srawi 29,29,11
	add 4,4,5
	.if \modulated
	modulate_pitch
	.endif
	clrrwi 29,29,1
	sth 29,0(8)
	addi 8,8,2
	bdnzt 0,.Lgauss\@
	blt .LgaussEnd\@
	oris 4,4,1
.LgaussEnd\@:
	subf 3,9,8
	srwi 3,3,1
	.if \modulated
	lwz 27,12(1)
	.endif
	lmw 28,16(1)
	addi 1,1,32
	blr
	.size \name,.-\name
	.endm
	gaussian_run ag_snes_gauss,0
	gaussian_run ag_snes_gauss_mod,1

/* S-DSP noise, same refill boundary and return convention as Gaussian runs.
 * r3 noise samples, r4 phase, r5 pitch, r6 initial envelope, r7 output,
 * r8 positive span, r9 envelope after the first sample, optional r10 previous voice. */
	.macro noise_run name,modulated
	.globl \name
	.type \name,@function
\name:
	mtctr 8
	li 8,0
.LnoiseSample\@:
	lhzx 11,3,8
	cmplwi 4,0x4000
	clrlwi 4,4,18
	slwi 11,11,1
	add 4,4,5
	extsh 11,11
	mullw 11,11,6
	.if \modulated
	modulate_pitch
	.endif
	mr 6,9
	srawi 11,11,11
	clrrwi 11,11,1
	sthx 11,7,8
	addi 8,8,2
	bdnzt 0,.LnoiseSample\@
	blt .LnoiseEnd\@
	oris 4,4,1
.LnoiseEnd\@:
	srwi 3,8,1
	blr
	.size \name,.-\name
	.endm
	noise_run ag_snes_noise,0
	noise_run ag_snes_noise_mod,1

/* Prepare one batch. r3/r4 aligned 256-byte stereo accumulators,
 * r5 output, r6 count, r7 LFSR, r8 first tick, r9 tick period.
 * Each sample observes the LFSR before the tick. */
	.globl ag_snes_prepare
	.type ag_snes_prepare,@function
ag_snes_prepare:
	dcbz 0,3
	dcbz 0,4
	.irp off,32,64,96,128,160,192,224
	li 10,\off
	dcbz 3,10
	dcbz 4,10
	.endr
	cmplw 8,6
	bge .LnoiseConstant
	mtctr 6
	cmpwi 9,1
	beq .LnoiseFast
.LnoiseClock:
	sth 7,0(5)
	addi 5,5,2
	addic. 8,8,-1
	bge .LnoiseNext
	srwi 10,7,1
	xor 11,10,7
	addi 8,9,-1
	rlwinm 11,11,14,17,17
	or 7,10,11
.LnoiseNext:
	bdnz .LnoiseClock
	mr 3,7
	blr
.LnoiseFast:
	srwi 10,7,1
	sth 7,0(5)
	xor 11,10,7
	addi 5,5,2
	rlwinm 11,11,14,17,17
	or 7,10,11
	bdnz .LnoiseFast
	mr 3,7
	blr
.LnoiseConstant:
	mr 3,7
	srwi. 10,6,3
	beq .LnoiseTail
	mtctr 10
.LnoiseEight:
	.irp off,0,2,4,6,8,10,12,14
	sth 7,\off(5)
	.endr
	addi 5,5,16
	bdnz .LnoiseEight
.LnoiseTail:
	andi. 6,6,7
	beqlr
	mtctr 6
.LnoiseHalf:
	sth 7,0(5)
	addi 5,5,2
	bdnz .LnoiseHalf
	blr
	.size ag_snes_prepare,.-ag_snes_prepare

/* Voice envelope. r3 Voice, r4 DSP registers, r5 rate clock fired.
 * Hidden level and state advance even on a held clock. Release always
 * clocks the visible level directly, leaving the hidden value intact. */
	.globl ag_snes_env
	.type ag_snes_env,@function
ag_snes_env:
	lbz 7,11(3)
	lhz 6,6(3)
	cmpwi 7,3
	beq .LenvRelease
	lbz 9,5(4)
	andi. 0,9,128
	beq .LenvGain
	lbz 8,6(4)
	cmpwi 7,0
	srwi 8,8,5
	bne .LenvExp
	clrlwi 9,9,28
	cmpwi 9,15
	bne .LenvUp
	addi 6,6,1024
	b .LenvHidden
.LenvGain:
	lbz 9,7(4)
	srwi 8,9,5
	cmpwi 8,4
	blt .LenvDirect
	beq .LenvDown
	cmpwi 8,6
	blt .LenvExp
	beq .LenvUp
	lhz 10,8(3)
	cmplwi 10,0x600
	blt .LenvUp
	addi 6,6,8
	b .LenvHidden
.LenvDirect:
	slwi 6,9,4
	b .LenvHidden
.LenvDown:
	addi 6,6,-32
	b .LenvHidden
.LenvUp:
	addi 6,6,32
	b .LenvHidden
.LenvExp:
	addi 10,6,255
	srwi 10,10,8
	subf 6,10,6
.LenvHidden:
	sth 6,8(3)
	cmpwi 7,1
	bne .LenvClamp
	srawi 10,6,8
	cmpw 10,8
	bne .LenvClamp
	li 7,2
	stb 7,11(3)
.LenvClamp:
	cmplwi 6,0x7ff
	ble .LenvTick
	cmpwi 7,0
	srawi 10,6,31
	nor 6,10,10
	clrlwi 6,6,21
	bne .LenvTick
	li 7,1
	stb 7,11(3)
.LenvTick:
	cmpwi 5,0
	beqlr
	sth 6,6(3)
	blr
.LenvRelease:
	addic. 6,6,-8
	bge .LenvStore
	li 6,0
.LenvStore:
	sth 6,6(3)
	blr
	.size ag_snes_env,.-ag_snes_env
