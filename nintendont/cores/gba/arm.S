/* SPDX-License-Identifier: GPL-2.0-or-later
 * Broadway ARM7TDMI interpreter for ARM code in the GBA's own memory (regions 0, 2 and 3), where sound mixers and
 * other busy loops live. Code there never uses the cartridge's prefetch queue, which leaves a fixed fetch time.
 *
 * int ag_arm_run(const ArmContext *)    1: the next event is due, 0: GBA-arm.cpp has to do the next instruction.
 * It never does half of one: whatever it leaves alone (status registers, devices, writes to the PC, pages with
 * translated Thumb code...) is found out before anything has changed.
 *
 * r14 registers   r15, r16 the two fetched instructions   r17 reg[15]      r18, r19 this code's memory and mask
 * r20 ticks       r21 next event     r22 N is its bit 31  r23 Z is its being 0      r24 C   r25 V, 0 or 1
 * r26 pages to read, masks 1024 further   r27 pages to write   r28 handlers, condition masks 1024 further
 * r29 pages with translated code   r30, r11 waits for words and for less   r31 1 + a fetch in sequence   r12 another fetch
 * r3 the instruction. Everything is called without a stack. */
	.text
	.balign	4
	.globl	ag_arm_run
	.type	ag_arm_run, @function
ag_arm_run:
	mflr	0
	stwu	1, -96(1)
	stw	0, 100(1)
	stmw	14, 24(1)
	stw	3, 8(1)
	mr	4, 3
	lwz	14, 0(4)	/* reg */
	lwz	5, 4(4)		/* cpuPrefetch */
	lwz	6, 8(4)		/* map */
	lwz	20, 12(4)	/* cpuTotalTicks */
	lwz	21, 16(4)	/* cpuNextEvent */
	lwz	7, 20(4)	/* gbaFlags */
	lwz	26, 24(4)	/* gbaReadTable */
	lwz	27, 28(4)	/* gbaWritePagePtrs */
	lwz	29, 32(4)	/* jitCache.smcPageFlags, by address */
	lwz	30, 36(4)	/* memoryWait32 */
	lwz	11, 40(4)	/* memoryWait */
	lwz	8, 44(4)	/* memoryWaitSeq32 */
	lwz	15, 0(5)
	lwz	16, 4(5)
	lwz	17, 60(14)
	lwz	20, 0(20)
	lwz	21, 0(21)
	lwz	29, 0(29)
	addi	9, 17, -4
	srwi	9, 9, 24
	stw	9, 12(1)
	slwi	10, 9, 3
	add	6, 6, 10
	lwz	18, 0(6)
	lwz	19, 4(6)
	lbzx	31, 8, 9
	lbzx	12, 30, 9
	addi	31, 31, 1
	lwz	22, 0(7)
	lwz	23, 4(7)
	lwz	24, 8(7)
	lwz	25, 12(7)
	slwi	22, 22, 31
	xori	23, 23, 1
	lis	28, arm_handlers@ha
	addi	28, 28, arm_handlers@l
	b	arm_next

.macro	rn	to
	rlwinm	\to, 3, 18, 26, 29
.endm
.macro	rd	to
	rlwinm	\to, 3, 22, 26, 29
.endm
.macro	rs	to
	rlwinm	\to, 3, 26, 26, 29
.endm
.macro	rm	to
	rlwinm	\to, 3, 2, 26, 29
.endm

/* The end of each instruction, and the start of the next. r4: its ticks. */
.macro	next
	add	20, 20, 4
	addi	17, 17, 4
	cmpw	20, 21
	mr	3, 15
	and	5, 17, 19
	bge-	arm_event
	srwi	6, 3, 28
	mr	15, 16
	cmplwi	6, 14
	rlwinm	7, 3, 14, 22, 29
	stw	17, 60(14)
	lwzx	8, 28, 7
	lwbrx	16, 18, 5
	mtctr	8
	bne-	arm_condition
	bctr
.endm
/* With this the ticks are those of a plain instruction. */
.macro	next1
	mr	4, 31
	next
.endm

arm_next:
	addi	17, 17, 4	/* one is always run, as in armExecute() */
	mr	3, 15
	and	5, 17, 19
	srwi	6, 3, 28
	mr	15, 16
	cmplwi	6, 14
	rlwinm	7, 3, 14, 22, 29
	stw	17, 60(14)
	lwzx	8, 28, 7
	lwbrx	16, 18, 5
	mtctr	8
	bne-	arm_condition
	bctr

arm_condition:
	/* N Z C V index one bit in the condition's mask */
	slwi	6, 6, 1
	cntlzw	7, 23
	addi	6, 6, 1024
	rlwinm	5, 22, 4, 28, 28
	lhzx	6, 28, 6
	rlwimi	5, 7, 29, 29, 29
	rlwimi	5, 24, 1, 30, 30
	or	5, 5, 25
	srw	6, 6, 5
	andi.	6, 6, 1
	bnectr
	next1

arm_event:
	addi	17, 17, -4
	li	3, 1
	b	arm_leave
arm_bail:
	mr	16, 15
	mr	15, 3
	addi	17, 17, -4
	li	3, 0
arm_leave:
	lwz	4, 8(1)
	lwz	5, 4(4)
	lwz	6, 48(4)	/* armNextPC */
	lwz	7, 20(4)
	lwz	8, 12(4)
	stw	15, 0(5)
	stw	16, 4(5)
	stw	17, 60(14)
	addi	9, 17, -4
	stw	9, 0(6)
	srwi	22, 22, 31
	cntlzw	23, 23
	stw	22, 0(7)
	srwi	23, 23, 5
	stw	23, 4(7)
	stw	24, 8(7)
	stw	25, 12(7)
	stw	20, 0(8)
	lwz	0, 100(1)
	lmw	14, 24(1)
	addi	1, 1, 96
	mtlr	0
	blr

/* ---------------------------------------------------- the second operand
 * r5: the value, r9: the carry that leaves the shifter, r4: ticks. The register forms come here only if the
 * bits 4 to 11 aren't all 0. */
	.balign	16
arm_shifted:
	andi.	0, 3, 16
	rm	5
	bne-	1f
	mr	4, 31
	lwzx	5, 14, 5
	rlwinm	6, 3, 25, 27, 31	/* count */
	rlwinm	0, 3, 27, 30, 31	/* kind */
	addi	7, 6, -1		/* 0 stands for 32 (LSR, ASR) */
	cmpwi	0, 2
	clrlwi	7, 7, 27
	bge	3f
	cmpwi	0, 0
	bne	2f
	subfic	7, 6, 32
	srw	9, 5, 7
	slw	5, 5, 6
	clrlwi	9, 9, 31
	blr
2:	srw	5, 5, 7
	clrlwi	9, 5, 31
	srwi	5, 5, 1
	blr
3:	bne	4f
	sraw	5, 5, 7
	clrlwi	9, 5, 31
	srawi	5, 5, 1
	blr
4:	neg	0, 6
	cmpwi	6, 0
	beq	5f
	rotlw	5, 5, 0
	srwi	9, 5, 31
	blr
5:	clrlwi	9, 5, 31
	srwi	5, 5, 1
	rlwimi	5, 24, 31, 0, 0
	blr
	/* by a register */
1:	andi.	0, 3, 128
	bne	arm_other
	rs	6
	cmpwi	5, 60
	beq-	arm_bail
	cmpwi	6, 60
	beq-	arm_bail
	lwzx	6, 14, 6
	lwzx	5, 14, 5
	addi	4, 31, 1
	clrlwi.	6, 6, 24
	rlwinm	0, 3, 27, 30, 31
	mr	9, 24
	beqlr
	cmplwi	6, 31
	addi	7, 6, -1
	bgt-	arm_bail
	cmpwi	0, 2
	bge	3b
	cmpwi	0, 0
	bne	2b
	subfic	7, 6, 32
	srw	9, 5, 7
	slw	5, 5, 6
	clrlwi	9, 9, 31
	blr

/* ---------------------------------------------------- data processing */
.macro	logical	op, form, keep, flags
	.if \keep
	rd	10
	cmpwi	10, 60
	beq-	arm_bail
	.endif
	operand	\form, \flags
	.ifnc \op,mov
	.ifnc \op,mvn
	rn	6
	lwzx	6, 14, 6
	.endif
	.endif
	.ifc \op,mov
	.else
	.ifc \op,mvn
	not	5, 5
	.else
	.ifc \op,bic
	andc	5, 6, 5
	.else
	\op	5, 6, 5
	.endif
	.endif
	.endif
	.if \keep
	stwx	5, 14, 10
	.endif
	.if \flags
	mr	24, 9
	mr	22, 5
	mr	23, 5
	.endif
	next
.endm
.macro	operand	form, carry
	.if \form
	rlwinm	0, 3, 25, 27, 30
	clrlwi	5, 3, 24
	neg	7, 0
	.if \carry
	cmpwi	0, 0
	rotlw	5, 5, 7
	mr	9, 24
	beq+	1f
	srwi	9, 5, 31
1:
	.else
	rotlw	5, 5, 7
	.endif
	mr	4, 31
	.else
	rlwinm.	0, 3, 0, 20, 27
	rm	5
	beq+	2f
	bl	arm_shifted
	b	3f
2:	lwzx	5, 14, 5
	mr	4, 31
	.if \carry
	mr	9, 24
	.endif
3:
	.endif
.endm
/* kind: 0 add, 1 subtract, 2 subtract the other way round. with: the carry goes in */
.macro	arith	kind, with, form, keep, flags
	.if \keep
	rd	10
	cmpwi	10, 60
	beq-	arm_bail
	.endif
	operand	\form, 0
	rn	6
	lwzx	6, 14, 6
	.if \kind == 2
	mr	0, 6
	mr	6, 5
	mr	5, 0
	.endif
	/* r6 and r5 in this order */
	.if \with
	addic	7, 24, -1
	.if \kind
	subfe	8, 5, 6
	.else
	adde	8, 6, 5
	.endif
	.else
	.if \flags
	.if \kind
	subfc	8, 5, 6
	.else
	addc	8, 6, 5
	.endif
	.else
	.if \kind
	subf	8, 5, 6
	.else
	add	8, 6, 5
	.endif
	.endif
	.endif
	.if \keep
	stwx	8, 14, 10
	.endif
	.if \flags
	li	24, 0
	xor	7, 6, 8
	addze	24, 24
	.if \kind
	xor	9, 6, 5
	.else
	xor	9, 5, 8
	.endif
	mr	22, 8
	and	9, 7, 9
	mr	23, 8
	srwi	25, 9, 31
	.endif
	next
.endm
.macro	logic2	name, op
	.balign	16
arm_\name\()r:	logical	\op, 0, 1, 0
	.balign	16
arm_\name\()sr:	logical	\op, 0, 1, 1
	.balign	16
arm_\name\()i:	logical	\op, 1, 1, 0
	.balign	16
arm_\name\()si:	logical	\op, 1, 1, 1
.endm
.macro	arith2	name, kind, with
	.balign	16
arm_\name\()r:	arith	\kind, \with, 0, 1, 0
	.balign	16
arm_\name\()sr:	arith	\kind, \with, 0, 1, 1
	.balign	16
arm_\name\()i:	arith	\kind, \with, 1, 1, 0
	.balign	16
arm_\name\()si:	arith	\kind, \with, 1, 1, 1
.endm
	logic2	and, and
	logic2	eor, xor
	logic2	orr, or
	logic2	mov, mov
	logic2	bic, bic
	logic2	mvn, mvn
	arith2	sub, 1, 0
	arith2	rsb, 2, 0
	arith2	add, 0, 0
	arith2	adc, 0, 1
	arith2	sbc, 1, 1
	arith2	rsc, 2, 1
	.balign	16
arm_tstsr:	logical	and, 0, 0, 1
	.balign	16
arm_tstsi:	logical	and, 1, 0, 1
	.balign	16
arm_teqsr:	logical	xor, 0, 0, 1
	.balign	16
arm_teqsi:	logical	xor, 1, 0, 1
	.balign	16
arm_cmpsr:	arith	1, 0, 0, 0, 1
	.balign	16
arm_cmpsi:	arith	1, 0, 1, 0, 1
	.balign	16
arm_cmnsr:	arith	0, 0, 0, 0, 1
	.balign	16
arm_cmnsi:	arith	0, 0, 1, 0, 1

/* ---------------------------------------------------- multiplications, and halfwords and signed bytes */
	.balign	16
arm_other:
	rlwinm.	0, 3, 27, 30, 31
	rlwinm	7, 3, 14, 22, 29	/* the row */
	bne	arm_half
	cmplwi	7, 16 * 4
	rlwinm	0, 3, 0, 9, 9		/* 4 to 7 don't exist */
	bge-	arm_bail		/* swaps */
	rlwinm	4, 3, 9, 31, 31		/* long */
	rlwinm	6, 3, 11, 31, 31	/* adds */
	cmpwi	1, 4, 0
	beq	1, 1f
	b	2f
1:	cmpwi	0, 0
	bne-	arm_bail
2:	rn	10			/* Rd, or the upper half */
	rs	7
	rm	8
	cmpwi	10, 60
	beq-	arm_bail
	lwzx	7, 14, 7
	lwzx	8, 14, 8
	srawi	9, 7, 31
	cmpwi	6, 6, 0
	xor	9, 9, 7
	add	4, 4, 6
	ori	9, 9, 1
	cntlzw	9, 9
	subfic	9, 9, 39
	srwi	9, 9, 3
	add	4, 4, 9
	add	4, 4, 12
	addi	4, 4, 1
	rd	9			/* the other Rn, or the lower half */
	mullw	5, 8, 7
	bne	1, 3f
	beq	6, 4f
	lwzx	6, 14, 9
	add	5, 5, 6
4:	stwx	5, 14, 10
	andis.	0, 3, 16
	beq	5f
	mr	22, 5
	mr	23, 5
5:	next
3:	cmpwi	9, 60
	beq-	arm_bail
	andis.	0, 3, 64
	bne	6f
	mulhwu	8, 8, 7
	b	7f
6:	mulhw	8, 8, 7
7:	beq	6, 8f
	lwzx	6, 14, 9
	lwzx	7, 14, 10
	addc	5, 5, 6
	adde	8, 8, 7
8:	stwx	5, 14, 9
	stwx	8, 14, 10
	andis.	0, 3, 16
	beq	9f
	mr	22, 8
	or	23, 8, 5
9:	next

/* r9: the address, r8: with the offset, r6: Rn, r10: Rd */
arm_half:
	rlwinm	5, 3, 28, 24, 27
	rn	6
	rlwimi	5, 3, 0, 28, 31
	andis.	0, 3, 64		/* immediate */
	lwzx	9, 14, 6
	rd	10
	bne	1f
	rm	5
	lwzx	5, 14, 5
1:	andis.	0, 3, 128		/* up */
	bne	2f
	neg	5, 5
2:	add	8, 9, 5
	cmpwi	10, 60
	beq-	arm_bail
	andis.	0, 3, 256		/* before */
	rlwinm	7, 3, 0, 10, 10		/* and written back */
	bne	3f
	cmpwi	7, 0
	lis	7, 32
	bne-	arm_bail
	b	4f
3:	mr	9, 8
	cmpwi	7, 0
	beq	5f
4:	cmpwi	6, 60
	beq-	arm_bail
5:	andis.	0, 3, 16
	rlwinm	4, 9, 10, 22, 29
	beq	6f
	add	4, 26, 4
	lwz	5, 0(4)
	lwz	0, 1024(4)
	rlwinm	4, 3, 27, 30, 31	/* 1 LDRH, 2 LDRSB, 3 LDRSH */
	cmpwi	5, 0
	cmpwi	1, 4, 2
	beql-	arm_cartridge16
	and	0, 9, 0
	beq	1, 7f
	andi.	4, 9, 1
	bne-	arm_bail
	lhbrx	5, 5, 0
	blt	1, 8f
	extsh	5, 5
	b	8f
7:	lbzx	5, 5, 0
	extsb	5, 5
8:	cmpwi	7, 0
	beq	9f
	stwx	8, 14, 6		/* first: Rd wins if they are the same */
9:	stwx	5, 14, 10
	rlwinm	0, 9, 8, 28, 31
	lbzx	4, 11, 0
	add	4, 4, 12
	addi	4, 4, 3
	next
6:	/* only STRH is one */
	rlwinm	0, 3, 27, 30, 31
	lwzx	5, 27, 4
	cmpwi	0, 1
	add	4, 26, 4
	bne-	arm_bail
	cmpwi	5, 0
	beq-	arm_bail
	rlwinm	0, 9, 22, 16, 31
	lbzx	0, 29, 0
	lwz	4, 1024(4)
	cmpwi	0, 0
	clrrwi	0, 9, 1
	bne-	arm_translated
arm_storehalf:
	and	4, 0, 4
	andis.	0, 3, 256
	beq	1f
	cmpwi	7, 0
	beq	1f
	stwx	8, 14, 6
1:	lwzx	0, 14, 10
	sthbrx	0, 5, 4
	cmpwi	7, 0
	beq	2f
	stwx	8, 14, 6
2:	rlwinm	0, 9, 8, 28, 31
	lbzx	4, 11, 0
	add	4, 4, 12
	addi	4, 4, 2
	next
/* Page 8 isn't in the table because of the clock some cartridges have. Only halfwords at C4, C6 and C8 reach it. */
arm_cartridge16:
	rlwinm	4, 9, 28, 12, 31
	cmpwi	4, 12
	beq-	arm_bail
arm_cartridge:
	srwi	4, 9, 24
	lwz	5, 36(26)
	cmpwi	4, 8
	lwz	0, 1024 + 36(26)
	bne-	arm_bail
	cmpwi	5, 0
	bnelr
	b	arm_bail
/* A page with translated code: only regions 2 and 3 have those, and the others share their flags' places. */
arm_translated:
	rlwinm	0, 9, 8, 24, 30
	cmpwi	0, 2
	clrrwi	0, 9, 1
	bne	arm_storehalf
	b	arm_bail

/* ---------------------------------------------------- words and bytes */
.macro	offset	form
	.if \form
	andi.	0, 3, 16
	rm	5
	bne-	arm_bail
	rlwinm.	0, 3, 0, 20, 27
	beq+	1f
	bl	arm_shifted
	b	2f
1:	lwzx	5, 14, 5
2:
	.else
	clrlwi	5, 3, 20
	.endif
.endm
/* before, up and written back as in the instruction */
.macro	address	form, p, u, w
	rd	10
	rn	6
	cmpwi	10, 60
	.if (\p == 0) || \w
	cmpwi	1, 6, 60
	.endif
	beq-	arm_bail
	.if (\p == 0) || \w
	beq-	1, arm_bail
	.endif
	offset	\form
	rn	6
	lwzx	9, 14, 6
	.if \u
	add	8, 9, 5
	.else
	subf	8, 5, 9
	.endif
	.if \p
	mr	9, 8
	.endif
	rlwinm	4, 9, 10, 22, 29
.endm
.macro	load	form, p, u, b, w
	address	\form, \p, \u, \w
	add	4, 26, 4
	lwz	5, 0(4)
	lwz	0, 1024(4)
	cmpwi	5, 0
	beql-	arm_cartridge
	.if \b == 0
	rlwinm	0, 0, 0, 0, 29
	.endif
	and	0, 9, 0
	.if \b
	lbzx	5, 5, 0
	.else
	rlwinm	7, 9, 3, 27, 28
	lwbrx	5, 5, 0
	neg	7, 7
	rotlw	5, 5, 7
	.endif
	rlwinm	0, 9, 8, 28, 31
	.if (\p == 0) || \w
	stwx	8, 14, 6
	.endif
	.if \b
	lbzx	4, 11, 0
	.else
	lbzx	4, 30, 0
	.endif
	stwx	5, 14, 10
	add	4, 4, 12
	addi	4, 4, 3
	next
.endm
.macro	store	form, p, u, b, w
	address	\form, \p, \u, \w
	lwzx	5, 27, 4
	rlwinm	0, 9, 22, 16, 31
	cmpwi	5, 0
	lbzx	0, 29, 0
	add	4, 26, 4
	beq-	arm_bail
	cmpwi	0, 0
	lwz	4, 1024(4)
	beq+	3f
	rlwinm	0, 9, 8, 24, 30
	cmpwi	0, 2
	beq-	arm_bail
3:	.if \b == 0
	rlwinm	4, 4, 0, 0, 29
	.endif
	and	4, 9, 4
	.if \p && \w
	stwx	8, 14, 6
	.endif
	lwzx	7, 14, 10
	.if \b
	stbx	7, 5, 4
	.else
	stwbrx	7, 5, 4
	.endif
	rlwinm	0, 9, 8, 28, 31
	.if \p == 0
	stwx	8, 14, 6
	.endif
	.if \b
	lbzx	4, 11, 0
	.else
	lbzx	4, 30, 0
	.endif
	add	4, 4, 12
	addi	4, 4, 2
	next
.endm
.altmacro
.macro	transfer	n
	.balign	16
arm_transfer_\n:
	.if ((\n) & 18) == 2		/* LDRT and STRT */
	b	arm_bail
	.elseif (\n) & 1
	load	%((\n)>>5), %((\n)>>4&1), %((\n)>>3&1), %((\n)>>2&1), %((\n)>>1&1)
	.else
	store	%((\n)>>5), %((\n)>>4&1), %((\n)>>3&1), %((\n)>>2&1), %((\n)>>1&1)
	.endif
.endm
	.set	i, 0
	.rept	64
	transfer	%i
	.set	i, i + 1
	.endr
.noaltmacro

/* ---------------------------------------------------- several registers, in regions 2 and 3 */
	.balign	16
arm_block:
	clrlwi.	10, 3, 16
	rn	6
	beq-	arm_bail
	andis.	0, 3, 64		/* the user's registers, or the PC */
	bne-	arm_bail
	andi.	0, 3, 0x8000
	bne-	arm_bail
	cmpwi	6, 60
	beq-	arm_bail
	/* count them */
	srwi	4, 10, 1
	andi.	4, 4, 0x5555
	subf	4, 4, 10
	rlwinm	5, 4, 30, 2, 31
	andi.	4, 4, 0x3333
	andi.	5, 5, 0x3333
	add	4, 4, 5
	srwi	5, 4, 4
	add	4, 4, 5
	andi.	4, 4, 0x0F0F
	srwi	5, 4, 8
	add	4, 4, 5
	clrlwi	4, 4, 27
	lwzx	9, 14, 6
	slwi	5, 4, 2			/* bytes */
	andis.	0, 3, 128
	bne	1f
	subf	8, 5, 9			/* down: r8 is the lowest and the new base */
	mr	9, 8
	andis.	0, 3, 256
	bne	2f
	addi	9, 9, 4			/* after: one word higher */
	b	2f
1:	add	8, 9, 5
	andis.	0, 3, 256
	beq	2f
	addi	9, 9, 4
2:	clrrwi	9, 9, 2			/* the first one's address */
	srwi	7, 9, 24
	addi	0, 7, -2
	cmplwi	0, 1
	bgt-	arm_bail
	slwi	0, 7, 2
	add	7, 26, 0
	lwz	7, 1024(7)
	andis.	0, 3, 16
	and	0, 9, 7
	add	0, 0, 5
	addi	0, 0, -1
	cmplw	1, 0, 7
	bgt-	1, arm_bail		/* goes over the end of the mirror */
	beq	arm_blockstore
	rlwinm	0, 9, 10, 22, 29
	lwzx	0, 26, 0
	cmpwi	0, 0
	beq-	arm_bail
	and	7, 9, 7
	add	7, 7, 0
	add	7, 7, 5
	andis.	0, 3, 32
	beq	3f
	stwx	8, 14, 6		/* a loaded one wins */
3:	lis	8, 0x8000
4:	cntlzw	5, 10
	addi	7, 7, -4
	subfic	6, 5, 31
	srw	5, 8, 5
	slwi	6, 6, 2
	andc.	10, 10, 5
	lwbrx	0, 0, 7
	stwx	0, 14, 6
	bne	4b
	li	6, 2
arm_blockticks:				/* r4 words, r6 and the next fetch */
	rlwinm	9, 9, 8, 28, 31
	lbzx	5, 30, 9
	lwz	7, 8(1)
	lwz	7, 44(7)
	lbzx	7, 7, 9
	addi	8, 4, -1
	add	6, 6, 12
	mullw	7, 7, 8
	add	4, 4, 5
	add	4, 4, 6
	add	4, 4, 7
	next
arm_blockstore:
	rlwinm	0, 9, 10, 22, 29
	lwzx	0, 27, 0
	cmpwi	0, 0
	beq-	arm_bail
	and	7, 9, 7
	add	7, 7, 0
	add	7, 7, 5
	/* not if translated code may be there */
	rlwinm	0, 9, 22, 16, 31
	lbzx	0, 29, 0
	cmpwi	0, 0
	bne-	arm_bail
	add	5, 9, 5
	addi	5, 5, -4
	rlwinm	0, 5, 22, 16, 31
	lbzx	0, 29, 0
	cmpwi	0, 0
	bne-	arm_bail
	andis.	0, 3, 32
	beq	1f
	/* written back: not if Rn is stored too, which of its values depends on its place */
	srwi	5, 6, 2
	srw	5, 10, 5
	andi.	5, 5, 1
	bne-	arm_bail
	stwx	8, 14, 6
1:	lis	8, 0x8000
2:	cntlzw	5, 10
	addi	7, 7, -4
	subfic	6, 5, 31
	srw	5, 8, 5
	slwi	6, 6, 2
	andc.	10, 10, 5
	lwzx	0, 14, 6
	stwbrx	0, 0, 7
	bne	2b
	li	6, 1
	b	arm_blockticks

/* ---------------------------------------------------- branches within the region */
	.balign	16
arm_link:
	li	9, 1
	b	1f
arm_branch:
	li	9, 0
1:	slwi	4, 3, 8
	srawi	4, 4, 6
	lwz	7, 12(1)
	add	5, 17, 4
	srwi	6, 5, 24
	rlwinm	0, 5, 0, 8, 15
	cmpw	6, 7
	addis	0, 0, -0xFF		/* the last 64 KB may run into the next region */
	bne-	arm_bail
	cmpwi	0, 0
	beq-	arm_bail
	cmpwi	9, 0
	beq	2f
	addi	7, 17, -4
	stw	7, 56(14)
2:	and	6, 5, 19
	addi	17, 5, 4
	lwbrx	15, 18, 6
	slwi	4, 31, 1
	and	6, 17, 19
	add	4, 4, 12
	lwbrx	16, 18, 6
	addi	4, 4, 1
	next
	.size	ag_arm_run, .-ag_arm_run

	.section .rodata
	.balign	32
.macro	rows	suffix
	.long	arm_and\suffix, arm_ands\suffix, arm_eor\suffix, arm_eors\suffix, arm_sub\suffix, arm_subs\suffix, arm_rsb\suffix, arm_rsbs\suffix
	.long	arm_add\suffix, arm_adds\suffix, arm_adc\suffix, arm_adcs\suffix, arm_sbc\suffix, arm_sbcs\suffix, arm_rsc\suffix, arm_rscs\suffix
	.ifc \suffix,r
	.long	arm_status, arm_tsts\suffix, arm_status, arm_teqs\suffix, arm_status, arm_cmps\suffix, arm_status, arm_cmns\suffix
	.else
	.long	arm_bail, arm_tsts\suffix, arm_bail, arm_teqs\suffix, arm_bail, arm_cmps\suffix, arm_bail, arm_cmns\suffix
	.endif
	.long	arm_orr\suffix, arm_orrs\suffix, arm_mov\suffix, arm_movs\suffix, arm_bic\suffix, arm_bics\suffix, arm_mvn\suffix, arm_mvns\suffix
.endm
arm_handlers:
	rows	r
	rows	i
	.altmacro
.macro	entry	n
	.long	arm_transfer_\n
.endm
	.set	i, 0
	.rept	64
	entry	%i
	.set	i, i + 1
	.endr
	.noaltmacro
	.rept	32
	.long	arm_block
	.endr
	.rept	16
	.long	arm_branch
	.endr
	.rept	16
	.long	arm_link
	.endr
	.rept	64
	.long	arm_bail
	.endr
	/* which of the 16 states of N Z C V pass: EQ NE CS CC MI PL VS VC HI LS GE LT GT LE AL NV */
	.short	0xF0F0, 0x0F0F, 0xCCCC, 0x3333, 0xFF00, 0x00FF, 0xAAAA, 0x5555, 0x0C0C, 0xF3F3, 0xAA55, 0x55AA, 0x0A05, 0xF5FA, 0xFFFF, 0x0000

	.text
	/* the rows of the compares without their flags: status registers and BX, or halfwords */
arm_status:
	andi.	0, 3, 0x90
	cmpwi	0, 0x90
	bne	arm_bail
	rlwinm.	0, 3, 27, 30, 31
	bne	arm_half
	b	arm_bail
