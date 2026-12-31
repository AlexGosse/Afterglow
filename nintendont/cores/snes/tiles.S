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
	.macro paint_word offset,tags,window,sparse
	lwzx 11,6,\offset
	.if (\window + \tags + \sparse) == 0
	/* Whole empty tiles failed the priority test. For the remaining
	 * unmasked dots, merge four lanes without branching on opacity. */
	lwzx 12,5,\offset
	lwzx 0,3,\offset
	and 12,12,11
	andc 0,0,11
	or 12,12,0
	stwx 12,3,\offset
	.else
	.if \window
	lwzx 0,8,\offset
	andc. 11,11,0
	.else
	cmpwi 11,0
	.endif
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
	.endif
	.endm

	.macro paint_tile tags,window,sparse
	lbzu 11,1(7)
	cmpw 11,10
	bne .Lnext\@
	addi 30,31,4
	paint_word 31,\tags,\window,\sparse
	paint_word 30,\tags,\window,\sparse
.Lnext\@:
	addi 31,31,8
	.endm

	.macro paint_row tags,window,sparse=0
.Ltile\@:
	.rept 3
	paint_tile \tags,\window,\sparse
	.endr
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
	addi 7,7,-1
	li 31,0
	li 0,11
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
	/* A tile with no overlapping opaque lanes in its two halves
	 * suggests a sparse row. Retain zero skips and opaque stores for
	 * those rows. The sample only selects between equivalent loops,
	 * so a stale first slot on a blank tile does not affect pixels. */
	lwz 11,0(6)
	lwz 12,4(6)
	and. 11,11,12
	beq .Lsparse
	paint_row 0,0
.Lsparse:
	paint_row 0,0,1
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
	/* Reject a group of four priorities at once. These bytes have
	 * bit 7 clear, so adding 0x7f sets bit 7 iff the lane differs. */
	xor 0,0,9
	add 0,0,31
	andc. 0,30,0
	beq .LnextFour
	and 12,11,31
	add 12,12,31
	or 12,12,11
	and. 12,12,0
	beq .LnextFour
	srwi 12,12,7
	mulli 12,12,255
	beq 1,.Lvisible
	lwzx 0,7,28
	andc. 12,12,0
	beq .LnextFour
.Lvisible:
	beq 5,.LcolourOnly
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
	lwzx 0,4,28
	and 27,27,12
	andc 0,0,12
	or 27,27,0
.LwriteFlat:
	stwx 11,3,28
	stwx 27,4,28
.LnextFour:
	addi 28,28,4
	bdnz .Lfour
	lmw 27,12(1)
	addi 1,1,32
	blr
.LcolourOnly:
	lwzx 0,3,28
	and 11,11,12
	andc 0,0,12
	or 11,11,0
	stwx 11,3,28
	b .LnextFour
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

/* Render a nonempty scanline in reverse OAM order. r3 OAM, r4/r5 list
 * begin/end, r6 VRAM, r7 expansion table, r8/r9 padded colour/priority
 * origins, r10 SpriteLine. Return priorities in bits 0..3, overflow in
 * bit 7, clipped first and past-last dots at shifts 8 and 17. */
	.globl ag_snes_sprites
	.type ag_snes_sprites,@function
ag_snes_sprites:
	stwu 1,-96(1)
	stmw 14,24(1)
	stw 4,8(1)
	mr 14,3
	mr 15,5
	mr 16,6
	mr 17,7
	mr 18,8
	mr 19,9
	mr 20,10
	li 21,34
	li 22,0
	li 23,256
	li 24,0
	lis 31,0x7f7f
	ori 31,31,0x7f7f

.Lsprite:
	lbzu 3,-1(15)
	lwz 4,20(20)
	lwz 5,24(20)
	srwi 6,3,2
	add 6,14,6
	lbz 6,512(6)
	rlwinm 7,3,1,29,30
	slwi 3,3,2
	add 3,14,3
	srw 6,6,7
	lbz 25,0(3)
	rlwinm 7,6,31,31,31
	rlwimi 25,6,8,23,23
	lbzx 4,4,7
	lbzx 5,5,7
	slwi 25,25,23
	srawi 25,25,23
	cmpwi 25,-256
	beq .LnextSprite

	lwz 6,0(20)
	lbz 7,1(3)
	lwz 8,4(20)
	lwz 9,8(20)
	lbz 10,3(3)
	subf 6,7,6
	clrlwi 6,6,24
	slw 6,6,8
	add 6,6,9
	andi. 0,10,128
	beq .LyReady
	/* Tall sprites flip each square independently. */
	cmpw 4,5
	beq .LflipY
	cmplw 6,4
	mr 5,4
	blt .LflipY
	add 5,4,4
	add 5,5,4
.LflipY:
	addi 5,5,-1
	subf 6,6,5
.LyReady:
	lwz 26,12(20)
	andi. 0,10,1
	lbz 7,2(3)
	beq .LbankReady
	lwz 8,16(20)
	add 26,26,8
.LbankReady:
	/* Tile row wraps in the high nibble, column in the low nibble.
	 * Base and bank are multiples of 4096 words. */
	rlwinm 8,6,1,24,27
	add 8,8,7
	rlwimi 26,8,4,20,23
	rlwimi 26,6,0,29,31
	srwi 4,4,3
	mtctr 4
	andi. 0,10,64
	mr 28,17
	li 27,32
	beq .Lforward
	lwz 28,28(20)
	li 27,-32
	add 7,7,4
	addi 7,7,-1
.Lforward:
	rlwimi 26,7,4,24,27
	rlwinm 26,26,1,16,30
	rlwinm 29,10,3,25,27
	ori 29,29,128
	rlwinm 30,10,28,30,31
	rlwimi 29,29,8,16,23
	rlwimi 30,30,8,16,23
	rlwimi 29,29,16,0,15
	rlwimi 30,30,16,0,15

.LobjTile:
	cmpwi 25,256
	bge .LnextSprite
	cmpwi 25,-8
	ble .LadvanceObj
	addic. 21,21,-1
	blt .LobjOverflow
	/* Low four word-address bits are 0..7, so the upper planes
	 * are always in the same 64 KiB VRAM window. */
	add 3,16,26
	lhz 4,0(3)
	lhz 5,16(3)
	or. 0,4,5
	beq .LadvanceObj
	rlwinm 6,4,3,21,28
	rlwinm 7,4,27,21,28
	rlwinm 8,5,3,21,28
	rlwinm 9,5,27,21,28
	lwzux 3,6,28
	lwzux 4,7,28
	lwzux 5,8,28
	lwzux 10,9,28
	lwz 6,4(6)
	lwz 7,4(7)
	lwz 8,4(8)
	lwz 9,4(9)
	slwi 4,4,1
	slwi 5,5,2
	slwi 10,10,3
	or 3,3,4
	or 5,5,10
	or 3,3,5
	slwi 7,7,1
	slwi 8,8,2
	slwi 9,9,3
	or 6,6,7
	or 8,8,9
	or 6,6,8

	/* Each nonzero nibble sets its byte's high bit after adding 127.
	 * Fully opaque tiles replace all eight dots without reading them. */
	add 4,3,31
	add 7,6,31
	and 0,4,7
	add 11,18,25
	add 12,19,25
	or 0,0,31
	cmpwi 0,-1
	bne .LobjBlend
	or 3,3,29
	or 6,6,29
	stw 3,0(11)
	stw 6,4(11)
	stw 30,0(12)
	stw 30,4(12)
	b .LobjRange
.LobjBlend:
	andc 4,4,31
	andc 7,7,31
	srwi 5,4,7
	srwi 8,7,7
	mulli 5,5,255
	mulli 8,8,255
	lwz 4,0(11)
	lwz 7,4(11)
	lwz 9,0(12)
	lwz 10,4(12)
	andc 4,4,5
	andc 7,7,8
	and 0,29,5
	or 3,3,4
	or 3,3,0
	and 0,29,8
	or 6,6,7
	or 6,6,0
	stw 3,0(11)
	stw 6,4(11)
	andc 9,9,5
	andc 10,10,8
	and 5,30,5
	and 8,30,8
	or 9,9,5
	or 10,10,8
	stw 9,0(12)
	stw 10,4(12)
.LobjRange:
	li 3,1
	slw 3,3,30
	or 22,22,3
	cmpw 25,23
	bge .LobjMin
	mr 23,25
.LobjMin:
	addi 3,25,8
	cmpw 3,24
	ble .LadvanceObj
	mr 24,3
.LadvanceObj:
	add 3,26,27
	addi 25,25,8
	rlwimi 26,3,0,23,26
	bdnz .LobjTile
.LnextSprite:
	lwz 3,8(1)
	cmpw 15,3
	bne .Lsprite
	b .LobjDone
.LobjOverflow:
	ori 22,22,128
.LobjDone:
	cmpwi 23,0
	bge .LobjLeft
	li 23,0
.LobjLeft:
	cmpwi 24,256
	ble .LobjRight
	li 24,256
.LobjRight:
	rlwimi 22,23,8,15,21
	rlwimi 22,24,17,6,14
	mr 3,22
	lmw 14,24(1)
	addi 1,1,96
	blr
	.size ag_snes_sprites,.-ag_snes_sprites

/* Reset/restore tables. r3 normal bits, r4 reversed bits, r5 RGB555
 * palette, r6 CGRAM, r7 paired dots. Each nibble becomes four 0/1 bytes.
 * Adding 0xfefefeff propagates carry through bytes equal to 1; masking
 * leaves the next binary pattern. stwbrx reverses each group of four. */
	.globl ag_snes_tables
	.type ag_snes_tables,@function
ag_snes_tables:
	addi 12,7,-4
	lis 7,0x0101
	ori 7,7,0x0101
	neg 8,7
	li 9,0
	li 11,4
.LhighNibble:
	li 10,0
	li 0,16
	mtctr 0
.LlowNibble:
	/* Pair the expanded high and low nibbles into four 2-bit dots. */
	slwi 0,9,1
	or 0,0,10
	stwu 0,4(12)
	stw 9,0(3)
	stw 10,4(3)
	stwbrx 10,0,4
	stwbrx 9,4,11
	add 10,10,8
	addi 3,3,8
	addi 4,4,8
	and 10,10,7
	bdnz .LlowNibble
	add 9,9,8
	and. 9,9,7
	bne .LhighNibble

	/* Swap red and blue while discarding bit 15. CGRAM need only be
	 * halfword-aligned and the palette is word-aligned. */
	li 7,64
	mtctr 7
.LrestorePalette:
	.irp offset,0,4
	lhz 8,\offset(6)
	lhz 9,\offset+2(6)
	rlwinm 10,8,26,1,5
	rlwimi 10,9,10,17,21
	rlwimi 10,8,16,6,10
	rlwimi 10,9,0,22,26
	rlwimi 10,8,6,11,15
	rlwimi 10,9,22,27,31
	stw 10,\offset(5)
	.endr
	addi 5,5,8
	addi 6,6,8
	bdnz .LrestorePalette
	blr
	.size ag_snes_tables,.-ag_snes_tables

/* Clear padded outputs and paint the selected screen back to front.
 * r3 window rows, r4 tile cache, r5 flat colours, r6 layer kinds,
 * r7 pixel origin, r8 tag origin (NULL for sub), r9 order, r10 flags.
 * The C layout assertions cover each group of related fields. */
	.globl ag_snes_screen
	.type ag_snes_screen,@function
ag_snes_screen:
	mflr 0
	stwu 1,-112(1)
	stw 0,116(1)
	stmw 14,40(1)
	mr 14,3
	mr 15,4
	mr 16,5
	mr 17,6
	mr 18,7
	mr 19,8
	mr 20,9
	mr 21,10
	srwi 22,10,8
	srwi 23,10,16
	lbz 24,588(17)
	lis 25,0x0101
	ori 25,25,0x0101
	li 0,9
	mtctr 0
	li 0,0
	cmpwi 8,0
	beq .LclearSub
	slwi 9,25,5
.LclearMain:
	.irp off,-16,-12,-8,-4,0,4,8,12
	stw 0,\off(7)
	stw 9,\off(8)
	.endr
	addi 7,7,32
	addi 8,8,32
	bdnz .LclearMain
	b .Llayer
.LclearSub:
	.irp off,-16,-12,-8,-4,0,4,8,12
	stw 0,\off(7)
	.endr
	addi 7,7,32
	bdnz .LclearSub
.Llayer:
	lbz 10,0(20)
	addi 20,20,1
	cmpwi 10,255
	beq .LscreenDone
	clrlwi 11,10,29
	li 12,1
	slw 12,12,11
	and. 0,12,21
	beq .Llayer
	srwi 10,10,3
	li 26,0
	and. 0,12,22
	beq .LnoWindow
	add 9,14,11
	lbz 9,1728(9)
	cmpwi 9,0
	beq .LnoWindow
	mulli 9,11,288
	add 26,14,9
	addi 26,26,16
.LnoWindow:
	cmpwi 11,4
	beq .Lobjects
	lbzx 0,17,11
	cmpwi 0,0
	beq .Llayer
	mullw 9,12,25
	cmpwi 0,1
	bne .LflatLayer
	mulli 5,11,588
	add 5,5,15
	add 6,5,10
	lbz 6,584(6)
	cmpwi 6,0
	beq .Llayer
	lwz 11,580(5)
	addi 6,5,272
	addi 7,5,544
	add 3,18,11
	li 4,0
	cmpwi 19,0
	beq .LtileWindow
	cmpwi 23,0
	beq .LtileWindow
	add 4,19,11
.LtileWindow:
	mr. 8,26
	beq .LcallTiles
	add 8,26,11
.LcallTiles:
	bl ag_snes_tiles
	b .Llayer
.LflatLayer:
	cmpwi 0,3
	bne .LflatOrigin
	cmpwi 19,0
	bne .LflatOrigin
	addi 11,11,4
.LflatOrigin:
	mulli 5,11,288
	add 5,5,16
	addi 5,5,16
	addi 6,5,2304
	mr 3,18
	mr 4,19
	mr 7,26
	mr 8,9
	mullw 9,10,25
	li 10,64
	bl ag_snes_flat
	b .Llayer

.Lobjects:
	srw 11,24,10
	andi. 0,11,1
	beq .Llayer
	lwz 3,580(17)
	lwz 4,584(17)
	addi 4,4,3
	subf 4,3,4
	srawi. 4,4,2
	ble .Llayer
	mtctr 4
	addi 5,17,20
	addi 6,17,308
	mullw 7,10,25
	lis 8,0x7f7f
	ori 8,8,0x7f7f
	slwi 9,25,4
	cmpwi 1,26,0
	cmpwi 5,19,0
	/* A visible sprite colour has bit 7 set; transparent dots
	 * retain priority 0x40. Compare all four priorities together. */
.LobjectWord:
	lwzx 10,5,3
	cmpwi 10,0
	beq .LobjectNext
	lwzx 11,6,3
	xor 11,11,7
	add 11,11,8
	andc 11,10,11
	andc. 11,11,8
	beq .LobjectNext
	srwi 11,11,7
	mulli 11,11,255
	beq 1,.LobjectVisible
	lwzx 12,26,3
	andc. 11,11,12
	beq .LobjectNext
.LobjectVisible:
	srwi 12,10,2
	and 12,12,9
	cmpwi 11,-1
	beq .LobjectStore
	lwzx 0,18,3
	and 10,10,11
	andc 0,0,11
	or 10,10,0
	beq 5,.LobjectStore
	lwzx 0,19,3
	and 12,12,11
	andc 0,0,11
	or 12,12,0
.LobjectStore:
	stwx 10,18,3
	beq 5,.LobjectNext
	stwx 12,19,3
.LobjectNext:
	addi 3,3,4
	bdnz .LobjectWord
	b .Llayer
.LscreenDone:
	lmw 14,40(1)
	lwz 0,116(1)
	mtlr 0
	addi 1,1,112
	blr
	.size ag_snes_screen,.-ag_snes_screen
