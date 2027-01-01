/* GPL-2.0-only. Broadway EABI.
 * Large pieces of memory for keep.c, a cache line at a time. Addresses and
 * sizes are multiples of 32, and sizes aren't 0. What is written goes to
 * memory at once and doesn't stay in the cache. */
	.text

/* Two sums over eight words: r6 of the words, r7 of r6 after each of them. */
	.macro	SUM
	add	6,6,8
	add	7,7,6
	add	6,6,9
	add	7,7,6
	add	6,6,10
	add	7,7,6
	add	6,6,11
	add	7,7,6
	.endm

/* void ag_copy_sum(void *to, const void *from, u32 size, u32 sums[2])
 * The two don't overlap. */
	.balign	32
	.globl	ag_copy_sum
	.type	ag_copy_sum,@function
ag_copy_sum:
	stwu	1,-16(1)
	srwi	5,5,5
	mtctr	5
	stw	6,8(1)
	stw	31,12(1)
	li	6,0
	li	7,0
	li	31,96
1:	dcbt	4,31
	dcbz	0,3
	lwz	8,0(4)
	lwz	9,4(4)
	lwz	10,8(4)
	lwz	11,12(4)
	stw	8,0(3)
	stw	9,4(3)
	stw	10,8(3)
	stw	11,12(3)
	SUM
	lwz	8,16(4)
	lwz	9,20(4)
	lwz	10,24(4)
	lwz	11,28(4)
	stw	8,16(3)
	stw	9,20(3)
	stw	10,24(3)
	stw	11,28(3)
	SUM
	dcbf	0,3
	addi	4,4,32
	addi	3,3,32
	bdnz	1b
	sync
	lwz	31,12(1)
	lwz	5,8(1)
	addi	1,1,16
	stw	6,0(5)
	stw	7,4(5)
	blr
	.size	ag_copy_sum,.-ag_copy_sum

/* void ag_sum(const void *from, u32 size, u32 sums[2]) */
	.balign	32
	.globl	ag_sum
	.type	ag_sum,@function
ag_sum:
	srwi	4,4,5
	mtctr	4
	li	6,0
	li	7,0
	li	4,96
1:	dcbt	3,4
	lwz	8,0(3)
	lwz	9,4(3)
	lwz	10,8(3)
	lwz	11,12(3)
	SUM
	lwz	8,16(3)
	lwz	9,20(3)
	lwz	10,24(3)
	lwz	11,28(3)
	SUM
	addi	3,3,32
	bdnz	1b
	stw	6,0(5)
	stw	7,4(5)
	blr
	.size	ag_sum,.-ag_sum

/* void ag_clear(void *to, u32 size)
 * Without reading what is there first, as memset() makes the cache do. */
	.balign	32
	.globl	ag_clear
	.type	ag_clear,@function
ag_clear:
	srwi	4,4,5
	mtctr	4
1:	dcbz	0,3
	dcbf	0,3
	addi	3,3,32
	bdnz	1b
	sync
	blr
	.size	ag_clear,.-ag_clear

/* u32 ag_ahead_sum(const void *data, u32 size)
 * AheadDataSum() in Ahead.h, without waiting for each cache line. */
	.balign	32
	.globl	ag_ahead_sum
	.type	ag_ahead_sum,@function
ag_ahead_sum:
	srwi.	5,4,5
	beq	2f
	mtctr	5
	li	5,96
1:	dcbt	3,5
	rotlwi	4,4,1
	lwz	6,0(3)
	lwz	7,4(3)
	lwz	8,8(3)
	lwz	9,12(3)
	xor	6,6,7
	lwz	10,16(3)
	xor	8,8,9
	lwz	11,20(3)
	xor	6,6,8
	lwz	12,24(3)
	xor	10,10,11
	lwz	0,28(3)
	xor	6,6,10
	xor	12,12,0
	xor	6,6,12
	addi	3,3,32
	add	4,4,6
	bdnz	1b
2:	mr	3,4
	blr
	.size	ag_ahead_sum,.-ag_ahead_sum
