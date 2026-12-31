/* GPL-2.0-only. Broadway EABI, integer stereo mix kernels.
 * All frame counts are signed. Even the smallest partial buffer contains
 * both channels. No FPRs, stack traffic or alignment beyond the C types.
 */
#ifndef AFTERGLOW_PORTABLE
	.text
	.balign 4
	.globl ag_pcm_gain
	.type ag_pcm_gain,@function
/* r3 = 32-bit sums, r4 = signed 16-bit PCM, r5 = frames, r6 = Q12 gain.
 * Gain is 0..4096, so each signed product fits in a word. */
ag_pcm_gain:
	cmpwi 5,0
	blelr
	andi. 0,5,3
	beq .LgainGroups
	mtctr 0
.Lgain:
	lha 7,0(4)
	lha 8,2(4)
	addi 4,4,4
	mullw 7,7,6
	mullw 8,8,6
	srawi 7,7,12
	srawi 8,8,12
	stw 7,0(3)
	stw 8,4(3)
	addi 3,3,8
	bdnz .Lgain
.LgainGroups:
	srwi. 5,5,2
	beqlr
	mtctr 5
.LgainFour:
	.irp base,0,8
	lha 7,\base(4)
	lha 8,\base+2(4)
	lha 9,\base+4(4)
	lha 10,\base+6(4)
	mullw 7,7,6
	mullw 8,8,6
	mullw 9,9,6
	mullw 10,10,6
	srawi 7,7,12
	srawi 8,8,12
	srawi 9,9,12
	srawi 10,10,12
	stw 7,2*\base(3)
	stw 8,2*\base+4(3)
	stw 9,2*\base+8(3)
	stw 10,2*\base+12(3)
	.endr
	addi 4,4,16
	addi 3,3,32
	bdnz .LgainFour
	blr
	.size ag_pcm_gain, .-ag_pcm_gain

	.balign 4
	.globl ag_pcm_ramp
	.type ag_pcm_ramp,@function
/* r3 sums, r4 PCM, r5 frames, r6 current Q24 level address, r7 target,
 * r8 signed step, r9 percent. Select direction once per block. As soon as
 * the ramp reaches its target, the remaining frames share a single gain. */
ag_pcm_ramp:
	cmpwi 5,0
	blelr
	lwz 10,0(6)
	lis 11,0x51ec
	addi 11,11,-31457  /* 0x51eb851f: divide unsigned by 100 after >>5 */
	mtctr 5
	cmpw 10,7
	beq .Lconstant
	cmpwi 8,0
	blt .Ldown
	.macro ramp name,stop
\name:
	add 10,10,8
	cmpw 10,7
	\stop .Lconstant
	srwi 12,10,12
	mullw 12,12,9
	lha 5,0(4)
	lha 0,2(4)
	mulhwu 12,12,11
	addi 4,4,4
	srwi 12,12,5
	mullw 5,5,12
	mullw 0,0,12
	srawi 5,5,12
	srawi 0,0,12
	stw 5,0(3)
	stw 0,4(3)
	addi 3,3,8
	bdnz \name
	stw 10,0(6)
	blr
	.endm
	ramp .Lup,bge
	ramp .Ldown,ble
.Lconstant:
	stw 7,0(6)
	srwi 7,7,12
	mullw 7,7,9
	mfctr 5
	mulhwu 6,7,11
	srwi 6,6,5
	b ag_pcm_gain
	.size ag_pcm_ramp, .-ag_pcm_ramp

	.balign 4
	.globl ag_pcm_pack
	.type ag_pcm_pack,@function
/* r3 = signed 16-bit PCM, r4 = 32-bit sums, r5 = frames, r6 = right first.
 * The DMA callback requests R,L. Public mixer users expect L,R. Select
 * the two store pointers once and avoid a second channel-swapping pass.
 */
ag_pcm_pack:
	cmpwi 5,0
	blelr
	mtctr 5
	slwi 6,6,1
	add 10,3,6
	xori 6,6,2
	add 11,3,6
	addi 10,10,-4
	addi 11,11,-4
.Lpack:
	lwz 7,0(4)
	lwz 8,4(4)
	addi 4,4,8
	extsh 9,7
	extsh 12,8
	cmpw 0,9,7
	cmpw 1,12,8
	beq 0,.Lleft
	/* Only overflow needs a clamp. 0 ^ 32767 or -1 ^ 32767. */
	srawi 7,7,31
	xori 7,7,32767
.Lleft:
	sthu 7,4(10)
	beq 1,.Lright
	srawi 8,8,31
	xori 8,8,32767
.Lright:
	sthu 8,4(11)
	bdnz .Lpack
	blr
	.size ag_pcm_pack, .-ag_pcm_pack
#endif
