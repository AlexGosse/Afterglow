/* GPL-2.0-or-later. Broadway shelf serialization for both Shelf_Save and
 * ShelfFix. r3 aligned output or NULL for the allocation size, r4 folders,
 * r5 folder count, r6 records, r7 record count including the hidden entry,
 * r8 signature, r9 stride (4: raw lines, 88: Item), r10 hidden index or -1.
 * The output length excludes the trailing NUL, as Page_WriteFile expects. */
	.text
	.balign 4
	.globl ag_shelf_write
	.type ag_shelf_write,@function
ag_shelf_write:
	stwu 1,-64(1)
	stmw 24,32(1)
	mr 24,3
	mr 25,4
	mr 26,5
	mr 27,6
	mr 28,7
	mr 29,9
	mr 30,10
	cmpwi 3,0
	beq .Lsize

	/* "#shelf 1" and a tab. */
	lis 11,0x2373
	ori 11,11,0x6865
	lis 12,0x6c66
	ori 12,12,0x2031
	stw 11,0(3)
	stw 12,4(3)
	li 11,9
	stb 11,8(3)
	addi 31,3,9
	/* Base-10 count, written backwards into stack scratch. */
	addi 4,1,28
	li 5,10
.Ldecimal:
	divwu 6,7,5
	mulli 9,6,10
	subf 9,9,7
	addi 9,9,48
	stbu 9,-1(4)
	mr. 7,6
	bne .Ldecimal
	addi 6,1,28
	subf 6,4,6
	mtctr 6
.Ldigits:
	lbz 9,0(4)
	addi 4,4,1
	stb 9,0(31)
	addi 31,31,1
	bdnz .Ldigits
	stb 11,0(31)
	li 6,8
	mtctr 6
.Lhex:
	rotlwi 8,8,4
	clrlwi 9,8,28
	cmpwi 9,10
	blt .Lnumber
	addi 9,9,7
.Lnumber:
	addi 9,9,48
	stbu 9,1(31)
	bdnz .Lhex
	li 12,10
	stbu 12,1(31)
	cmpwi 26,0
	ble .Lgames
.Lfolder:
	/* Variable length records have no alignment guarantee. */
	.macro emit byte
	li 0,\byte
	stbu 0,1(31)
	.endm
	emit 35
	emit 102
	emit 111
	emit 108
	emit 100
	emit 101
	emit 114
	emit 9
	lwz 4,0(25)
	addi 25,25,4
.LfolderByte:
	lbz 5,0(4)
	cmpwi 5,0
	beq .LfolderEnd
	stbu 5,1(31)
	addi 4,4,1
	b .LfolderByte
.LfolderEnd:
	stbu 12,1(31)
	addic. 26,26,-1
	bne .Lfolder
.Lgames:
	cmpwi 28,0
	ble .Lfinish
	addi 6,28,-1
	mullw 6,6,29
	add 6,27,6
	mtctr 28
.Lrecord:
	cmpwi 30,0
	bne .Lnormal
	lwz 4,0(6)
	b .Lline
.Lnormal:
	lwz 4,0(27)
	add 27,27,29
.Lline:
	addi 30,30,-1
	addi 4,4,-1
	cmpwi 29,4
	beq .Lraw
.LitemByte:
	lbzu 5,1(4)
	cmpwi 5,0
	beq .Lnewline
	stbu 5,1(31)
	b .LitemByte
.Lraw:
	lbzu 5,1(4)
	cmpwi 5,0
	beq .Lnewline
	cmpwi 5,10
	beq .Lnewline
	stbu 5,1(31)
	b .Lraw
.Lnewline:
	stbu 12,1(31)
	bdnz .Lrecord
.Lfinish:
	li 0,0
	stbu 0,1(31)
	subf 3,24,31
	b .Ldone

.Lsize:
	/* Match existing allocations. Keep libc's optimized strlen. */
	mflr 0
	stw 0,68(1)
	li 24,64
	cmpwi 26,0
	ble .LsizeGames
.LsizeFolder:
	lwz 3,0(25)
	addi 25,25,4
	bl strlen
	add 24,24,3
	addi 24,24,10
	addic. 26,26,-1
	bne .LsizeFolder
.LsizeGames:
	cmpwi 28,0
	ble .LsizeDone
	li 30,1
	cmpwi 29,4
	bne .LsizeRecord
	li 30,2
.LsizeRecord:
	lwz 3,0(27)
	add 27,27,29
	bl strlen
	add 24,24,3
	add 24,24,30
	addic. 28,28,-1
	bne .LsizeRecord
.LsizeDone:
	lwz 0,68(1)
	mr 3,24
	mtlr 0
.Ldone:
	lmw 24,32(1)
	addi 1,1,64
	blr
	.size ag_shelf_write,.-ag_shelf_write
