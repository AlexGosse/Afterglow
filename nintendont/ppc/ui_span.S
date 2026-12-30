/* GPL-2.0-or-later. Broadway EABI. Blend a clipped run of card pixels or
 * one row of a glyph. r3 = destination, r4 = count, r5 = RGBA, r6 =
 * optional byte mask replacing the alpha. Both buffers are non-overlapping. */
	.text
	.balign 4
	.globl ag_ui_span
	.type ag_ui_span,@function
ag_ui_span:
	cmpwi 4,0
	blelr
	cmpwi 6,0
	mtctr 4
	bne .Lmask
	clrlwi 7,5,24
	cmpwi 7,255
	bne .Lflat
	/* Opaque runs need no destination reads. */
	srwi. 0,4,2
	beq .Ltail
	mtctr 0
.Lfill:
	stw 5,0(3)
	stw 5,4(3)
	stw 5,8(3)
	stw 5,12(3)
	addi 3,3,16
	bdnz .Lfill
	andi. 4,4,3
	beqlr
	mtctr 4
.Ltail:
	stw 5,0(3)
	addi 3,3,4
	bdnz .Ltail
	blr
.Lflat:
	lbz 0,3(3)
	cmpwi 0,0
	bne .Lover
	stw 5,0(3)
	addi 3,3,4
	bdnz .Lflat
	blr
.Lmask:
	lbz 7,0(6)
	addi 6,6,1
	cmpwi 7,0
	beq .Lnextmask
	cmpwi 7,255
	rlwimi 5,7,0,24,31
	beq .Lreplace
	lbz 0,3(3)
	cmpwi 0,0
	bne .Lover
.Lreplace:
	stw 5,0(3)
.Lnextmask:
	addi 3,3,4
	bdnz .Lmask
	blr
.Lover:
	/* Combined alpha = a + floor(old_a * (255-a) / 255).
	 * (v+1)*257 >> 16 is exact for v in [0,65025]. */
	subfic 4,7,255
	mullw 4,4,0
	addi 4,4,1
	mulli 4,4,257
	srwi 4,4,16
	add 4,4,7
	lbz 8,0(3)
	lbz 9,1(3)
	lbz 10,2(3)
	srwi 11,5,24
	rlwinm 12,5,16,24,31
	rlwinm 0,5,24,24,31
	subf 11,8,11
	subf 12,9,12
	subf 0,10,0
	mullw 11,11,7
	mullw 12,12,7
	mullw 0,0,7
	/* Signed divisions truncate toward zero, including negative deltas. */
	divw 11,11,4
	divw 12,12,4
	divw 0,0,4
	add 8,8,11
	add 9,9,12
	add 10,10,0
	stb 8,0(3)
	stb 9,1(3)
	stb 10,2(3)
	stb 4,3(3)
	cmpwi 6,0
	bne .Lnextmask
	addi 3,3,4
	bdnz .Lflat
	blr
	.size ag_ui_span,.-ag_ui_span
