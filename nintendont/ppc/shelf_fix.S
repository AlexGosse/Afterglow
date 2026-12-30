/* GPL-2.0-or-later. Broadway shelf repair, independent of the filesystem.
 * Field boundaries differ from the pre-split shelf parser: LF ends the
 * requested field, but only TAB advances the field number. */
	.text
	.balign 4
	.globl ag_fix_field
	.type ag_fix_field,@function
ag_fix_field:
	/* r3 record, r4 field, r5 output, r6 capacity including terminator.
	 * Return the field start in the original record for successful copies.
	 * Don't modify the tail of the destination on oversized input. */
	cmpwi 4,0
	ble .Lstart
	mtctr 4
	addi 3,3,-1
.Lskip:
	lbzu 7,1(3)
	cmpwi 7,0
	beq .Lzero
	cmpwi 7,9
	bne .Lskip
	bdnz .Lskip
	addi 3,3,1
.Lstart:
	mr 8,3
	addi 8,8,-1
.Lscan:
	lbzu 7,1(8)
	cmpwi 7,0
	beq .Lsize
	addi 7,7,-9
	cmplwi 7,1
	bgt .Lscan
.Lsize:
	subf. 8,3,8
	beq .Lzero
	cmplw 8,6
	bge .Lzero
	mtctr 8
	addi 9,3,-1
	addi 5,5,-1
.Lcopy:
	lbzu 7,1(9)
	stbu 7,1(5)
	bdnz .Lcopy
	addi 5,5,1
.Lzero:
	li 7,0
	stb 7,0(5)
	blr
	.size ag_fix_field,.-ag_fix_field

	.globl ag_fix_system
	.type ag_fix_system,@function
ag_fix_system:
	/* Use the launcher's system table. All entries fit in seven bytes. */
	mr 6,3
	li 3,0
	mtctr 5
.Lsystem:
	lwz 7,0(4)
	mr 8,6
.Lcompare:
	lbz 9,0(7)
	lbz 10,0(8)
	cmpwi 9,0
	beq .Lend
	cmpw 9,10
	addi 7,7,1
	addi 8,8,1
	beq .Lcompare
	b .Lnext
.Lend:
	cmpwi 10,0
	beqlr
	addi 10,10,-9
	cmplwi 10,1
	blelr
.Lnext:
	addi 3,3,1
	addi 4,4,4
	bdnz .Lsystem
	blr
	.size ag_fix_system,.-ag_fix_system

	.globl ag_fix_insert
	.type ag_fix_insert,@function
ag_fix_insert:
	/* r3 array, r4 count, r5 new record, r6 systems, r7 count.
	 * The existing shelf can be manually ordered. Walk back only until
	 * the first equal or earlier key, preserving that exact order. */
	stwu 1,-320(1)
	mflr 0
	stw 0,324(1)
	stmw 26,296(1)
	slwi 4,4,2
	mr 26,3
	add 27,3,4
	mr 28,5
	mr 29,6
	mr 30,7
	cmplw 27,26
	beq .Lplace
	mr 3,28
	mr 4,29
	mr 5,30
	bl ag_fix_system
	mr 31,3
	mr 3,28
	li 4,2
	addi 5,1,32
	li 6,128
	bl ag_fix_field
.Lprevious:
	lwz 3,-4(27)
	mr 4,29
	mr 5,30
	bl ag_fix_system
	cmpw 31,3
	bgt .Lplace
	blt .Lmove
	lwz 3,-4(27)
	li 4,2
	addi 5,1,160
	li 6,128
	bl ag_fix_field
	addi 3,1,32
	addi 4,1,160
	bl strcasecmp
	cmpwi 3,0
	bge .Lplace
.Lmove:
	lwzu 3,-4(27)
	stw 3,4(27)
	cmplw 27,26
	bne .Lprevious
.Lplace:
	stw 28,0(27)
	lmw 26,296(1)
	lwz 0,324(1)
	mtlr 0
	addi 1,1,320
	blr
	.size ag_fix_insert,.-ag_fix_insert
