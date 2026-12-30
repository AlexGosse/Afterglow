/* GPL-2.0-or-later. Big-endian SNES scanline compositing on Wii Broadway.
 * Leaf calls use only volatile CR fields (0,1,5,6,7), CTR and the saved
 * GPRs below. No floating-point state or external pointers are retained. */
	.text
	.balign 4

/* r11 = main, r12 = second RGB555, r28 = halve, CR6.eq = add.
 * Scratch r0,r29,r30. The carry and borrow sentinels in r24 isolate
 * all three five-bit channels without a table or per-channel branches. */
	.macro blend555
	xor 0,11,12
	cmpwi 28,0
	bne 6,.Lminus\@
	beq .Lplus\@
	andi. 0,0,0x7bde
	and 11,11,12
	srwi 0,0,1
	add 11,11,0
	b .Ldone\@
.Lplus\@:
	andi. 0,0,0x0421
	add 11,11,12
	subf 29,0,11
	and 29,29,24
	srwi 30,29,5
	subf 11,29,11
	subf 29,30,29
	or 11,11,29
	b .Ldone\@
.Lminus\@:
	and 0,0,24
	subf 11,12,11
	add 11,11,24
	subf 29,0,11
	and 29,29,24
	srwi 30,29,5
	subf 11,29,11
	subf 29,30,29
	and 11,11,29
	beq .Ldone\@
	andi. 11,11,0x7bde
	srwi 11,11,1
.Ldone\@:
	.endm

	.macro line_begin count
	stwu 1,-48(1)
	stmw 24,16(1)
	li 24,0
	ori 24,24,0x8420
	li 0,\count
	mtctr 0
	.endm
	.macro line_end
	lmw 24,16(1)
	addi 1,1,48
	blr
	.endm

/* r3 output, r4 main indices, r5 sub indices, r6 layers, r7 palette,
 * r8 fixed RGB555, r9 layer mask, r10 sub/half/minus in bits 0..2.
 * The mask is replicated, so a matching four-byte group and the C
 * per-pixel test both reduce to a single byte AND. */
	.globl ag_snes_math
	.type ag_snes_math,@function
ag_snes_math:
	line_begin 64
	andi. 0,10,1
	cmpwi 5,0,0
	andi. 0,10,4
	cmpwi 6,0,0
	andi. 10,10,2
.Lmath:
	lwz 26,0(6)
	lwz 25,0(4)
	and. 26,26,9
	bne .Lmixed
	/* Four consecutive pixels without math. */
	rlwinm 27,25,9,23,30
	rlwinm 28,25,17,23,30
	rlwinm 29,25,25,23,30
	rlwinm 30,25,1,23,30
	lhzx 27,7,27
	lhzx 28,7,28
	lhzx 29,7,29
	lhzx 30,7,30
	sth 27,0(3)
	sth 28,2(3)
	sth 29,4(3)
	sth 30,6(3)
	b .LnextGroup
.Lmixed:
	.macro math_pixel offset,rotation
	rlwinm 11,25,\rotation+1,23,30
	rlwinm. 0,26,\rotation,24,31
	lhzx 11,7,11
	beq .Lwrite\@
	mr 12,8
	mr 28,10
	beq 5,.Lblend\@
	lbz 0,\offset(5)
	cmpwi 0,0
	bne .Lsub\@
	li 28,0
	b .Lblend\@
.Lsub\@:
	slwi 0,0,1
	lhzx 12,7,0
.Lblend\@:
	blend555
.Lwrite\@:
	sth 11,2*\offset(3)
	.endm
	math_pixel 0,8
	math_pixel 1,16
	math_pixel 2,24
	math_pixel 3,0
.LnextGroup:
	addi 4,4,4
	addi 5,5,4
	addi 6,6,4
	addi 3,3,8
	bdnz .Lmath
	line_end
	.size ag_snes_math,.-ag_snes_math

/* r3..r8 as above, r9 optional window, r10 = $2131 | ($2130 << 8)
 * | (direct << 16) | (wide << 17). Window selectors are two-bit
 * masks, bit 0 outside and bit 1 inside. A clipped main pixel cannot
 * halve. Wide lines write the sub colour before each main pixel. */
	.globl ag_snes_slow
	.type ag_snes_slow,@function
ag_snes_slow:
	line_begin 256
	andi. 0,10,0x200
	cmpwi 5,0,0
	andi. 0,10,0x80
	cmpwi 6,0,0
	andis. 0,10,2
	cmpwi 7,0,0
	andis. 0,10,1
	cmpwi 1,0,0
	andi. 25,10,63
.Lslow:
	li 31,1
	cmpwi 9,0
	beq .Loutside
	lbz 0,0(9)
	addi 9,9,1
	cmpwi 0,0
	beq .Loutside
	li 31,2
.Loutside:
	lbz 27,0(5)
	lbz 26,0(6)
	slwi 0,27,1
	lhzx 12,7,0
	beq 7,.Lnarrow
	sth 12,0(3)
	addi 3,3,2
.Lnarrow:
	li 11,0
	slwi 0,31,14
	and. 0,10,0
	li 28,0
	bne .Lclip
	andi. 28,10,64
	lbz 11,0(4)
	beq 1,.Lindexed
	cmpwi 26,1
	bne .Lindexed
	/* direct(c) with turn() folded into the three rotates */
	rlwinm 0,11,12,17,19
	rlwimi 0,11,4,22,24
	rlwimi 0,11,29,27,28
	mr 11,0
	b .Lclip
.Lindexed:
	slwi 11,11,1
	lhzx 11,7,11
.Lclip:
	and. 0,26,25
	beq .Lstore
	slwi 0,31,12
	and. 0,10,0
	bne .Lstore
	beq 5,.Lfixed
	cmpwi 27,0
	bne .Lcombine
	li 28,0
	bne 7,.Lcombine
.Lfixed:
	mr 12,8
.Lcombine:
	blend555
.Lstore:
	sth 11,0(3)
	addi 3,3,2
	addi 4,4,1
	addi 5,5,1
	addi 6,6,1
	bdnz .Lslow
	line_end
	.size ag_snes_slow,.-ag_snes_slow

/* r3 output, r4 dots (256 or 512), r5 brightness, r6 cached LUT,
 * r7 previous level. For n <= 472, floor(n*2185/32768) = floor(n/15). */
	.globl ag_snes_dim
	.type ag_snes_dim,@function
ag_snes_dim:
	lwz 8,0(7)
	cmpw 8,5
	beq .Lapply
	li 8,32
	mtctr 8
	li 8,0
	li 9,7
.Llut:
	mulli 10,9,2185
	add 9,9,5
	srwi 10,10,15
	stbx 10,6,8
	addi 8,8,1
	bdnz .Llut
	stw 5,0(7)
.Lapply:
	srwi 4,4,2
	mtctr 4
.Ldim:
	.irp off,0,2,4,6
	lhz 8,\off(3)
	rlwinm 9,8,22,27,31
	rlwinm 10,8,27,27,31
	rlwinm 11,8,0,27,31
	lbzx 9,6,9
	lbzx 10,6,10
	lbzx 11,6,11
	rlwimi 11,9,10,17,21
	rlwimi 11,10,5,22,26
	sth 11,\off(3)
	.endr
	addi 3,3,8
	bdnz .Ldim
	blr
	.size ag_snes_dim,.-ag_snes_dim

/* r3 width*, r4 height*, r5 output, r6 per-line flags, r7 overscan,
 * r8 interlaced, r9 odd field, r10 anyWide. Expand backwards in place
 * and leave lines already 512 dots (including blank lines) untouched. */
	.globl ag_snes_finish
	.type ag_snes_finish,@function
ag_snes_finish:
	cmpwi 7,0
	li 7,224
	beq .Llines
	li 7,239
.Llines:
	slw 0,7,8
	stw 0,0(4)
	li 0,256
	slw 0,0,10
	stw 0,0(3)
	cmpwi 10,0
	beqlr
	and 9,9,8
	slwi 9,9,10
	add 5,5,9
	li 11,1024
	slw 8,11,8
.Lrow:
	lbz 0,0(6)
	cmpwi 0,0
	bne .Lnext
	addi 9,5,512
	addi 10,5,1024
	li 11,32
	mtctr 11
.Lexpand:
	.irp off,2,4,6,8,10,12,14,16
	lhz 11,-\off(9)
	rlwimi 11,11,16,0,15
	stw 11,-2*\off(10)
	.endr
	addi 9,9,-16
	addi 10,10,-32
	bdnz .Lexpand
.Lnext:
	addi 6,6,1
	add 5,5,8
	addic. 7,7,-1
	bne .Lrow
	blr
	.size ag_snes_finish,.-ag_snes_finish
