/* SPDX-License-Identifier: GPL-2.0-or-later
 * Broadway / VBA-M. Screen entries are little endian, the compositing
 * buffers and register snapshots use the host byte order.
 *
 * r3 output line, r4 VRAM, r5 palette, r6/r7 current X/Y addresses,
 * r8 changed flags, r9 snapshot, r10 mode. r24/r25 are signed PA/PC,
 * r26/r27 are the 24.8 sampling position, r28 control, r29 priority.
 */
	.text
	.balign 4
	.globl ag_gba_affine
	.type ag_gba_affine,@function
ag_gba_affine:
	stwu 1,-64(1)
	stmw 20,16(1)
	lhz 28,0(9)
	lha 24,10(9)
	lha 22,12(9)
	lha 25,14(9)
	lha 23,16(9)
	lhz 30,18(9)
	cmpwi 30,0
	bne 1f
	li 8,3                  /* first scanline reloads both reference points */
1:
	.macro axis start, real, addr, delta, off, flag
	lhz \start,\off(9)
	lhz 11,\off+2(9)
	rlwimi \start,11,16,4,15
	slwi \start,\start,4
	srawi \start,\start,4   /* sign-extend the 28-bit reference point */
	andi. 11,8,\flag
	mr \real,\start
	bne 1f
	lwz \real,0(\addr)
	add \real,\real,\delta
1:
	stw \real,0(\addr)
	.endm
	axis 20,26,6,22,2,1
	axis 21,27,7,23,6,2
	li 31,0
	andi. 11,28,0x40
	beq .Lsample
	lhz 31,20(9)
	rlwinm 11,31,28,28,31
	addi 11,11,1
	andi. 31,31,15          /* horizontal group size minus one */
	divwu 12,30,11
	mullw 12,12,11          /* first scanline of this mosaic group */
	cmpwi 10,5
	beq .Lmosaic5
	subf 12,30,12
	mr 20,26
	mr 21,27
.Lmosaic5:
	/* Mode 5 uses the original reference point, others use current X/Y. */
	mullw 22,22,12
	mullw 23,23,12
	add 26,20,22
	add 27,21,23
.Lsample:
	rlwinm 29,28,25,5,6
	oris 29,29,0x0100
	li 11,240
	mtctr 11
	addi 3,3,-4
	cmpwi 10,2
	beq .Ltiles
	cmpwi 10,3
	beq .Lbitmap3
	lhz 11,22(9)
	andi. 11,11,0x10
	beq 1f
	li 11,0
	ori 11,11,0xa000        /* second frame page */
	add 4,4,11
1:
	cmpwi 10,4
	beq .Lbitmap4
	b .Lbitmap5

	/* Signed coordinates outside the image also fail unsigned bounds. */
	.macro bitmap label, width, height, indexed
\label:
	lis 12,0x8000
	cmplwi 26,\width*256
	bge 1f
	cmplwi 27,\height*256
	bge 1f
	srwi 6,27,8
	srwi 7,26,8
	mulli 6,6,\width
	add 6,6,7
	.if \indexed
	lbzx 6,4,6
	slwi. 6,6,1
	beq 1f
	lhbrx 12,5,6
	.else
	slwi 6,6,1
	lhbrx 12,4,6
	.endif
	or 12,12,29
1:
	add 26,26,24
	add 27,27,25
	stwu 12,4(3)
	bdnz \label
	b .Lhorizontal
	.endm
	bitmap .Lbitmap3,240,160,0
	bitmap .Lbitmap4,240,160,1
	bitmap .Lbitmap5,160,128,0

.Ltiles:
	srwi 20,28,14
	addi 20,20,4            /* log2 of screen width in tiles */
	li 21,8
	slw 21,21,20
	addi 21,21,-1
	rlwinm 22,28,12,16,17  /* character base in 16 KiB units */
	rlwinm 23,28,3,16,20   /* screen base in 2 KiB units */
	add 22,4,22
	add 23,4,23
	andi. 11,28,0x2000
	bne .Lwrap
	.macro tileloop label, wrap
\label:
	srwi 6,26,8
	srwi 7,27,8
	lis 12,0x8000
	.if \wrap
	and 6,6,21
	and 7,7,21
	.else
	cmplw 6,21
	bgt 1f
	cmplw 7,21
	bgt 1f
	.endif
	srwi 8,7,3
	srwi 9,6,3
	slw 8,8,20
	add 8,8,9
	lbzx 8,23,8
	rlwinm 10,7,3,26,28
	rlwimi 10,6,0,29,31
	rlwimi 10,8,6,18,25
	lbzx 10,22,10
	slwi. 10,10,1
	beq 1f
	lhbrx 12,5,10
	or 12,12,29
1:
	add 26,26,24
	add 27,27,25
	stwu 12,4(3)
	bdnz \label
	b .Lhorizontal
	.endm
	tileloop .Lclip,0
	tileloop .Lwrap,1
.Lhorizontal:
	cmpwi 31,0
	beq .Laffine_done
	addi 3,3,-956
	li 6,240
	mtctr 6
	li 7,0
1:
	cmpwi 7,0
	bne 2f
	lwz 8,0(3)
	addi 7,31,1
2:
	stw 8,0(3)
	addi 7,7,-1
	addi 3,3,4
	bdnz 1b
.Laffine_done:
	lmw 20,16(1)
	addi 1,1,64
	blr
	.size ag_gba_affine,.-ag_gba_affine

/* Modes 3-5, standard, NoWindow and windowed scanlines. r3 dest, r4 BG2, r5 object pixels,
 * r6 backdrop, r7 BLDMOD, r8/r9 alpha coefficients, r10 brightness
 * (or pointer to AgGbaWindows if fx == 2).
 * Preserve the original high-word priority on unblended pixels.
 */
	.macro mix name, fx
	.globl \name
	.type \name,@function
\name:
	.if \fx == 2
	stwu 1,-96(1)
	stmw 14,16(1)
	/* r14 pixel index, r15/r16 horizontal window flags, r17 OBJ mask,
	 * r18/r19 vertical enables, r20-23 layer masks. */
	li 14,0
	lwz 15,0(10)
	lwz 16,4(10)
	lwz 17,8(10)
	addi 17,17,-4
	lwz 18,12(10)
	lwz 19,16(10)
	lwz 20,20(10)
	lwz 21,24(10)
	lwz 22,28(10)
	lwz 23,32(10)
	lwz 10,36(10)
	.else
	stwu 1,-48(1)
	stmw 24,16(1)
	.endif
	lis 24,0x0400
	ori 24,24,0x8020
	lis 25,0x03e0
	ori 25,25,0x7c1f
	add 26,8,9
	andi. 27,7,0x00c0
	andi. 28,7,0x0010
	.if \fx
	slwi 0,7,8              /* align first-target bits with r29 */
	.endif
	addi 3,3,-4
	addi 4,4,-4
	addi 5,5,-4
	li 11,240
	mtctr 11
.Lmix\@:
	lwzu 11,4(4)
	lwzu 12,4(5)
	.if \fx == 2
	/* WIN0 takes priority over WIN1, then OBJ, then outside. */
	lwzu 29,4(17)
	lbzx 30,15,14
	lbzx 31,16,14
	addi 14,14,1
	and. 30,30,18
	bne .Lwin0\@
	and. 31,31,19
	bne .Lwin1\@
	cmpwi 29,0
	mr 31,22
	blt .Lwindow\@
	mr 31,23
	b .Lwindow\@
.Lwin0\@:
	mr 31,20
	b .Lwindow\@
.Lwin1\@:
	mr 31,21
.Lwindow\@:
	andi. 30,31,4
	bne 1f
	mr 11,6
1:
	andi. 30,31,16
	bne 1f
	lis 12,0x8000
1:
	.endif
	cmplw 11,6
	li 29,0x0400            /* BG2 as second target */
	blt 1f
	mr 11,6
	li 29,0x2000            /* backdrop as second target */
1:
	rlwinm 30,11,0,0,7
	cmplw 12,30
	.if \fx
	blt .Lsprite\@
	/* Background or backdrop wins. Only the sprite can sit
	 * between BG2 and the backdrop, regardless of its alpha bit. */
	.if \fx == 2
	andi. 30,31,32
	beq .Lstore_mix\@
	.endif
	and. 30,29,0
	beq .Lstore_mix\@
	cmpwi 27,0x40
	blt .Lstore_mix\@
	bgt .Lbg_bright\@
	rlwinm 30,6,0,0,7
	cmplw 12,30
	bge .Lbehind\@
	andi. 30,7,0x1000
	beq .Lstore_mix\@
	mr 30,12
	mr 12,11
	mr 11,30
	b .Lalpha\@
.Lbehind\@:
	andi. 30,7,0x2000
	beq .Lstore_mix\@
	mr 12,11
	mr 11,6
	b .Lalpha\@
.Lbg_bright\@:
	mr 12,11
	b .Lbrightness\@
.Lsprite\@:
	andis. 30,12,1
	bne .Lsemi\@
	.if \fx == 2
	andi. 30,31,32
	beq .Lopaque\@
	.endif
	cmpwi 28,0
	beq .Lopaque\@
	cmpwi 27,0x40
	blt .Lopaque\@
	bgt .Lbrightness\@
.Lsemi\@:
	.else
	bge .Lstore_mix\@
	andis. 30,12,1
	beq .Lopaque\@
	.endif
	and. 30,29,7
	beq .Lbright\@
.Lalpha\@:
	/* Blend three channels independently in one multiply per pixel. */
	rlwimi 12,12,16,0,15
	rlwimi 11,11,16,0,15
	and 12,12,25
	and 11,11,25
	mullw 12,12,8
	mullw 11,11,9
	add 11,11,12
	srwi 11,11,4
	cmpwi 26,16
	ble .Lmask\@
	and 30,11,24
	srwi 31,30,5
	subf 30,31,30
	or 11,11,30
	b .Lmask\@
.Lbright\@:
	cmpwi 28,0
	beq .Lopaque\@
.Lbrightness\@:
	cmpwi 27,0x80
	blt .Lopaque\@
	rlwimi 12,12,16,0,15
	and 12,12,25
	bgt .Ldarker\@
	subf 30,12,25
	mullw 30,30,10
	srwi 30,30,4
	add 11,12,30
	b .Lmask\@
.Ldarker\@:
	mullw 30,12,10
	srwi 30,30,4
	and 30,30,25
	subf 11,30,12
.Lmask\@:
	and 11,11,25
	srwi 30,11,16
	or 11,11,30
	b .Lstore_mix\@
.Lopaque\@:
	mr 11,12
.Lstore_mix\@:
	stwu 11,4(3)
	bdnz .Lmix\@
	.if \fx == 2
	lmw 14,16(1)
	addi 1,1,96
	.else
	lmw 24,16(1)
	addi 1,1,48
	.endif
	blr
	.size \name,.-\name
	.endm
	mix ag_gba_mix,0
	mix ag_gba_mix_fx,1
	mix ag_gba_mix_windows,2
