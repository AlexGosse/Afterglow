/* GPL-2.0-only. Broadway EABI.
 * u8 *ag_unpack(u8 *to, const u8 *from, const u8 *end)
 * Unpacks an LZ4 block that ends at end and returns the end of what it wrote.
 * nintendont/pack-pictures.py makes the blocks, and checks them: the data
 * isn't checked again here. Copies go in whole words, so up to 3 bytes behind
 * both ends are read or written too. */
	.text

	/* r7 bytes from r4 to r3, both move on. Uses r0, r9, r10 and r11. */
	.macro	COPY
	addi	9,7,3
	srwi	9,9,2		/* words */
	srwi.	10,9,2
	addi	4,4,-4
	addi	11,3,-4
	beq	2f
	mtctr	10
1:	.rept	4		/* one after the other: a match may begin 4 bytes back */
	lwzu	0,4(4)
	stwu	0,4(11)
	.endr
	bdnz	1b
2:	andi.	9,9,3
	beq	4f
	mtctr	9
3:	lwzu	0,4(4)
	stwu	0,4(11)
	bdnz	3b
4:
	.endm

	/* A length of 15 goes on in the next bytes, as long as they are 255. */
	.macro	LONGER reg
5:	lbz	0,0(6)
	addi	6,6,1
	cmplwi	0,255
	add	\reg,\reg,0
	beq	5b
	.endm

	.balign	32
	.globl	ag_unpack
	.type	ag_unpack,@function
ag_unpack:
	mr	6,4		/* r6 = where the block is read */
.Lnext:
	lbz	8,0(6)
	addi	6,6,1
	srwi.	7,8,4
	beq	.Lmatch
	cmplwi	7,15
	bne	6f
	LONGER	7
6:	mr	4,6
	COPY
	add	6,6,7
	add	3,3,7
.Lmatch:
	cmplw	6,5		/* the last sequence has no match */
	bge	.Ldone
	lhbrx	12,0,6
	addi	6,6,2
	clrlwi	7,8,28
	cmplwi	7,15
	bne	6f
	LONGER	7
6:	addi	7,7,4
	cmplwi	12,4
	sub	4,3,12
	blt	.Lnear
	COPY
	add	3,3,7
	b	.Lnext

	/* 1 or 2 bytes back: the same word again and again. 3: byte by byte. */
.Lnear:
	cmplwi	12,2
	bgt	.Lthree
	lbz	0,0(4)
	lbz	9,-1(3)		/* the same byte when it is 1 back */
	rlwimi	9,0,8,16,23
	rlwimi	9,9,16,0,15
	addi	10,7,3
	srwi	10,10,2
	mtctr	10
	addi	11,3,-4
7:	stwu	9,4(11)
	bdnz	7b
	add	3,3,7
	b	.Lnext
.Lthree:
	mtctr	7
8:	lbz	0,-3(3)
	stb	0,0(3)
	addi	3,3,1
	bdnz	8b
	b	.Lnext
.Ldone:
	blr
	.size	ag_unpack,.-ag_unpack
