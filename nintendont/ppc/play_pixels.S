/* GPL-2.0-only. Broadway EABI.
 * ag_buttons(table, held, column) maps a zero-terminated Button array.
 * Column is the byte offset of one input mask, or 12 for Wii | Classic.
 * Checking idle devices before reading the table avoids eight scans/frame. */
	.text
	.balign 4
	.globl ag_buttons
	.type ag_buttons,@function
ag_buttons:
	mr 6,3
	li 3,0
	cmpwi 4,0
	beqlr
	cmpwi 5,12
	beq .Lcombined
.Lsingle:
	lwz 7,12(6)
	lwzx 8,6,5
	cmpwi 7,0
	beqlr
	and. 8,8,4
	addi 6,6,16
	beq .Lsingle
	or 3,3,7
	b .Lsingle
.Lcombined:
	lwz 7,12(6)
	lwz 8,4(6)
	lwz 9,8(6)
	cmpwi 7,0
	beqlr
	or 8,8,9
	and. 8,8,4
	addi 6,6,16
	beq .Lcombined
	or 3,3,7
	b .Lcombined
	.size ag_buttons,.-ag_buttons

/* ag_thumbnail(dst, src, width, height, pitch) for 112 x 84 RGB565.
 * Both buffers are tiled 4x4. Cache the 112 source column byte offsets
 * in a 224-byte stack table. Do the divisions only once per column/row.
 * Stack frame reserves the first 16 bytes for linkage and padding. */
	.balign 4
	.globl ag_thumbnail
	.type ag_thumbnail,@function
ag_thumbnail:
	stwu 1,-240(1)
	li 8,112
	mtctr 8
	li 9,0
	addi 10,1,16
.Lcolumns:
	divwu 11,9,8
	add 9,9,5
	clrrwi 12,11,2
	andi. 11,11,3
	slwi 12,12,3
	slwi 11,11,1
	or 11,11,12
	sth 11,0(10)
	addi 10,10,2
	bdnz .Lcolumns
	li 5,0
	li 8,84
.Lrows:
	mullw 9,5,6
	divwu 9,9,8
	clrrwi 10,9,2
	mullw 10,10,7
	andi. 9,9,3
	slwi 9,9,3
	slwi 10,10,1
	add 9,9,10
	add 9,9,4
	/* r10 points into the output tile strip, r11 into the offsets. */
	clrrwi 10,5,2
	mulli 10,10,224
	andi. 11,5,3
	slwi 11,11,3
	add 10,10,11
	add 10,10,3
	addi 11,1,16
	li 12,28
	mtctr 12
.Lfour:
	.irp n,0,2,4,6
	lhz 12,\n(11)
	lhzx 0,9,12
	sth 0,\n(10)
	.endr
	addi 10,10,32
	addi 11,11,8
	bdnz .Lfour
	addi 5,5,1
	cmpwi 5,84
	blt .Lrows
	addi 1,1,240
	blr
	.size ag_thumbnail,.-ag_thumbnail
