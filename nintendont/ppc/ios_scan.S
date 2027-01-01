/* GPL-2.0-only. Broadway EABI.
 * Pass over the Wii's system software to the places that may have to be
 * patched at startup. The C code compares and patches there as before. Both
 * return the end when there is nothing more. The cache is asked for the next
 * lines early, never for any behind the end. */
	.text

/* const u8 *ag_find_half(const u8 *at, const u8 *end, u32 first)
 * The next place, in steps of 2 bytes, where the whole word first lies before
 * the end. at and end are multiples of 32. The upper half of first isn't 0. */
	.balign	32
	.globl	ag_find_half
	.type	ag_find_half,@function
ag_find_half:
	sub.	6,4,3
	ble	.Lnone
	srwi	6,6,5
	mtctr	6
	sub	6,6,6		/* no word before the first */
	addi	3,3,-4
1:	addi	8,3,68
	cmplw	8,4
	bge	2f
	dcbt	0,8
	/* r10 = the word that begins 2 bytes before this one */
	.macro	PLACE now, was
	lwzu	\now,4(3)
	srwi	10,\now,16
	rlwimi	10,\was,16,0,15
	cmplw	1,\now,5
	cmplw	10,5
	beq-	.Lbefore
	beqlr-	1
	.endm
2:	.rept	4
	PLACE	7,6
	PLACE	6,7
	.endr
	bdnz	1b
.Lnone:
	mr	3,4
	blr
.Lbefore:
	addi	3,3,-2
	blr
	.size	ag_find_half,.-ag_find_half

/* const u8 *ag_find_five(const u8 *at, const u8 *end, const u32 first[5])
 * The next word, in steps of 4 bytes, that is one of the five. */
	.balign	32
	.globl	ag_find_five
	.type	ag_find_five,@function
ag_find_five:
	cmplw	3,4
	bge	.Lnone
	stwu	1,-16(1)
	stw	31,12(1)
	lwz	6,0(5)
	lwz	7,4(5)
	lwz	8,8(5)
	lwz	9,12(5)
	lwz	10,16(5)
	addi	3,3,-4
	addi	4,4,-4

	.macro	WORD
	lwzu	0,4(3)
	cmplw	0,6
	cmplw	1,0,7
	cmplw	5,0,8
	cmplw	6,0,9
	cmplw	7,0,10
	beq-	.Lfive
	beq-	1,.Lfive
	beq-	5,.Lfive
	beq-	6,.Lfive
	beq-	7,.Lfive
	.endm
	addi	11,3,100	/* room for what is asked for early */
	cmplw	11,4
	bgt	5f
	sub	11,4,3
	srwi	11,11,5
	addi	11,11,-2
	mtctr	11
	li	31,68
4:	dcbt	3,31
	.rept	8
	WORD
	.endr
	bdnz	4b
5:	cmplw	3,4
	bge	6f
	WORD
	b	5b
6:	addi	3,3,4		/* = the end, which may not be a multiple of 4 away */
.Lfive:
	lwz	31,12(1)
	addi	1,1,16
	blr
	.size	ag_find_five,.-ag_find_five
