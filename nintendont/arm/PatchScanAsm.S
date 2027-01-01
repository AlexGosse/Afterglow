/* Finds the places that DoPatches() has to look at. GPLv2.
 *
 * The Wii's second processor goes through a GameCube game's whole program
 * before the game starts. Nearly every word of it is nothing to patch, so these
 * routines pass over those, and Patch.c looks at the rest as before.
 * A word too many only costs time. A word too few would change a game, so the
 * tables in PatchScan.c must know every first word that Patch.c,
 * PatchTimers.c and PatchWidescreen.c look for. */
	.syntax	unified
	.arm
	.text

/* u32 PatchScan_Next(const u32 *p, const u32 *end, const u8 *low, const u8 *op)
 * The first word at p or after it that may be one of them, or end. Behind the
 * 64 bytes at op lies PatchScan_Tables.Key. */
	.globl	PatchScan_Next
	.type	PatchScan_Next, %function
	.align	5

	/* To "to" when the tables say that this word needs a closer look. */
	.macro	TABLES word, to
	eor	r12, \word, \word, lsr #8
	and	r12, r12, #0xFF
	ldrb	r12, [r2, r12]
	mov	r5, \word, lsr #26
	ldrb	r5, [r3, r5]
	tst	r12, r5
	bne	\to
	.endm

	/* The closer look. r5 = what follows the word. It comes back if the word is none of them. */
	.macro	CLOSER word, behind, back
	and	r12, r12, r5
	mov	r4, \word
	sub	r5, r0, #\behind
	bl	closer
	b	\back
	.endm

PatchScan_Next:
	cmp	r0, r1
	bxcs	lr
	stmfd	sp!, {r4-r11, lr}
	add	r6, r0, #4
	sub	r7, r1, #16		@ up to here four words are left
1:	cmp	r0, r7
	bhi	2f
	ldmia	r0!, {r8-r11}
	TABLES	r8, 11f
21:	TABLES	r9, 12f
22:	TABLES	r10, 13f
23:	TABLES	r11, 14f
	b	1b
11:	CLOSER	r8, 12, 21b
12:	CLOSER	r9, 8, 22b
13:	CLOSER	r10, 4, 23b
14:	CLOSER	r11, 0, 1b
2:	add	r1, r7, #16
	cmp	r0, r1
	movcs	r0, r1
	ldmfdcs	sp!, {r4-r11, pc}
	ldr	r8, [r0], #4
	TABLES	r8, 15f
	b	2b
15:	CLOSER	r8, 0, 2b

closer:
	tst	r12, #0x20
	beq	4f
	/* Six zeros at the top. Video modes begin with a small number, and so does
	 * nearly everything else in a game's data, but 2 is in the next word. */
	cmp	r4, #0x100
	bcs	3f
	ldrb	r12, [r5]
	cmp	r12, #2
	bxne	lr
found:
	sub	r0, r5, #4
	ldmfd	sp!, {r4-r11, pc}
3:	sub	r4, r4, #0x02900000	@ 0x029F, the beginning of a DSP program
	sub	r4, r4, #0x000F0000
	cmp	r4, #0x10000
	add	r4, r4, #0x02900000
	add	r4, r4, #0x000F0000
	bcs	4f
	cmp	r5, r6			@ the word before this one is looked at together with it
	sub	r0, r5, #4
	subhi	r0, r0, #4
	ldmfd	sp!, {r4-r11, pc}
4:	mov	r12, r4, lsl #16	@ 0x6000, whatever the upper half is
	cmp	r12, #0x60000000
	beq	found
	bic	r12, r4, #0x03FC0000	@ without its two registers
	bic	r12, r12, #0x00030000
	sub	r1, r12, #0x38000000
	cmp	r1, #8
	beq	6f
	cmp	r1, #0
	beq	7f
	eor	r1, r4, r4, lsr #8
	and	r1, r1, #0xFF
	add	r1, r3, r1, lsl #2
5:	ldr	r4, [r1, #64]
	cmp	r4, #0			@ an empty place, and r12 may be 0 too
	bxeq	lr
	cmp	r4, r12
	beq	found
	add	r1, r1, #4
	b	5b
	/* "li rX,8" is in every other function. Only r0, r5 and r6 begin something,
	 * and r1 to r4 and r7 hardly ever get it. */
6:	bic	r4, r4, #0x00E00000
	cmp	r4, r12
	beq	found
	bx	lr
	/* So is "li rX,0", and it counts only with 0x9E34 as the lower half of one
	 * of the next 32 words: CheckFor() in PatchTimers.c. Melee's kernel looks at
	 * 16, the one for the other games at 32. */
7:	stmfd	sp!, {r0, r5-r11}
	mov	r1, #0x9E000000
	orr	r1, r1, #0x00340000
	teq	r1, #0			@ not equal
	.rept	4
	ldmiane	r5!, {r0, r4, r6-r11}
	.irp	word, r0, r4, r6, r7, r8, r9, r10, r11
	cmpne	r1, \word, lsl #16
	.endr
	.endr
	ldmfd	sp!, {r0, r5-r11}
	beq	found
	bx	lr
	.size	PatchScan_Next, . - PatchScan_Next

/* const u32 *PatchScan_Lis(const u32 *p, const u32 *end)
 * The next "lis rX,0xCC00", or end. */
	.globl	PatchScan_Lis
	.type	PatchScan_Lis, %function
	.align	5
PatchScan_Lis:
	stmfd	sp!, {r4-r8, lr}
	mov	r3, #0xCC000000
	sub	r2, r1, #32
1:	cmp	r0, r2
	bhi	3f
2:	ldmia	r0!, {r4-r8, r12, lr}
	cmp	r3, r4, lsl #16
	cmpne	r3, r5, lsl #16
	cmpne	r3, r6, lsl #16
	cmpne	r3, r7, lsl #16
	cmpne	r3, r8, lsl #16
	cmpne	r3, r12, lsl #16
	cmpne	r3, lr, lsl #16
	beq	4f
	cmp	r0, r2
	bls	2b
3:	cmp	r0, r1
	movcs	r0, r1
	ldmfdcs	sp!, {r4-r8, pc}
	ldr	r12, [r0], #4
	bl	5f
	b	3b
4:	sub	r0, r0, #28		@ one of these seven has the lower half
	.rept	7
	ldr	r12, [r0], #4
	bl	5f
	.endr
	b	1b
5:	bic	r12, r12, #0x03E00000
	bic	r12, r12, #0x001F0000
	sub	r12, r12, #0x3C000000
	cmp	r12, #0xCC00
	bxne	lr
	sub	r0, r0, #4
	ldmfd	sp!, {r4-r8, pc}
	.size	PatchScan_Lis, . - PatchScan_Lis

/* bool PatchScan_Length(const u32 *p, u32 size, const u32 *lengths)
 * Whether the function at p, up to its "blr", has at most size bytes, and a
 * number of words whose bit is set in lengths. */
	.globl	PatchScan_Length
	.type	PatchScan_Length, %function
	.align	5
PatchScan_Length:
	stmfd	sp!, {r4-r11, lr}
	add	r1, r0, r1
	mov	r12, r0
	ldr	r3, =0x4E800020
1:	cmp	r0, r1
	bhi	3f
	ldmia	r0!, {r4-r11}
	cmp	r3, r4
	cmpne	r3, r5
	cmpne	r3, r6
	cmpne	r3, r7
	cmpne	r3, r8
	cmpne	r3, r9
	cmpne	r3, r10
	cmpne	r3, r11
	bne	1b
	sub	r0, r0, #32
2:	ldr	r4, [r0], #4
	cmp	r4, r3
	bne	2b
	sub	r0, r0, #4
	cmp	r0, r1
	bhi	3f
	sub	r0, r0, r12
	mov	r0, r0, lsr #2
	mov	r1, r0, lsr #5
	ldr	r1, [r2, r1, lsl #2]
	and	r0, r0, #31
	mov	r0, r1, lsr r0
	and	r0, r0, #1
	ldmfd	sp!, {r4-r11, pc}
3:	mov	r0, #0
	ldmfd	sp!, {r4-r11, pc}
	.size	PatchScan_Length, . - PatchScan_Length

/* void MPattern(const u8 *data, u32 length, FuncPattern *to)
 * Counts what a function consists of, up to its "blr". Two counters of eleven
 * bits share r3, so length must be below 8188. The longest function that
 * PatchCodes.h knows has 6128 bytes. */
	.globl	MPattern
	.type	MPattern, %function
	.align	5
MPattern:
	stmfd	sp!, {r4-r10, lr}
	adr	r12, kinds
	add	r1, r0, r1		@ the last word that counts
	mov	r10, r0
	mov	r3, #0			@ loads, stores << 11
	mov	lr, #0			@ moves
	mov	r4, #0			@ calls
	mov	r5, #0			@ branches
	ldr	r9, =0x4E800020
1:	cmp	r0, r1
	bhi	3f
	ldr	r6, [r0], #4
	mov	r7, r6, lsr #24
	ldr	r7, [r12, r7, lsl #2]
	cmp	r6, r9
	beq	2f
	cmp	r7, #0
	addge	r3, r3, r7
	bge	1b
	mov	r8, r6, lsr #26
	cmp	r8, #0x12		@ b and bl, without the absolute ones
	bne	4f
	ands	r8, r6, #3
	addeq	r5, r5, #1
	cmp	r8, #1
	addeq	r4, r4, #1
	b	1b
4:	cmp	r8, #0x1F
	addeq	lr, lr, #1
	beq	1b
	mov	r8, r6, lsr #16		@ bge 4080, ble 4081, blt 4180, beq 4182
	sub	r8, r8, #0x4000
	sub	r8, r8, #0x80
	cmp	r8, #1
	bls	5f
	subs	r8, r8, #0x100
	cmpne	r8, #2
	bne	1b
5:	add	r5, r5, #1
	b	1b

2:	sub	r0, r0, #4
3:	sub	r0, r0, r10
	mov	r1, r3, lsl #21
	mov	r1, r1, lsr #21
	mov	r3, r3, lsr #11
	stmia	r2!, {r0, r1, r3, r4, r5, lr}	@ length, loads, stores, calls, branches, moves
	mov	r0, #0
	mov	r1, #0
	mov	r3, #0
	stmia	r2!, {r0, r1, r3}
	stmia	r2!, {r0, r1, r3}
	ldmfd	sp!, {r4-r10, lr}
	bx	lr
	.ltorg
	.size	MPattern, . - MPattern

	.align	5
kinds:	/* by the upper eight bits of an instruction */
	.set	LOAD, 1
	.set	STORE, 1 << 11
	.set	LOOK, 1 << 31
	.fill	0x38, 4, 0
	.word	LOAD, 0, 0, 0, LOAD, 0, 0, 0		@ 38 li, 3C lis
	.word	LOOK, LOOK, 0, 0, 0, 0, 0, 0		@ 40
	.word	LOOK, LOOK, LOOK, LOOK, 0, 0, 0, 0	@ 48
	.fill	0x2C, 4, 0				@ 50
	.word	LOOK, 0, 0, 0				@ 7C
	.word	LOAD, LOAD, LOAD, LOAD, 0, 0, 0, 0	@ 80 lwz
	.fill	8, 4, 0
	.word	STORE, STORE, STORE, STORE		@ 90 stw
	.word	STORE, STORE, STORE, STORE		@ 94 stwu
	.fill	0x68, 4, 0
