/* GPL-2.0-or-later. Wii EABI. Process one pre-split shelf record in place,
 * without copying or modifying its text. r3 = List *, r4 = NUL-terminated
 * record without CR/LF, r5 = system code table, r6 = number of systems.
 * readList checks list capacity and addGame checks the record length. */
	.text
	.balign 4
	.globl ag_shelf_add
	.type ag_shelf_add,@function
ag_shelf_add:
	/* Match the whole first field, including the tab delimiter. */
	mtctr 6
	li 7,0
.Lsystem:
	lwz 8,0(5)
	mr 6,4
.Lcompare:
	lbz 9,0(8)
	lbz 10,0(6)
	cmpwi 9,0
	beq .Ldelimiter
	cmpw 9,10
	addi 6,6,1
	addi 8,8,1
	beq .Lcompare
	b .Lnext
.Ldelimiter:
	cmpwi 10,9
	beq .Lid
.Lnext:
	addi 5,5,4
	addi 7,7,1
	bdnz .Lsystem
.Lreject:
	li 3,0
	blr
.Lid:
	/* An ID has room for seven bytes and its NUL. */
	li 8,8
	mtctr 8
.LidByte:
	lbzu 9,1(6)
	cmpwi 9,0
	beq .Lreject
	cmpwi 9,9
	beq .Ltitle
	bdnz .LidByte
	b .Lreject
.Ltitle:
	addi 8,6,1
.LtitleByte:
	lbzu 9,1(6)
	cmpwi 9,0
	beq .Lreject
	cmpwi 9,9
	bne .LtitleByte
	subf 9,8,6
	cmpwi 9,63
	ble .Lpath
	li 9,63
.Lpath:
	/* Only the title is truncated. Require 1..255 path bytes. */
	addi 11,6,1
	li 10,256
	mtctr 10
.LpathByte:
	lbzu 12,1(6)
	cmpwi 12,0
	beq .LpathEnd
	cmpwi 12,9
	beq .LpathEnd
	bdnz .LpathByte
	b .Lreject
.LpathEnd:
	cmpw 6,11
	beq .Lreject
	li 10,2
	cmpwi 12,0
	beq .Litem
	/* A missing, empty or oversize picture field means NO_PICTURE.
	 * Program and argument fields never affect shelf metadata. */
	addi 11,6,1
	li 12,128
	mtctr 12
.Lpicture:
	lbzu 12,1(6)
	cmpwi 12,0
	beq .LpictureEnd
	cmpwi 12,9
	beq .LpictureEnd
	bdnz .Lpicture
	b .Litem
.LpictureEnd:
	cmpw 6,11
	beq .Litem
	li 10,0
.Litem:
	lwz 5,8(3)
	lwz 6,4(3)
	mulli 11,5,88
	add 6,6,11
	stw 4,0(6)
	li 0,0
	.irp off,4,8,12,16,20,24,28,32,36,40,44,48,52,56,60,64,68,72,76,80,84
	stw 0,\off(6)
	.endr
	stb 10,8(6)
	stb 7,9(6)
	/* Match Favorite_Parse's title conversion after truncating to
	 * 63 source bytes. The font's only accent is UTF-8 é at index 127. */
	addi 6,6,12
	add 9,8,9
.Lchar:
	cmplw 8,9
	bge .Ldone
	lbz 10,0(8)
	addi 8,8,1
	cmpwi 10,32
	blt .Lchar
	cmpwi 10,127
	blt .Lwrite
	cmpwi 10,192
	blt .Lchar
	cmpwi 10,195
	bne .Lunknown
	cmplw 8,9
	bge .Lunknown
	lbz 11,0(8)
	cmpwi 11,169
	bne .Lunknown
	addi 8,8,1
	li 10,127
	b .Lwrite
.Lunknown:
	li 10,63
.Lwrite:
	stb 10,0(6)
	addi 6,6,1
	b .Lchar
.Ldone:
	addi 5,5,1
	stw 5,8(3)
	li 3,1
	blr
	.size ag_shelf_add,.-ag_shelf_add
