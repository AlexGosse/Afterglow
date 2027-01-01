/* u32 FatMap_Run(const u32 *entry, u32 count, u32 first)
 * How many of the entries are first, first + 1, and so on. GPLv2.
 *
 * The table is little endian and this processor runs big endian. Instead of
 * turning every entry around, this turns the number around and counts in its
 * upper byte, and begins anew when that is full. */
	.arm
	.text
	.globl	FatMap_Run
	.type	FatMap_Run, %function
	.align	5
FatMap_Run:
	stmfd	sp!, {r4-r11, lr}
	mov	r12, r0
1:	rsb	lr, r2, #0		@ until the lowest byte is full
	and	lr, lr, #0xFF
	cmp	lr, #0
	moveq	lr, #0x100
	cmp	lr, r1
	movhi	lr, r1
	cmp	lr, #0
	beq	9f
	sub	r1, r1, lr
	add	r2, r2, lr		@ what comes after that
	sub	r11, r2, lr
	eor	r3, r11, r11, ror #16	@ turned around
	bic	r3, r3, #0x00FF0000
	mov	r11, r11, ror #8
	eor	r11, r11, r3, lsr #8
2:	subs	lr, lr, #8
	blt	4f
	ldmia	r0!, {r3-r10}
	cmp	r3, r11
	add	r3, r11, #0x01000000
	cmpeq	r4, r3
	add	r3, r3, #0x01000000
	cmpeq	r5, r3
	add	r3, r3, #0x01000000
	cmpeq	r6, r3
	add	r3, r3, #0x01000000
	cmpeq	r7, r3
	add	r3, r3, #0x01000000
	cmpeq	r8, r3
	add	r3, r3, #0x01000000
	cmpeq	r9, r3
	add	r3, r3, #0x01000000
	cmpeq	r10, r3
	addeq	r11, r11, #0x08000000
	beq	2b
	sub	r0, r0, #32		@ one of these eight isn't
	add	lr, lr, #8
	b	5f
4:	adds	lr, lr, #8
	beq	1b
5:	ldr	r3, [r0], #4
	cmp	r3, r11
	bne	8f
	add	r11, r11, #0x01000000
	subs	lr, lr, #1
	bne	5b
	b	1b
8:	sub	r0, r0, #4
9:	sub	r0, r0, r12
	mov	r0, r0, lsr #2
	ldmfd	sp!, {r4-r11, lr}
	bx	lr
	.size	FatMap_Run, . - FatMap_Run
