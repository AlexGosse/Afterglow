/* SPDX-License-Identifier: GPL-2.0-or-later
 * VBA-M OBJ scanlines. r3 output, r4 OAM, r5 VRAM, r6 palette RAM,
 * r7 per-object budget, r8 display flags plus enabled OBJ-WIN in bit
 * 16, r9 MOSAIC, r10 VCOUNT. Caller clears the line before dispatch.
 *
 * Keep the object order, including the cost of clipped or non-drawing
 * objects. Save remaining cycles for the subsequent window-mask pass.
 * r14 object index*4, r15 budget, r16 mosaic phase, r17 mosaic period,
 * r18-20 attributes, r21-22 size, r23 screen X, r24 row, r25-26 field,
 * r27-28 source position, r29-30 step, r31 priority.
 */
	.section .rodata
	.balign 2
	/* Width and height by OAM shape and size. The fourth (invalid)
	 * shape follows VBA's 8x8 fallback. */
.Lobj_dims:
	.byte 8,8, 16,16, 32,32, 64,64
	.byte 16,8, 32,8, 32,16, 64,32
	.byte 8,16, 8,32, 16,32, 32,64
	.byte 8,8, 8,8, 8,8, 8,8
	.text
	.balign 4

	/* In a complete tile row, source texels are contiguous. Extract the
	 * palette byte offset directly from the packed word. A transparent
	 * non-window sample can still promote the priority of an earlier OBJ. */
	.macro packed_texel window,eight,src,n,offset
	.if \eight
	rlwinm. 11,\src,(33-8*\n)&31,23,30
	.else
	rlwinm. 11,\src,(33-4*\n)&31,27,30
	.endif
	.if \window
	beq 2f
	stw 0,\offset(27)
	.else
	lwz 12,\offset(27)
	beq 1f
	rlwinm 12,12,0,0,7
	cmplw 31,12
	bge 2f
	lhbrx 11,19,11
	or 11,11,31
	stw 11,\offset(27)
	b 2f
1:
	rlwinm 11,12,0,5,6
	cmplw 31,11
	bge 2f
	rlwinm 12,12,0,7,4
	or 12,12,31
	stw 12,\offset(27)
	.endif
2:
	.endm

	.macro packed_row window,eight,next
	/* Only complete, fully visible rows can skip clipping and the
	 * per-pixel mosaic state. The budget was charged before dispatch. */
	.if !\window
	andi. 12,18,0x1000
	bne .Lscalar\@
	.endif
	cmpw 25,21
	bne .Lscalar\@
	add 12,23,25
	cmplwi 12,240
	bgt .Lscalar\@
	slwi 27,23,2
	add 27,27,3
	srwi 11,25,3
	mtctr 11
	li 28,32<<\eight
	cmpwi 29,0
	bge 1f
	addi 11,11,-1
	mullw 11,11,28
	add 20,20,11
	neg 28,28
	.if !\eight
	lis 30,0x0f0f
	ori 30,30,0x0f0f
	.endif
1:
	.if \window
	li 0,1
	.endif
.Lpacked\@:
	/* Each row is word-aligned and cannot cross the 32 KiB wrap. */
	clrlwi 20,20,17
	cmpwi 29,0
	blt 1f
	lwbrx 24,5,20
	.if \eight
	addi 11,20,4
	lwbrx 26,5,11
	.endif
	b 2f
1:
	/* Flipped rows reverse the byte order, then the two nibbles
	 * within each 4bpp byte. Output still proceeds left to right. */
	add 11,5,20
	.if \eight
	lwz 24,4(11)
	lwz 26,0(11)
	.else
	lwz 24,0(11)
	srwi 11,24,4
	and 24,24,30
	and 11,11,30
	slwi 24,24,4
	or 24,24,11
	.endif
2:
	.if \eight
	.irp x,0,1,2,3
	packed_texel \window,1,24,\x,4*\x
	.endr
	.irp x,0,1,2,3
	packed_texel \window,1,26,\x,16+4*\x
	.endr
	.else
	.irp x,0,1,2,3,4,5,6,7
	packed_texel \window,0,24,\x,4*\x
	.endr
	.endif
	add 20,20,28
	addi 27,27,32
	bdnz .Lpacked\@
	b \next
.Lscalar\@:
	.endm

	/* Process one row. Horizontal sampling is either integer (plain)
	 * or fixed point (affine). Compute the VRAM offset modulo 32 KiB
	 * directly, including reversed 4bpp nibble order. */
	.macro row window, affine, eight, next
	.if \eight
	li 26,32
	andi. 11,8,64
	beq 1f
	srwi 26,21,2
	b 2f
1:
	rlwinm 20,20,0,0,30
2:
	.else
	li 26,32
	andi. 11,8,64
	beq 1f
	srwi 26,21,3
1:
	.endif
	slwi 20,20,5
	slwi 26,26,5
	.if !\affine
	/* Hoist the constant source row address. */
	srwi 11,28,3
	mullw 11,11,26
	add 20,20,11
	.if \eight
	rlwinm 11,28,3,26,28
	.else
	rlwinm 11,28,2,27,29
	.endif
	add 20,20,11
	packed_row \window,\eight,\next
	.endif
	mtctr 25
.Lsample\@:
	cmplwi 23,240
	bge .Lskip\@
	.if \affine
	srwi 11,27,8
	srwi 24,28,8
	cmplw 11,21
	bge .Lskip\@
	cmplw 24,22
	bge .Lskip\@
	srwi 12,24,3
	mullw 12,12,26
	add 12,12,20
	.if \eight
	rlwinm 24,24,3,26,28
	.else
	rlwinm 24,24,2,27,29
	.endif
	add 12,12,24
	.else
	mr 11,27
	mr 12,20
	.endif
	.if \eight
	rlwinm 24,11,3,23,25
	rlwimi 24,11,0,29,31
	.else
	rlwinm 24,11,2,24,26
	rlwimi 24,11,31,30,31
	.endif
	add 12,12,24
	clrlwi 12,12,17
	lbzx 12,5,12
	.if !\eight
	rlwinm 11,11,2,29,29
	srw 12,12,11
	andi. 12,12,15
	.endif
	slwi 11,23,2
	cmpwi 12,0
	.if \window
	beq .Lskip\@
	li 12,1
	stwx 12,3,11
	.else
	lwzx 24,3,11
	beq .Ltransparent\@
	rlwinm 24,24,0,0,7
	cmplw 31,24
	bge .Lphase\@
	slwi 12,12,1
	lhbrx 12,19,12
	or 12,12,31
	b .Lmaybe_repeat\@
.Ltransparent\@:
	/* A zero sample may still promote a lower-priority pixel. */
	rlwinm 12,24,0,5,6
	cmplw 31,12
	bge .Lphase\@
	rlwinm 12,24,0,7,4
	or 12,12,31
.Lmaybe_repeat\@:
	andi. 24,18,0x1000
	beq .Lstore\@
	cmpwi 16,0
	beq .Lstore\@
	cmpwi 23,0
	beq .Lstore\@
	add 24,3,11
	lwz 12,-4(24)
	rlwinm 12,12,0,7,4
	or 12,12,31
.Lstore\@:
	stwx 12,3,11
.Lphase\@:
	/* VBA advances the 4bpp phase even outside the visible field.
	 * Affine 4bpp only advances an already active phase. */
	.if !\eight
.Lskip\@:
	.if \affine
	cmpwi 16,0
	beq 1f
	.endif
	.endif
	andi. 24,18,0x1000
	beq 1f
	addi 16,16,1
	cmpw 16,17
	bne 1f
	li 16,0
1:
	.endif
	.if \eight || \window
.Lskip\@:
	.endif
	addi 23,23,1
	add 27,27,29
	.if \affine
	add 28,28,30
	.endif
	andi. 23,23,511
	bdnz .Lsample\@
	b \next
	.endm

	.macro sprites name, window
	.globl \name
	.type \name,@function
\name:
	stwu 1,-96(1)
	stmw 14,16(1)
	addis 5,5,1
	addi 6,6,512
	li 14,0
	.if !\window
	li 15,1226
	andi. 11,8,32
	beq 1f
	li 15,954
1:
	li 16,0
	rlwinm 17,9,24,28,31
	addi 17,17,1
	srwi 9,9,12
	addi 9,9,1
	.endif
.Lobj\@:
	.if \window
	lwzx 15,7,14
	cmpwi 15,0
	ble .Ldone\@
	.else
	stwx 15,7,14
	addic. 15,15,-2
	ble .Lnext\@
	.endif
	slwi 11,14,1
	lhbrx 18,4,11
	.if \window
	andi. 12,18,0xc00
	cmpwi 12,0x800
	bne .Lnext\@
	andi. 12,18,0x300
	cmpwi 12,0x200
	beq .Lnext\@
	.else
	andi. 12,18,0xf00
	beq .Lnormal\@
	/* Most games switch off the objects that they don't use. */
	andi. 12,18,0xb00
	cmpwi 12,0x200
	beq .Lnext\@
	andi. 12,18,0xc00
	cmpwi 12,0xc00
	bne 1f
	xori 18,18,0xc00
1:
	andi. 12,18,0xc00
	cmpwi 12,0x800
	bne 1f
	andis. 12,8,1
	beq .Lnext\@
	b 2f
1:
	andi. 12,18,0x300
	cmpwi 12,0x200
	beq .Lnext\@
2:
	.endif
.Lnormal\@:
	/* Reject rows beyond every possible sprite height before reading
	 * attributes 1 and 2. Preserve the exact wrapping tests below. */
	subf 24,18,10
	andi. 24,24,0xc0
	beq 1f
	andi. 12,18,0x300
	cmpwi 12,0x300
	bne .Lnext\@
	cmplwi 24,128
	bge .Lnext\@
1:
	addi 11,11,2
	lhbrx 19,4,11
	lis 12,.Lobj_dims@ha
	addi 12,12,.Lobj_dims@l
	rlwinm 21,18,21,27,28
	rlwimi 21,19,19,29,30
	lhzx 21,12,21
	clrlwi 22,21,24
	srwi 21,21,8
	andi. 23,19,511
	andi. 24,18,255
	mr 25,21
	mr 26,22
	andi. 11,18,0x300
	cmpwi 11,0x300
	bne 1f
	slwi 25,25,1
	slwi 26,26,1
1:
	/* A height ending exactly at 256 wraps in the affine color and
	 * window-budget paths, but not the ordinary or window rasterizer. */
	add 11,24,26
	cmpwi 11,256
	blt 2f
	bgt 1f
	.if \window
	b 2f
	.else
	andi. 12,18,0x900
	beq 2f
	.endif
1:
	addi 24,24,-256
2:
	subf 24,24,10
	cmplw 24,26
	bge .Lnext\@
	li 11,0
	cmplwi 23,240
	blt 1f
	subfic 11,23,512
	cmpw 11,25
	bge .Lnext\@
1:
	/* r11 is the number of pixels before the left screen edge. */
	.if !\window
	andi. 12,18,0x800
	beq .Ldraw\@
	subf 12,11,25
	cmpwi 11,0
	bne 1f
	subfic 11,23,240
	cmpw 12,11
	ble 1f
	mr 12,11
1:
	andi. 11,18,0x100
	beq 1f
	slwi 12,12,1
	addi 15,15,-10
1:
	addi 15,15,2
	subf 15,12,15
	b .Lnext\@
.Ldraw\@:
	.endif
	slwi 12,14,1
	addi 12,12,4
	lhbrx 20,4,12
	.if !\window
	rlwinm 31,20,15,5,6
	rlwimi 31,18,6,14,15
	.endif
	andi. 12,18,0x100
	bne .Laffine\@
	addi 15,15,2
	andi. 12,19,0x2000
	beq 1f
	subf 24,24,22
	addi 24,24,-1
1:
	.if !\window
	andi. 12,18,0x1000
	beq 1f
	divwu 12,24,9
	mullw 24,12,9
1:
	.endif
	mr 28,24
	li 27,0
	li 29,1
	andi. 12,19,0x1000
	beq 1f
	addi 27,21,-1
	li 29,-1
1:
	b .Ltile\@
.Laffine\@:
	addi 15,15,-8
	.if !\window
	andi. 12,18,0x1000
	beq 1f
	divwu 12,24,9
	mullw 24,12,9
1:
	.endif
	/* OAM matrices are four signed little-endian 8.8 values,
	 * interleaved at eight-byte intervals. */
	rlwinm 12,19,28,22,26
	addi 12,12,6
	lhbrx 29,4,12
	addi 12,12,8
	lhbrx 27,4,12
	addi 12,12,8
	lhbrx 30,4,12
	addi 12,12,8
	lhbrx 28,4,12
	extsh 29,29
	extsh 30,30
	extsh 27,27
	extsh 28,28
	srwi 12,26,1
	subf 24,12,24
	mullw 27,27,24
	mullw 28,28,24
	srwi 12,25,1
	mullw 0,29,12
	subf 27,0,27
	mullw 0,30,12
	subf 28,0,28
	slwi 12,21,7
	add 27,27,12
	slwi 12,22,7
	add 28,28,12
.Ltile\@:
	rlwinm 19,20,25,23,26
	add 19,19,6
	andi. 20,20,1023
	andi. 12,8,7
	cmpwi 12,2
	ble 1f
	cmpwi 20,512
	blt .Lnext\@
1:
	andi. 12,18,0x2000
	beq 1f
	mr 19,6
1:
	/* Charge all pixels at once. Only the affordable prefix renders.
	 * Reversed 4bpp consumes the paid pixels before the free prefix. */
	subf 12,11,25
	andi. 0,18,0x100
	bne .Laffine_cost\@
	subf. 15,12,15
	bge 1f
	add 25,25,15
	andi. 0,18,0x2000
	bne 1f
	cmpwi 29,0
	bge 1f
	subf 25,11,25
1:
	andi. 12,18,0x2000
	bne .L8\@
	row \window,0,0,.Lnext\@
.L8\@:
	row \window,0,1,.Lnext\@
.Laffine_cost\@:
	slwi 12,12,1
	cmpwi 1,15,0
	subf. 15,12,15
	blt 1,.Lnext\@
	bge 1f
	srawi 12,15,1
	add. 25,25,12
	ble .Lnext\@
1:
	andi. 12,18,0x2000
	bne .La8\@
	row \window,1,0,.Lnext\@
.La8\@:
	row \window,1,1,.Lnext\@
.Lnext\@:
	addi 14,14,4
	cmpwi 14,512
	blt .Lobj\@
.Ldone\@:
	lmw 14,16(1)
	addi 1,1,96
	blr
	.size \name,.-\name
	.endm
	sprites ag_gba_sprites,0
	sprites ag_gba_objwin,1
