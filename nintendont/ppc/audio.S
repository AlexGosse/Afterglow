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
	mtctr 5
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
	blr
	.size ag_pcm_gain, .-ag_pcm_gain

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
