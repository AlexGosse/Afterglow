/* Finds the places that DoPatches() has to look at. GPLv2.
 *
 * The Wii's second processor goes through a GameCube game's whole program
 * before the game starts. Nearly every word of it is nothing to patch, so these
 * routines pass over those, and Patch.c looks at the rest as before.
 * A word too many only costs time. A word too few would change a game, so the
 * tables in PatchScan.c must know every first word that Patch.c,
 * PatchTimers.c and PatchWidescreen.c look for. */
	.arm
	.text

/* u32 PatchScan_Next(const u32 *p, const u32 *end, const u8 *low, const u8 *op)
 * The first word at p or after it that may be one of them, or end. */
	.globl	PatchScan_Next
	.type	PatchScan_Next, %function
	.align	5
PatchScan_Next:
	cmp	r0, r1
	bxcs	lr
	stmfd	sp!, {r4-r7}
	mov	r7, #0x298		@ 0x029F, the beginning of a DSP program
	orr	r7, r7, #7
	add	r6, r0, #4
	ldr	r4, [r0], #4
1:	eor	r12, r4, r4, lsr #8
	and	r12, r12, #0xFF
	ldrb	r12, [r2, r12]
	mov	r5, r4, lsr #26
	ldrb	r5, [r3, r5]
	cmp	r7, r4, lsr #16
	beq	3f
	tst	r12, r5
	bne	4f
2:	cmp	r0, r1
	ldrcc	r4, [r0], #4
	bcc	1b
	mov	r0, r1
	ldmfd	sp!, {r4-r7}
	bx	lr

	/* The word before this one is looked at together with it. */
3:	cmp	r0, r6
	subhi	r0, r0, #4
	sub	r0, r0, #4
	ldmfd	sp!, {r4-r7}
	bx	lr

	/* Only one sort needs the next word too: video modes begin with a small
	 * number, and so does nearly everything else in a game's data. */
4:	and	r12, r12, r5
	cmp	r12, #0x20
	bne	5f
	cmp	r4, #0x100
	bcs	2b
	ldrb	r12, [r0]
	cmp	r12, #2
	bne	2b
5:	sub	r0, r0, #4
	ldmfd	sp!, {r4-r7}
	bx	lr
	.size	PatchScan_Next, . - PatchScan_Next

/* const u32 *PatchScan_Lis(const u32 *p, const u32 *end)
 * The next "lis rX,0xCC00", or end. */
	.globl	PatchScan_Lis
	.type	PatchScan_Lis, %function
	.align	5
PatchScan_Lis:
	mov	r3, #0x3C000000
	orr	r3, r3, #0xCC00
	sub	r2, r1, #16
1:	cmp	r0, r2
	bhi	2f
	ldr	r12, [r0], #4
	bic	r12, r12, #0x03E00000
	bic	r12, r12, #0x001F0000
	cmp	r12, r3
	ldrne	r12, [r0], #4
	bicne	r12, r12, #0x03E00000
	bicne	r12, r12, #0x001F0000
	cmpne	r12, r3
	ldrne	r12, [r0], #4
	bicne	r12, r12, #0x03E00000
	bicne	r12, r12, #0x001F0000
	cmpne	r12, r3
	ldrne	r12, [r0], #4
	bicne	r12, r12, #0x03E00000
	bicne	r12, r12, #0x001F0000
	cmpne	r12, r3
	bne	1b
	sub	r0, r0, #4
	bx	lr
2:	cmp	r0, r1
	movcs	r0, r1
	bxcs	lr
	ldr	r12, [r0], #4
	bic	r12, r12, #0x03E00000
	bic	r12, r12, #0x001F0000
	cmp	r12, r3
	bne	2b
	sub	r0, r0, #4
	bx	lr
	.size	PatchScan_Lis, . - PatchScan_Lis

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
