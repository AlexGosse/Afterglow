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
#endif
