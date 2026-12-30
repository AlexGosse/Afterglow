/* GPL-2.0-or-later. Cover PNG conversion for Broadway, big-endian Wii EABI.
 * Rows are malloc'd or offset by multiples of four within the whole image. */
	.text
	.balign 4
	.globl ag_cover_solid
	.type ag_cover_solid,@function
ag_cover_solid:
	cmpwi 4,0
	beqlr
	mr 5,3
	/* PNGs without transparency have filler alpha 255. Pack four
	 * pixels at a time while the row stays opaque, keeping stores aligned.
	 * On the first mixed group, use the scalar loop for the rest. */
	srwi. 0,4,2
	beq .Lscalar
	mtctr 0
.Lopaque:
	lwz 6,0(3)
	lwz 7,4(3)
	lwz 8,8(3)
	lwz 9,12(3)
	and 10,6,7
	and 11,8,9
	and 10,10,11
	clrlwi 10,10,24
	cmpwi 10,255
	bne .Lscalar
	rlwimi 6,7,8,24,31
	slwi 7,7,8
	rlwimi 7,8,16,16,31
	slwi 8,8,16
	rlwimi 8,9,24,8,31
	stw 6,0(5)
	stw 7,4(5)
	stw 8,8(5)
	addi 3,3,16
	addi 5,5,12
	addi 4,4,-4
	bdnz .Lopaque
	cmpwi 4,0
	beqlr
.Lscalar:
	mtctr 4
.Lrgba:
	lwz 6,0(3)
	addi 3,3,4
	clrlwi 7,6,24
	srwi 8,6,24
	rlwinm 9,6,16,24,31
	rlwinm 10,6,24,24,31
	cmpwi 7,255
	beq+ .Lrgb
	/* v = (channel - background) * alpha + 255 * background.
	 * For 0 <= v <= 65025, floor(v / 255) = ((v + 1) * 257) >> 16. */
	addi 8,8,-26
	addi 9,9,-12
	addi 10,10,-48
	mullw 8,8,7
	mullw 9,9,7
	mullw 10,10,7
	addi 8,8,6631
	addi 9,9,3061
	addi 10,10,12241
	mulli 8,8,257
	mulli 9,9,257
	mulli 10,10,257
	srwi 8,8,16
	srwi 9,9,16
	srwi 10,10,16
.Lrgb:
	stb 8,0(5)
	stb 9,1(5)
	stb 10,2(5)
	addi 5,5,3
	bdnz .Lrgba
	blr
	.size ag_cover_solid,.-ag_cover_solid

	/* CR7 selects the destination layout for the shared box filter. */
	.globl ag_shelf_scale
	.type ag_shelf_scale,@function
ag_shelf_scale:
	crset 30
	b .Lscale
	.size ag_shelf_scale,.-ag_shelf_scale
	.globl ag_cover_scale
	.type ag_cover_scale,@function
ag_cover_scale:
	crclr 30
.Lscale:
	/* r3 = Scale *, r4 = source y, r5 = packed RGB. Both source and
	 * destination dimensions are nonzero. Keep partial sums across calls. */
	lwz 9,12(3)
	lwz 10,16(3)
	cmplw 10,9
	bgelr
	lwz 7,4(3)
	mullw 0,10,7
	divwu 0,0,9
	cmplw 0,4
	bgtlr
	stwu 1,-48(1)
	stmw 23,12(1)
	lwz 6,0(3)
	lwz 8,8(3)
	divwu 23,6,8
	mullw 24,23,8
	subf 24,24,6
	addi 4,4,1
.Lline:
	/* Advance floor(x * w / toW) by quotient plus a carry from the
	 * remainder. If the span is empty, sample once without advancing. */
	li 25,0
	lwz 11,20(3)
	mr 12,5
	mtctr 8
.Lpixel:
	add 25,25,24
	mr 26,23
	cmplw 25,8
	blt .Lspan
	subf 25,8,25
	addi 26,26,1
.Lspan:
	lmw 28,0(11)
	cmpwi 26,0
	bne .Lsample
	/* Restore the pointer after sampling the current pixel. */
	li 26,1
	li 27,-3
	b .Laccumulate
.Lsample:
	li 27,0
.Laccumulate:
	lbz 0,0(12)
	add 28,28,0
	lbz 0,1(12)
	add 29,29,0
	lbz 0,2(12)
	add 30,30,0
	addi 31,31,1
	addi 12,12,3
	addic. 26,26,-1
	bne .Laccumulate
	add 12,12,27
	stmw 28,0(11)
	addi 11,11,16
	bdnz .Lpixel
	addi 27,10,1
	mullw 0,27,7
	divwu 0,0,9
	cmplw 1,4,0
	blt 1,.Ldone
	/* Emit completed row, clearing sums in the same pass. */
	lwz 11,20(3)
	lwz 6,24(3)
	li 0,0
	beq 7,.Lgx
	mullw 12,10,8
	mulli 12,12,3
	add 12,12,6
	mtctr 8
.Laverage:
	lmw 28,0(11)
	cmpwi 31,1
	stw 0,0(11)
	stw 0,4(11)
	stw 0,8(11)
	stw 0,12(11)
	beq .Lemit
	divwu 28,28,31
	divwu 29,29,31
	divwu 30,30,31
.Lemit:
	stb 28,0(12)
	stb 29,1(12)
	stb 30,2(12)
	addi 11,11,16
	addi 12,12,3
	bdnz .Laverage
	b .Lcomplete
.Lgx:
	/* Shelf thumbnails are stored directly in GX RGB565 tiles.
	 * Four columns share a tile. The row's start offset in bytes is
	 * (ty & ~3) * toW * 2 + (ty & 3) * 8. */
	clrrwi 12,10,2
	mullw 12,12,8
	rlwinm 25,10,3,27,28
	slwi 12,12,1
	add 12,12,25
	add 12,12,6
	srwi 25,8,2
	mtctr 25
.Ltile:
	.irp i,0,1,2,3
	lmw 28,16*\i(11)
	cmpwi 31,1
	stw 0,16*\i(11)
	stw 0,16*\i+4(11)
	stw 0,16*\i+8(11)
	stw 0,16*\i+12(11)
	beq 1f
	divwu 28,28,31
	divwu 29,29,31
	divwu 30,30,31
1:
	rlwinm 28,28,8,16,20
	rlwimi 28,29,3,21,26
	rlwimi 28,30,29,27,31
	sth 28,2*\i(12)
	.endr
	addi 11,11,64
	addi 12,12,32
	bdnz .Ltile
.Lcomplete:
	mr 10,27
	stw 10,16(3)
	cmplw 10,9
	bge .Ldone
	bgt 1,.Lline
.Ldone:
	lmw 23,12(1)
	addi 1,1,48
	blr
	.size ag_cover_scale,.-ag_cover_scale
