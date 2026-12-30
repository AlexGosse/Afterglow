/* GPL-2.0-or-later. Split the shelf buffer once in place. The input's
 * terminating NUL has been validated by readList. The add callback is
 * the same function used for individual records. */
	.text
	.balign 4
	.globl ag_shelf_read
	.type ag_shelf_read,@function
ag_shelf_read:
	stwu 1,-64(1)
	mflr 0
	stw 0,68(1)
	stmw 22,24(1)
	mr 22,3
	mr 23,4
	mr 24,5
	mr 25,6
	mr 26,7
	mr 27,8
	mr 28,9
.Lstart:
	lbz 5,0(23)
	cmpwi 5,0
	beq .Ldone
	addi 29,23,-1
	li 30,0
.Lscan:
	lbzu 5,1(29)
	cmpwi 5,10
	beq .Lsplit
	cmpwi 5,0
	beq .Lbad
	cmpwi 5,13
	bne .Lscan
	cmpwi 30,0
	bne .Lscan
	mr 30,29
	b .Lscan
.Lsplit:
	/* Only cut at the first CR after finding the terminating LF. */
	li 0,0
	stb 0,0(29)
	cmpwi 30,0
	beq .Lkind
	stb 0,0(30)
.Lkind:
	lbz 5,0(23)
	cmpwi 5,0
	beq .Lnext
	cmpwi 5,35
	bne .Lgame
	/* The only recognized directive is "#folder" followed by TAB. */
	.macro check offset,byte
	lbz 5,\offset(23)
	cmpwi 5,\byte
	bne .Lnext
	.endm
	check 1,102
	check 2,111
	check 3,108
	check 4,100
	check 5,101
	check 6,114
	check 7,9
	cmpwi 25,0
	beq .Lnext
	lwz 31,0(26)
	cmpw 31,27
	bge .Lbad
	addi 3,23,8
	bl strdup
	slwi 4,31,2
	stwx 3,25,4
	cmpwi 3,0
	beq .Lbad
	addi 31,31,1
	stw 31,0(26)
	b .Lnext
.Lgame:
	lwz 5,8(22)
	cmpw 5,24
	bge .Lbad
	/* Reuse the first CR or LF position for the record size limit. */
	cmpwi 30,0
	bne .Llength
	mr 30,29
.Llength:
	subf 5,23,30
	mr 3,22
	mr 4,23
	mtctr 28
	bctrl
	clrlwi. 3,3,24
	beq .Lbad
.Lnext:
	addi 23,29,1
	b .Lstart
.Ldone:
	lwz 5,8(22)
	cmpw 5,24
	bne .Lbad
	lwz 5,0(26)
	cmpwi 5,0
	beq .Lbad
	li 3,1
	b .Lexit
.Lbad:
	li 3,0
.Lexit:
	lmw 22,24(1)
	lwz 0,68(1)
	mtlr 0
	addi 1,1,64
	blr
	.size ag_shelf_read,.-ag_shelf_read

	/* After all records have passed addGame, their system and ID
	 * are already validated. Match GC + exact six-byte ID without
	 * rebuilding a Favorite. Move the settings record to the end. */
	.globl ag_shelf_hide
	.type ag_shelf_hide,@function
ag_shelf_hide:
	lwz 6,4(3)
	lwz 7,8(3)
	li 8,-1
	li 9,0
	li 10,0
	cmpwi 7,0
	blelr
	mtctr 7
.Lfind:
	lbz 11,9(6)
	cmpwi 11,0
	bne .Lapp
	cmpwi 9,0
	bne .Ladvance
	lwz 11,0(6)
	li 12,0
.Lid:
	lbzx 0,4,12
	lbzx 7,11,12
	cmpw 0,7
	bne .Ladvance
	addi 12,12,1
	cmpwi 12,10
	blt .Lid
	li 9,1
	cmpwi 8,0
	bge .Lmove
	b .Ladvance
.Lapp:
	cmpwi 11,6
	bne .Ladvance
	cmpwi 8,0
	bge .Ladvance
	addi 11,6,12
	li 12,0
.Ltitle:
	lbzx 0,5,12
	lbzx 7,11,12
	cmpw 0,7
	bne .Ladvance
	addi 12,12,1
	cmpwi 7,0
	bne .Ltitle
	mr 8,10
	cmpwi 9,0
	bne .Lmove
.Ladvance:
	addi 6,6,88
	addi 10,10,1
	bdnz .Lfind
	blr
.Lmove:
	stwu 1,-112(1)
	mflr 0
	stw 0,116(1)
	stw 31,108(1)
	stw 8,12(3)
	lwz 7,8(3)
	addi 7,7,-1
	stw 7,8(3)
	lwz 6,4(3)
	mulli 8,8,88
	mulli 7,7,88
	add 3,6,8
	add 31,6,7
	subf. 5,8,7
	beq .Lrestore
	li 10,22
	mtctr 10
	li 11,0
	addi 12,1,16
.Lsave:
	lwzx 9,3,11
	stwx 9,12,11
	addi 11,11,4
	bdnz .Lsave
	addi 4,3,88
	bl memmove
	li 10,22
	mtctr 10
	li 11,0
	addi 12,1,16
.Lput:
	lwzx 9,12,11
	stwx 9,31,11
	addi 11,11,4
	bdnz .Lput
.Lrestore:
	lwz 0,116(1)
	lwz 31,108(1)
	mtlr 0
	addi 1,1,112
	blr
	.size ag_shelf_hide,.-ag_shelf_hide
