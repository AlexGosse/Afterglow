/* The menu music, see agband.c: 32 frames at a time, two values in each float register.
 * These set graphics quantization register 7 to signed 16 bits without a scale, and put back what it was. */
#define BLOCK 32
#define S16 7

.macro	s16_on	old, tmp
	mfspr	\old, 919
	lis	\tmp, 7
	ori	\tmp, \tmp, 7
	mtspr	919, \tmp
.endm
.macro	s16_off	old
	mtspr	919, \old
.endm

	.text

/* const u32 *ag_band_decode(short *to, const u8 *data, u32 nibble, int n, int *state, const u32 *table)
 * IMA ADPCM, n of them. state: value, index * 64. table: [index][code], the change << 15 | the next index * 64. */
	.globl	ag_band_decode
	.type	ag_band_decode, @function
	.balign	32
ag_band_decode:
	cmpwi	%r6, 0
	lwz	%r9, 0(%r7)		/* value */
	lwz	%r10, 4(%r7)		/* row */
	beqlr
	srwi	%r0, %r5, 1
	andi.	%r5, %r5, 1
	add	%r4, %r4, %r0
	addi	%r3, %r3, -2
	addi	%r4, %r4, -1
.macro	nibble	shift, fix
	rlwimi	%r10, %r5, \shift, 26, 29
	lwzx	%r11, %r8, %r10
	srawi	%r0, %r11, 15
	rlwinm	%r10, %r11, 0, 17, 25
	add	%r9, %r9, %r0
	extsh	%r12, %r9
	cmpw	%r12, %r9
	bne-	\fix
.endm
	beq	1f
	lbzu	%r5, 1(%r4)		/* begins in the middle of a byte */
	nibble	2, 7f
6:	sthu	%r9, 2(%r3)
	addi	%r6, %r6, -1
1:	srwi	%r0, %r6, 1
	andi.	%r6, %r6, 1		/* an odd one is left at the end */
	mtctr	%r0
	cmpwi	%r0, 0
	beq	4f
	.balign	16
3:	lbzu	%r5, 1(%r4)
	nibble	30, 8f
31:	sth	%r9, 2(%r3)
	nibble	2, 9f
32:	sthu	%r9, 4(%r3)
	bdnz	3b
4:	cmpwi	%r6, 0
	beq	5f
	lbzu	%r5, 1(%r4)
	nibble	30, 10f
33:	sthu	%r9, 2(%r3)
5:	stw	%r9, 0(%r7)
	stw	%r10, 4(%r7)
	blr
.macro	full	back
	srawi	%r9, %r9, 31
	xori	%r9, %r9, 0x7FFF
	b	\back
.endm
7:	full	6b
8:	full	31b
9:	full	32b
10:	full	33b
	.size	ag_band_decode, .-ag_band_decode

/* void ag_band_voice(float *both, float *room, const short *s, const short (*curve)[4], u32 pos, u32 step, const float *gains)
 * Adds a voice: both is left and right by turns. gains: level now, one frame later, 2 steps of it twice, left, right, room twice.
 * Two frames at a time; the sums of two are finished while the next two are read. */
	.globl	ag_band_voice
	.type	ag_band_voice, @function
	.balign	32
ag_band_voice:
	s16_on	%r12, %r0
	psq_l	%f0, 0(%r9), 0, 0	/* level */
	psq_l	%f1, 8(%r9), 0, 0	/* and its steps */
	psq_l	%f2, 16(%r9), 0, 0	/* left, right */
	psq_l	%f3, 24(%r9), 0, 0	/* room */
	addi	%r10, %r5, 4
	addi	%r11, %r6, 4
	addi	%r3, %r3, -16
	addi	%r4, %r4, -8
	rlwinm	%r9, %r7, 21, 11, 30
	rlwinm	%r0, %r7, 31, 21, 28
	psq_lx	%f4, %r5, %r9, 0, S16
	psq_lx	%f5, %r6, %r0, 0, S16
	add	%r7, %r7, %r8
	psq_lx	%f6, %r10, %r9, 0, S16
	psq_lx	%f7, %r11, %r0, 0, S16
	ps_mul	%f4, %f4, %f5
	rlwinm	%r9, %r7, 21, 11, 30
	rlwinm	%r0, %r7, 31, 21, 28
	psq_lx	%f8, %r5, %r9, 0, S16
	psq_lx	%f9, %r6, %r0, 0, S16
	ps_madd	%f4, %f6, %f7, %f4
	add	%r7, %r7, %r8
	psq_lx	%f10, %r10, %r9, 0, S16
	psq_lx	%f11, %r11, %r0, 0, S16
	ps_mul	%f8, %f8, %f9
	ps_madd	%f8, %f10, %f11, %f8
	li	%r0, BLOCK / 2 - 1
	mtctr	%r0
	.balign	16
1:	rlwinm	%r9, %r7, 21, 11, 30
	rlwinm	%r0, %r7, 31, 21, 28
	psq_lx	%f6, %r10, %r9, 0, S16
	ps_merge00 %f12, %f4, %f8
	psq_lx	%f7, %r11, %r0, 0, S16
	ps_merge11 %f13, %f4, %f8
	psq_lx	%f4, %r5, %r9, 0, S16
	add	%r7, %r7, %r8
	psq_lx	%f5, %r6, %r0, 0, S16
	rlwinm	%r9, %r7, 21, 11, 30
	rlwinm	%r0, %r7, 31, 21, 28
	ps_add	%f12, %f12, %f13
	psq_lx	%f10, %r10, %r9, 0, S16
	ps_mul	%f6, %f6, %f7
	psq_lx	%f11, %r11, %r0, 0, S16
	psq_lx	%f8, %r5, %r9, 0, S16
	ps_mul	%f12, %f12, %f0
	psq_lx	%f9, %r6, %r0, 0, S16
	ps_madd	%f4, %f4, %f5, %f6
	psq_lu	%f5, 16(%r3), 0, 0
	ps_mul	%f10, %f10, %f11
	psq_l	%f6, 8(%r3), 0, 0
	ps_madds0 %f5, %f2, %f12, %f5
	psq_lu	%f7, 8(%r4), 0, 0
	ps_madds1 %f6, %f2, %f12, %f6
	ps_madd	%f7, %f3, %f12, %f7
	psq_st	%f5, 0(%r3), 0, 0
	ps_madd	%f8, %f8, %f9, %f10
	psq_st	%f6, 8(%r3), 0, 0
	ps_add	%f0, %f0, %f1
	psq_st	%f7, 0(%r4), 0, 0
	add	%r7, %r7, %r8
	bdnz	1b
	ps_merge00 %f12, %f4, %f8
	ps_merge11 %f13, %f4, %f8
	psq_lu	%f5, 16(%r3), 0, 0
	psq_l	%f6, 8(%r3), 0, 0
	ps_add	%f12, %f12, %f13
	psq_lu	%f7, 8(%r4), 0, 0
	ps_mul	%f12, %f12, %f0
	ps_madds0 %f5, %f2, %f12, %f5
	ps_madds1 %f6, %f2, %f12, %f6
	ps_madd	%f7, %f3, %f12, %f7
	psq_st	%f5, 0(%r3), 0, 0
	psq_st	%f6, 8(%r3), 0, 0
	psq_st	%f7, 0(%r4), 0, 0
	s16_off	%r12
	blr
	.size	ag_band_voice, .-ag_band_voice

/* void ag_band_early(const float *const p[14], const float k[10])
 * The first echoes. p: what goes into the room, its place in the ring, 5 echoes, 2 for the sides, 1 for the tail, the echoes' sum
 * and the one of 73 frames ago (the right side hears the same later), then out: left and right by turns, the tail's input.
 * k: 1e-9, 5 for the echoes, 2 for the sides, 1 for the tail. */
	.globl	ag_band_early
	.type	ag_band_early, @function
	.balign	32
ag_band_early:
	stwu	%r1, -32(%r1)
	stmw	%r27, 12(%r1)
	lfs	%f0, 0(%r4)
	lfs	%f1, 4(%r4)
	lfs	%f2, 8(%r4)
	lfs	%f3, 12(%r4)
	lfs	%f4, 16(%r4)
	lfs	%f5, 20(%r4)
	lfs	%f6, 24(%r4)
	lfs	%f7, 28(%r4)
	lfs	%f8, 32(%r4)
	lwz	%r4, 0(%r3)
	lwz	%r5, 4(%r3)
	lwz	%r6, 8(%r3)
	lwz	%r7, 12(%r3)
	lwz	%r8, 16(%r3)
	lwz	%r9, 20(%r3)
	lwz	%r10, 24(%r3)
	lwz	%r11, 28(%r3)
	lwz	%r12, 32(%r3)
	lwz	%r27, 36(%r3)
	lwz	%r28, 40(%r3)
	lwz	%r29, 44(%r3)
	lwz	%r30, 48(%r3)
	lwz	%r31, 52(%r3)
	li	%r0, BLOCK / 2
	li	%r3, 0
	mtctr	%r0
	.balign	16
1:	psq_lx	%f9, %r6, %r3, 0, 0
	psq_lx	%f10, %r7, %r3, 0, 0
	psq_lx	%f11, %r11, %r3, 0, 0
	ps_mul	%f9, %f9, %f1
	psq_lx	%f12, %r12, %r3, 0, 0
	psq_lx	%f13, %r4, %r3, 0, 0
	ps_mul	%f11, %f11, %f6
	ps_madd	%f9, %f10, %f2, %f9
	psq_lx	%f10, %r8, %r3, 0, 0
	ps_add	%f13, %f13, %f0
	ps_madd	%f11, %f12, %f7, %f11
	psq_lx	%f12, %r9, %r3, 0, 0
	ps_madd	%f9, %f10, %f3, %f9
	psq_lx	%f10, %r10, %r3, 0, 0
	psq_stx	%f13, %r5, %r3, 0, 0
	psq_lx	%f13, %r27, %r3, 0, 0
	ps_madd	%f9, %f12, %f4, %f9
	psq_lx	%f12, %r29, %r3, 0, 0
	ps_mul	%f13, %f13, %f8
	ps_sub	%f12, %f12, %f11
	ps_madd	%f9, %f10, %f5, %f9
	psq_stx	%f13, %r31, %r3, 0, 0
	ps_add	%f11, %f11, %f9
	psq_stx	%f9, %r28, %r3, 0, 0
	addi	%r3, %r3, 8
	ps_merge00 %f10, %f11, %f12
	ps_merge11 %f11, %f11, %f12
	psq_st	%f10, 0(%r30), 0, 0
	psq_st	%f11, 8(%r30), 0, 0
	addi	%r30, %r30, 16
	bdnz	1b
	lmw	%r27, 12(%r1)
	addi	%r1, %r1, 32
	blr
	.size	ag_band_early, .-ag_band_early

/* void ag_band_tail(float *const line[8], float state[16], const float *tail, float *both, const float k[3])
 * Eight delay lines that feed each other. state: what the lines have let through (the highs fade first), by pairs, and the
 * lines' levels. k: .58 (kept of the state), .25 (2 of 8 lines), .6 (the level in both). */
	.globl	ag_band_tail
	.type	ag_band_tail, @function
	.balign	32
ag_band_tail:
	stwu	%r1, -176(%r1)
	stfd	%f14, 16(%r1)
	stfd	%f15, 24(%r1)
	stfd	%f16, 32(%r1)
	stfd	%f17, 40(%r1)
	stfd	%f18, 48(%r1)
	stfd	%f19, 56(%r1)
	stfd	%f20, 64(%r1)
	stfd	%f21, 72(%r1)
	stfd	%f22, 80(%r1)
	stfd	%f23, 88(%r1)
	stfd	%f24, 96(%r1)
	stfd	%f25, 104(%r1)
	stfd	%f26, 112(%r1)
	stfd	%f27, 120(%r1)
	stfd	%f28, 128(%r1)
	stfd	%f29, 136(%r1)
	stfd	%f30, 144(%r1)
	stfd	%f31, 152(%r1)
	stmw	%r27, 156(%r1)
	lfs	%f29, 0(%r7)
	lfs	%f30, 4(%r7)
	lfs	%f31, 8(%r7)
	psq_l	%f16, 0(%r4), 0, 0	/* f16 to f19: the state */
	psq_l	%f17, 8(%r4), 0, 0
	psq_l	%f18, 16(%r4), 0, 0
	psq_l	%f19, 24(%r4), 0, 0
	psq_l	%f20, 32(%r4), 0, 0	/* f20 to f23: the levels */
	psq_l	%f21, 40(%r4), 0, 0
	psq_l	%f22, 48(%r4), 0, 0
	psq_l	%f23, 56(%r4), 0, 0
	lwz	%r8, 0(%r3)
	lwz	%r9, 4(%r3)
	lwz	%r10, 8(%r3)
	lwz	%r11, 12(%r3)
	lwz	%r12, 16(%r3)
	lwz	%r29, 20(%r3)
	lwz	%r30, 24(%r3)
	lwz	%r31, 28(%r3)
	li	%r0, BLOCK / 2
	li	%r3, 0
	mtctr	%r0
	.balign	16
1:	psq_lx	%f0, %r8, %r3, 0, 0
	psq_lx	%f1, %r9, %r3, 0, 0
	psq_lx	%f2, %r10, %r3, 0, 0
	psq_lx	%f3, %r11, %r3, 0, 0
	ps_merge00 %f8, %f0, %f1
	psq_lx	%f4, %r12, %r3, 0, 0
	ps_merge11 %f0, %f0, %f1
	psq_lx	%f5, %r29, %r3, 0, 0
	ps_merge00 %f9, %f2, %f3
	psq_lx	%f6, %r30, %r3, 0, 0
	ps_madds0 %f16, %f16, %f29, %f8
	psq_lx	%f7, %r31, %r3, 0, 0
	ps_merge11 %f2, %f2, %f3
	ps_merge00 %f10, %f4, %f5
	ps_madds0 %f17, %f17, %f29, %f9
	ps_merge11 %f4, %f4, %f5
	ps_merge00 %f11, %f6, %f7
	ps_madds0 %f18, %f18, %f29, %f10
	ps_merge11 %f6, %f6, %f7
	/* the first of the two frames */
	ps_mul	%f12, %f16, %f20	/* lines 0 1 4 5 */
	ps_madds0 %f19, %f19, %f29, %f11
	ps_mul	%f13, %f17, %f21	/* lines 2 3 6 7 */
	psq_lx	%f28, %r5, %r3, 0, 0	/* into the lines, of both frames */
	ps_madd	%f12, %f18, %f22, %f12
	ps_madds0 %f24, %f16, %f29, %f0	/* f24 to f27: the state after the second */
	ps_madd	%f13, %f19, %f23, %f13
	ps_madds0 %f25, %f17, %f29, %f2
	ps_madds0 %f26, %f18, %f29, %f4
	ps_madds0 %f27, %f19, %f29, %f6
	ps_add	%f14, %f12, %f13
	ps_sub	%f15, %f12, %f13
	psq_l	%f8, 0(%r6), 0, 0
	ps_mul	%f0, %f24, %f20
	ps_mul	%f2, %f25, %f21
	ps_sum0	%f14, %f14, %f14, %f14
	psq_l	%f9, 8(%r6), 0, 0
	ps_madds0 %f15, %f15, %f31, %f8
	ps_madd	%f0, %f26, %f22, %f0
	ps_madd	%f2, %f27, %f23, %f2
	ps_muls0 %f14, %f30, %f14
	psq_st	%f15, 0(%r6), 0, 0
	ps_add	%f4, %f0, %f2
	ps_sub	%f6, %f0, %f2
	ps_merge00 %f10, %f28, %f28
	ps_merge11 %f11, %f28, %f28
	ps_sum0	%f4, %f4, %f4, %f4
	ps_sub	%f12, %f14, %f10	/* taken from lines 0 1 4 5, first frame */
	ps_add	%f13, %f14, %f10	/* and from the others */
	ps_muls0 %f4, %f30, %f4
	ps_madds0 %f6, %f6, %f31, %f9
	ps_msub	%f16, %f16, %f20, %f12
	ps_msub	%f17, %f17, %f21, %f13
	ps_sub	%f14, %f4, %f11
	ps_add	%f15, %f4, %f11
	psq_st	%f6, 8(%r6), 0, 0
	ps_msub	%f18, %f18, %f22, %f12
	ps_msub	%f19, %f19, %f23, %f13
	ps_msub	%f0, %f24, %f20, %f14
	ps_msub	%f2, %f25, %f21, %f15
	ps_msub	%f4, %f26, %f22, %f14
	ps_msub	%f6, %f27, %f23, %f15
	addi	%r6, %r6, 16
	ps_merge00 %f1, %f16, %f0
	ps_merge11 %f0, %f16, %f0
	ps_merge00 %f3, %f17, %f2
	psq_stx	%f1, %r8, %r3, 0, 0
	ps_merge11 %f2, %f17, %f2
	psq_stx	%f0, %r9, %r3, 0, 0
	ps_merge00 %f5, %f18, %f4
	psq_stx	%f3, %r10, %r3, 0, 0
	ps_merge11 %f4, %f18, %f4
	psq_stx	%f2, %r11, %r3, 0, 0
	ps_merge00 %f7, %f19, %f6
	psq_stx	%f5, %r12, %r3, 0, 0
	ps_merge11 %f6, %f19, %f6
	psq_stx	%f4, %r29, %r3, 0, 0
	ps_mr	%f16, %f24
	psq_stx	%f7, %r30, %r3, 0, 0
	ps_mr	%f17, %f25
	psq_stx	%f6, %r31, %r3, 0, 0
	ps_mr	%f18, %f26
	addi	%r3, %r3, 8
	ps_mr	%f19, %f27
	bdnz	1b
	psq_st	%f16, 0(%r4), 0, 0
	psq_st	%f17, 8(%r4), 0, 0
	psq_st	%f18, 16(%r4), 0, 0
	psq_st	%f19, 24(%r4), 0, 0
	lmw	%r27, 156(%r1)
	lfd	%f14, 16(%r1)
	lfd	%f15, 24(%r1)
	lfd	%f16, 32(%r1)
	lfd	%f17, 40(%r1)
	lfd	%f18, 48(%r1)
	lfd	%f19, 56(%r1)
	lfd	%f20, 64(%r1)
	lfd	%f21, 72(%r1)
	lfd	%f22, 80(%r1)
	lfd	%f23, 88(%r1)
	lfd	%f24, 96(%r1)
	lfd	%f25, 104(%r1)
	lfd	%f26, 112(%r1)
	lfd	%f27, 120(%r1)
	lfd	%f28, 128(%r1)
	lfd	%f29, 136(%r1)
	lfd	%f30, 144(%r1)
	lfd	%f31, 152(%r1)
	addi	%r1, %r1, 176
	blr
	.size	ag_band_tail, .-ag_band_tail

/* float ag_band_out(short *out, const float *dry, const float *wet, const float k[3], float level, float step)
 * Both together at their level, rounded off near the edge, as samples. Gives the sum of the squares before that.
 * k: 24000, .3, .7 */
	.globl	ag_band_out
	.type	ag_band_out, @function
	.balign	32
ag_band_out:
	stwu	%r1, -32(%r1)
	stfd	%f14, 16(%r1)
	stfd	%f15, 24(%r1)
	s16_on	%r12, %r0
	lfs	%f3, 0(%r6)
	lfs	%f4, 4(%r6)
	lfs	%f5, 8(%r6)
	ps_neg	%f6, %f3
	ps_sub	%f0, %f0, %f0
	fadds	%f1, %f1, %f2
	li	%r0, BLOCK / 2
	addi	%r3, %r3, -8
	mtctr	%r0
	.balign	16
1:	psq_l	%f7, 0(%r4), 0, 0
	psq_l	%f8, 0(%r5), 0, 0
	psq_l	%f9, 8(%r4), 0, 0
	psq_l	%f10, 8(%r5), 0, 0
	ps_add	%f7, %f7, %f8
	fadds	%f14, %f1, %f2
	ps_add	%f9, %f9, %f10
	addi	%r4, %r4, 16
	ps_muls0 %f7, %f7, %f1
	addi	%r5, %r5, 16
	ps_muls0 %f9, %f9, %f14
	fadds	%f1, %f14, %f2
	ps_sub	%f8, %f7, %f3
	ps_add	%f11, %f7, %f3
	ps_sub	%f10, %f9, %f3
	ps_add	%f12, %f9, %f3
	ps_sel	%f8, %f8, %f3, %f7
	ps_madd	%f0, %f7, %f7, %f0
	ps_sel	%f10, %f10, %f3, %f9
	ps_sel	%f8, %f11, %f8, %f6
	ps_muls0 %f7, %f7, %f4
	ps_sel	%f10, %f12, %f10, %f6
	ps_madd	%f0, %f9, %f9, %f0
	ps_muls0 %f9, %f9, %f4
	ps_madds0 %f7, %f8, %f5, %f7
	ps_madds0 %f9, %f10, %f5, %f9
	psq_stu	%f7, 8(%r3), 0, S16
	psq_st	%f9, 4(%r3), 0, S16
	bdnz	1b
	ps_sum0	%f1, %f0, %f0, %f0
	s16_off	%r12
	lfd	%f14, 16(%r1)
	lfd	%f15, 24(%r1)
	addi	%r1, %r1, 32
	blr
	.size	ag_band_out, .-ag_band_out
