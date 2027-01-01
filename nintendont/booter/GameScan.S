/* Finds the places in a Wii game's program that the last loading stage has to
 * look at. GPLv2.
 *
 * Each of these goes over a whole section, several times for every game, and
 * nearly every word of it is nothing to patch. They stop at a word that may be
 * one of those looked for, and the C code then looks at it as it always did.
 * They go in steps of four bytes from p as long as p < end, and return the
 * first place at end or after it if there is nothing. The cache is asked for
 * the next lines early, never for any behind the end. */
	.text

	/* The loop around TEST: r3 = the word's address, r8 = the word. TEST jumps
	 * to 9 when it is one. r4 and r10 are used here. */
	.macro	SCAN name, test
	.globl	\name
	.type	\name, @function
	.balign	32
\name:
	cmplw	%r3, %r4
	bgelr
	sub	%r4, %r4, %r3
	addi	%r4, %r4, 3
	srwi	%r4, %r4, 2		/* so many words */
	addi	%r3, %r3, -4
	cmplwi	%r4, 24
	blt	2f
	addi	%r10, %r4, -16
	srwi	%r10, %r10, 3
	mtctr	%r10
	slwi	%r10, %r10, 3
	sub	%r4, %r4, %r10
	li	%r10, 68
1:	dcbt	%r3, %r10
	.rept	8
	lwzu	%r8, 4(%r3)
	\test
	.endr
	bdnz	1b
2:	mtctr	%r4
3:	lwzu	%r8, 4(%r3)
	\test
	bdnz	3b
	addi	%r3, %r3, 4
9:	blr
	.size	\name, . - \name
	.endm

/* const void *GameScan_Two(const void *p, const void *end, u32 a, u32 b) */
	.macro	TWO
	cmplw	%r8, %r5
	cmplw	%cr1, %r8, %r6
	beq-	9f
	beq-	%cr1, 9f
	.endm
	SCAN	GameScan_Two, TWO

/* const void *GameScan_Four(const void *p, const void *end, u32 a, u32 b, u32 c, u32 d) */
	.macro	FOUR
	cmplw	%r8, %r5
	cmplw	%cr1, %r8, %r6
	beq-	9f
	cmplw	%cr5, %r8, %r7
	beq-	%cr1, 9f
	cmplw	%cr6, %r8, %r9
	beq-	%cr5, 9f
	beq-	%cr6, 9f
	.endm
	.globl	GameScan_Four
	.type	GameScan_Four, @function
GameScan_Four:
	mr	%r9, %r8
	b	four
	.size	GameScan_Four, . - GameScan_Four
	SCAN	four, FOUR

/* const void *GameScan_Mask(const void *p, const void *end, u32 mask, u32 value) */
	.macro	MASK
	and	%r0, %r8, %r5
	cmplw	%r0, %r6
	beq-	9f
	.endm
	SCAN	GameScan_Mask, MASK

/* const u32 *GameScan_Home(const u32 *p, const u32 *end)
 * What HomeMenu_Look() begins with: the signs of the four functions, and the
 * beginning of any function. */
	.macro	HOME
	cmplw	%r8, %r5
	rlwinm	%r0, %r8, 0, 0, 16
	cmplw	%cr1, %r8, %r6
	beq-	9f
	cmplw	%cr5, %r8, %r7
	beq-	%cr1, 9f
	cmplw	%cr6, %r8, %r9
	beq-	%cr5, 9f
	cmplw	%cr7, %r0, %r11
	beq-	%cr6, 9f
	bne+	%cr7, 8f
	lwz	%r0, 4(%r3)
	cmplw	%r0, %r12
	beq-	9f
8:
	.endm
	.globl	GameScan_Home
	.type	GameScan_Home, @function
GameScan_Home:
	lis	%r5, 0x9A3F
	ori	%r5, %r5, 0x005E
	lis	%r6, 0x801D
	ori	%r6, %r6, 0x0060
	lis	%r7, 0x3AB5
	ori	%r7, %r7, 0x0001
	lis	%r9, 0x3CA1		/* 3CA0CC01 */
	addi	%r9, %r9, -0x33FF
	lis	%r11, 0x9422		/* 94218000 */
	addi	%r11, %r11, -0x8000
	lis	%r12, 0x7C08
	ori	%r12, %r12, 0x02A6
	b	home
	.size	GameScan_Home, . - GameScan_Home
	SCAN	home, HOME

/* const u8 *GameScan_Filter(const u8 *p, const u8 *end)
 * The next byte where one of the known vertical filters may begin: the fourth
 * byte is between 12 and 22, and a zero follows the seven bytes. */
	.globl	GameScan_Filter
	.type	GameScan_Filter, @function
	.balign	32
GameScan_Filter:
	cmplw	%r3, %r4
	bgelr
	sub	%r4, %r4, %r3
	mtctr	%r4
	addi	%r3, %r3, 2
1:	lbzu	%r8, 1(%r3)
	addi	%r0, %r8, -12
	cmplwi	%r0, 10
	ble-	3f
2:	bdnz	1b
	addi	%r3, %r3, -2
	blr
3:	lbz	%r0, 4(%r3)
	cmpwi	%r0, 0
	bne+	2b
	addi	%r3, %r3, -3
	blr
	.size	GameScan_Filter, . - GameScan_Filter

/* int GameScan_Pad(const u32 *p, const u32 *end)
 * Whether the function at p is long enough to be KPADRead() and looks for
 * 0xFFFF twice. Nearly none does, so isKpadRead() needn't look at the rest. */
	.globl	GameScan_Pad
	.type	GameScan_Pad, @function
	.balign	32
GameScan_Pad:
	sub	%r4, %r4, %r3
	srawi	%r4, %r4, 2
	cmpwi	%r4, 0xC0
	blt	5f
	cmpwi	%r4, 0x340
	ble	1f
	li	%r4, 0x340
1:	addi	%r4, %r4, -2
	mtctr	%r4
	addi	%r5, %r3, 4
	lis	%r6, 0x2801		/* cmplwi rX,0xFFFF */
	addi	%r6, %r6, -1
	lis	%r11, 0x9422
	addi	%r11, %r11, -0x8000
	lis	%r12, 0x7C08
	ori	%r12, %r12, 0x02A6
	li	%r7, 0
2:	lwzu	%r8, 4(%r5)
	rlwinm	%r0, %r8, 0, 0, 16
	rlwinm	%r9, %r8, 0, 16, 10
	cmplw	%r0, %r11
	cmplw	%cr1, %r9, %r6
	beq-	6f
3:	beq-	%cr1, 7f
4:	bdnz	2b
	addi	%r5, %r5, 4
8:	sub	%r5, %r5, %r3
	cmpwi	%r5, 0xC0 * 4
	blt	5f
	cmpwi	%r7, 2
	blt	5f
	li	%r3, 1
	blr
5:	li	%r3, 0
	blr
6:	lwz	%r0, 4(%r5)
	cmplw	%r0, %r12
	beq	8b
	b	3b
7:	addi	%r7, %r7, 1
	b	4b
	.size	GameScan_Pad, . - GameScan_Pad
