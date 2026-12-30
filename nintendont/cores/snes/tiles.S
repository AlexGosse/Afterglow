/* GPL-2.0-or-later. SNES tile/sprite compositor. Ordinary cached RAM only:
 * horizontal scrolling can offset the layer and window by 0..7 bytes.
 * The C renderer gives each 256-byte scanline 16 bytes of padding at
 * both ends for the two partial tiles. CTR and CR0,1,5..7 are volatile. */
	.text
	.balign 4

/* Expand 33 8-dot tiles into colour and priority byte streams before
 * mosaic. Priority 2 marks an empty tile, including stale colour data.
 * r3 colour out, r4 priority out, r5 colour words, r6 priorities. */
	.globl ag_snes_flatten
	.type ag_snes_flatten,@function
ag_snes_flatten:
	li 7,33
	mtctr 7
	lis 8,0x0101
	ori 8,8,0x0101
.LexpandTile:
	lbz 7,0(6)
	cmpwi 7,2
	mullw 7,7,8
	li 9,0
	li 10,0
	beq .Lblank
	lwz 9,0(5)
	lwz 10,4(5)
.Lblank:
	stw 7,0(4)
	stw 9,0(3)
	stw 7,4(4)
	stw 10,4(3)
	addi 3,3,8
	addi 4,4,8
	addi 5,5,8
	addi 6,6,1
	bdnz .LexpandTile
	blr
	.size ag_snes_flatten,.-ag_snes_flatten

/* r3/r4 colour and priority streams, r5 block size 2..16. The wide
 * renderer overwrites the first half with the second after mosaic;
 * compute only that surviving half, then copy the full padded LineB
 * to r6/r7 when present. The last block can be shorter than r5. */
	.globl ag_snes_mosaic
	.type ag_snes_mosaic,@function
ag_snes_mosaic:
	li 8,256
	cmplwi 5,2
	blt .Lduplicate
.Lblock:
	lbz 9,0(3)
	lbz 10,0(4)
	cmplw 8,5
	bge .LfullBlock
	mr 5,8
.LfullBlock:
	addi 11,5,-1
	cmpwi 11,0
	beq .Ladvance
	mtctr 11
.Lrepeat:
	stbu 9,1(3)
	stbu 10,1(4)
	bdnz .Lrepeat
.Ladvance:
	subf. 8,5,8
	addi 3,3,1
	addi 4,4,1
	bne .Lblock
.Lduplicate:
	cmpwi 6,0
	beqlr
	add 3,8,3
	add 4,8,4
	addi 3,3,-272
	addi 4,4,-272
	li 8,18
	mtctr 8
.Lcopy:
	.irp off,0,4,8,12
	lwz 9,\off(3)
	lwz 10,\off(4)
	stw 9,\off(6)
	stw 10,\off(7)
	.endr
	addi 3,3,16
	addi 4,4,16
	addi 6,6,16
	addi 7,7,16
	bdnz .Lcopy
	blr
	.size ag_snes_mosaic,.-ag_snes_mosaic

/* r3 pixels, r4 layer tags or NULL, r5 colours, r6 masks, r7 priorities,
 * r8 window or NULL, r9 repeated layer ID, r10 desired priority.
 * Compile the four paths separately. Most tiles are opaque or empty. */
	.macro paint_word offset,tags,window
	lwzx 11,6,\offset
	.if \window
	lwzx 0,8,\offset
	andc 11,11,0
	.endif
	cmpwi 11,0
	beq .Lskip\@
	cmpwi 11,-1
	lwzx 12,5,\offset
	beq .Lsolid\@
	lwzx 0,3,\offset
	and 12,12,11
	andc 0,0,11
	or 12,12,0
	stwx 12,3,\offset
	.if \tags
	lwzx 0,4,\offset
	and 12,9,11
	andc 0,0,11
	or 12,12,0
	stwx 12,4,\offset
	.endif
	b .Lskip\@
.Lsolid\@:
	stwx 12,3,\offset
	.if \tags
	stwx 9,4,\offset
	.endif
.Lskip\@:
	.endm

	.macro paint_row tags,window
.Ltile\@:
	lbz 11,0(7)
	addi 7,7,1
	cmpw 11,10
	bne .Lnext\@
	addi 30,31,4
	paint_word 31,\tags,\window
	paint_word 30,\tags,\window
.Lnext\@:
	addi 31,31,8
	bdnz .Ltile\@
	lmw 30,8(1)
	addi 1,1,16
	blr
	.endm

	.globl ag_snes_tiles
	.type ag_snes_tiles,@function
ag_snes_tiles:
	stwu 1,-16(1)
	stmw 30,8(1)
	li 31,0
	li 0,33
	mtctr 0
	cmpwi 4,0
	cmpwi 1,8,0
	beq .LnoTags
	beq 1,.Ltags
	paint_row 1,1
.Ltags:
	paint_row 1,0
.LnoTags:
	beq 1,.Lplain
	paint_row 0,1
.Lplain:
	paint_row 0,0
	.size ag_snes_tiles,.-ag_snes_tiles

/* Flat background and sprite spans. r3 pixels, r4 tags or NULL,
 * r5 colours, r6 priorities, r7 window or NULL, r8 repeated layer ID
 * (zero for sprite palette tags), r9 priority word, r10 word count.
 * Form both nonzero masks in the high bits before expanding once. */
	.globl ag_snes_flat
	.type ag_snes_flat,@function
ag_snes_flat:
	cmpwi 10,0
	blelr
	mtctr 10
	stwu 1,-32(1)
	stmw 27,12(1)
	cmpwi 1,7,0
	cmpwi 5,4,0
	cmpwi 6,8,0
	lis 31,0x7f7f
	ori 31,31,0x7f7f
	nor 30,31,31
	lis 29,0x1010
	ori 29,29,0x1010
	li 28,0
.Lfour:
	lwzx 11,5,28
	cmpwi 11,0
	beq .LnextFour
	lwzx 0,6,28
	and 12,11,31
	xor 0,0,9
	add 12,12,31
	add 0,0,31
	or 12,12,11
	andc 12,12,0
	and. 12,12,30
	beq .LnextFour
	srwi 12,12,7
	mulli 12,12,255
	beq 1,.Lvisible
	lwzx 0,7,28
	andc. 12,12,0
	beq .LnextFour
.Lvisible:
	mr 27,8
	bne 6,.Ltag
	srwi 0,11,2
	and 27,0,29
.Ltag:
	cmpwi 12,-1
	beq .LwriteFlat
	lwzx 0,3,28
	and 11,11,12
	andc 0,0,12
	or 11,11,0
	beq 5,.LwriteFlat
	lwzx 0,4,28
	and 27,27,12
	andc 0,0,12
	or 27,27,0
.LwriteFlat:
	stwx 11,3,28
	beq 5,.LnextFour
	stwx 27,4,28
.LnextFour:
	addi 28,28,4
	bdnz .Lfour
	lmw 27,12(1)
	addi 1,1,32
	blr
	.size ag_snes_flat,.-ag_snes_flat

/* OAM search. r3 OAM, r4 count[240], r5 list[240][32], r6 overflow,
 * r7 widths, r8 heights, r9 first object, r10 height shift (0 or 1).
 * The OAM high table packs four pairs of X sign and size into a byte.
 * X = -256 still consumes slots. Line numbers wrap modulo 256. */
	.globl ag_snes_find
	.type ag_snes_find,@function
ag_snes_find:
	stwu 1,-32(1)
	stmw 27,12(1)
	li 11,60
	mtctr 11
	li 12,0
	li 0,0
.LclearLists:
	stwx 0,4,12
	stwx 0,6,12
	addi 12,12,4
	bdnz .LclearLists
	addi 31,3,512
	li 27,128
.Lobject:
	srwi 11,9,2
	slwi 30,9,2
	lbzx 0,31,11
	rlwinm 12,9,1,29,30
	lbzx 29,3,30
	addi 30,30,1
	srw 0,0,12
	lbzx 30,3,30
	rlwinm 12,0,31,31,31
	andi. 0,0,1
	beq .LvisibleX
	cmpwi 29,0
	beq .LvisibleX
	lbzx 11,7,12
	add 11,11,29
	cmplwi 11,256
	ble .LnextObject
.LvisibleX:
	lbzx 11,8,12
	srw 11,11,10
	mtctr 11
.LobjectLine:
	cmplwi 30,240
	bge .LnextLine
	lbzx 11,4,30
	slwi 12,30,5
	cmplwi 11,32
	bge .Loverflow
	add 12,12,11
	addi 11,11,1
	stbx 9,5,12
	stbx 11,4,30
	b .LnextLine
.Loverflow:
	li 28,1
	stbx 28,6,30
.LnextLine:
	addi 30,30,1
	clrlwi 30,30,24
	bdnz .LobjectLine
.LnextObject:
	addi 9,9,1
	clrlwi 9,9,25
	addic. 27,27,-1
	bne .Lobject
	lmw 27,12(1)
	addi 1,1,32
	blr
	.size ag_snes_find,.-ag_snes_find

/* Build BG3's 32 per-column scroll overrides. r3 pairs, r4 VRAM,
 * r5 layer, r6 BGMODE, r7 BG3SC, r8 horizontal, r9 vertical.
 * Form both row starts once. Horizontal screen selection then only
 * needs bit 5 of the column. All VRAM byte offsets wrap at 64 KiB. */
	.globl ag_snes_offsets
	.type ag_snes_offsets,@function
ag_snes_offsets:
	stwu 1,-32(1)
	stmw 29,20(1)
	li 0,0x2000
	slw 5,0,5
	rlwinm 10,6,26,31,31
	addi 10,10,3
	andi. 6,6,7
	cmpwi 1,6,4
	clrrwi 8,8,3
	li 0,-1
	sth 0,0(3)
	sth 0,2(3)
	rlwinm 29,7,8,16,21
	andi. 30,7,1
	addi 30,30,1
	slwi 30,30,10
	andi. 0,7,2
	bne .LverticalScreens
	li 30,0
.LverticalScreens:
	.macro offsetRow dest
	srw \dest,\dest,10
	rlwinm 0,\dest,27,31,31
	rlwinm \dest,\dest,5,22,26
	mullw 0,0,30
	add \dest,\dest,29
	add \dest,\dest,0
	.endm
	addi 11,9,8
	offsetRow 9
	offsetRow 11
	rlwinm 7,7,10,21,21
	li 0,32
	mtctr 0
	beq 1,.LmodeFour
	.macro offsetColumn
	srw 12,8,10
	addi 8,8,8
	rlwinm 0,12,5,21,21
	clrlwi 12,12,27
	and 0,0,7
	or 12,12,0
	add 0,9,12
	rlwinm 0,0,1,16,30
	lhzx 29,4,0
	.endm
	.macro offsetStore
	and 0,29,5
	andi. 29,29,0x3f8
	addic 0,0,-1
	subfe 31,31,31
	or 29,29,31
	and 0,30,5
	andi. 30,30,0x3ff
	addic 0,0,-1
	subfe 31,31,31
	or 30,30,31
	sth 29,4(3)
	sth 30,6(3)
	addi 3,3,4
	.endm
.LmodeTwo:
	offsetColumn
	add 0,11,12
	rlwinm 0,0,1,16,30
	lhzx 30,4,0
	offsetStore
	bdnz .LmodeTwo
	b .LoffsetDone
.LmodeFour:
	offsetColumn
	extsh 30,29
	srawi 30,30,31
	and 30,29,30
	xor 29,29,30
	offsetStore
	bdnz .LmodeFour
.LoffsetDone:
	lmw 29,20(1)
	addi 1,1,32
	blr
	.size ag_snes_offsets,.-ag_snes_offsets
