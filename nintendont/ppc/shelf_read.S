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
