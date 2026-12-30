/* GPL-2.0-or-later. Per-folder shelf index. Each bucket stores a 1-based
 * record number or zero. The entry name lives in the original shelf line.
 * Names of 256 bytes or more cannot match a decoded FatFs name. */
	.text
	.balign 4
	.globl ag_fix_index
	.type ag_fix_index,@function
ag_fix_index:
	/* r3 index, r4 zero-based record, r5 first entry byte, r6 length */
	cmplwi 6,256
	bgelr
	slwi 6,6,2
	slwi 7,4,3
	lwzx 8,3,6
	add 7,3,7
	addi 4,4,1
	stw 5,1024(7)
	stw 8,1028(7)
	stwx 4,3,6
	blr
	.size ag_fix_index,.-ag_fix_index

	.globl ag_fix_known
	.type ag_fix_known,@function
ag_fix_known:
	/* r3 index, r4 file name, r5 length, r6 seen. Check every
	 * match, including both discs or multiple games in one directory. */
	cmplwi 5,256
	bge .Lnone
	slwi 7,5,2
	lwzx 7,3,7
	cmpwi 7,0
	beq .Lnone
	stwu 1,-48(1)
	mflr 0
	stw 0,52(1)
	stmw 25,20(1)
	addi 25,3,1024
	mr 26,4
	mr 27,5
	mr 28,6
	addi 29,7,-1
	li 30,0
.Lcandidate:
	slwi 31,29,3
	lwzx 3,25,31
	mr 4,26
	mr 5,27
	bl strncasecmp
	cmpwi 3,0
	bne .Lnext
	li 30,1
	stbx 30,28,29
.Lnext:
	add 31,25,31
	lwz 29,4(31)
	addic. 29,29,-1
	bge .Lcandidate
	mr 3,30
	lmw 25,20(1)
	lwz 0,52(1)
	mtlr 0
	addi 1,1,48
	blr
.Lnone:
	li 3,0
	blr
	.size ag_fix_known,.-ag_fix_known

	/* Build directly from the immutable records. A missing, empty or
	 * oversized fourth field would become "" in the C path and cannot
	 * satisfy the required slash. Never scan into the next field. */
	.globl ag_fix_prepare
	.type ag_fix_prepare,@function
ag_fix_prepare:
	stwu 1,-64(1)
	mflr 0
	stw 0,68(1)
	stw 19,12(1)
	stmw 20,16(1)
	mr 19,8
	mr 20,3
	mr 21,4
	mr 22,5
	mr 23,6
	mr 24,7
	li 26,-1
	li 27,0
	cmpwi 20,0
	beq .Lprefix
	li 8,64
	mtctr 8
	mr 9,20
.Lclear:
	stw 27,0(9)
	stw 27,4(9)
	stw 27,8(9)
	stw 27,12(9)
	addi 9,9,16
	bdnz .Lclear
.Lprefix:
	cmpwi 22,0
	ble .Lreturn
	li 25,-1
.LprefixByte:
	addi 25,25,1
	lbzx 8,24,25
	cmpwi 8,0
	bne .LprefixByte
.Lrecord:
	lwz 28,0(21)
	li 8,3
	mtctr 8
	addi 28,28,-1
.Ltab:
	lbzu 8,1(28)
	cmpwi 8,0
	beq .Ladvance
	cmpwi 8,9
	bne .Ltab
	bdnz .Ltab
	mr 30,28
	addi 28,28,1
	mr 29,28
	li 8,300
	mtctr 8
.Lpath:
	lbzu 8,1(30)
	cmpwi 8,0
	beq .Lboundary
	addi 9,8,-9
	cmplwi 9,1
	ble .Lboundary
	cmpwi 8,58
	bne .Lcontinue
	cmpw 29,28
	bne .Lcontinue
	addi 29,30,1
.Lcontinue:
	bdnz .Lpath
	b .Ladvance
.Lboundary:
	subf 8,29,30
	cmplw 8,25
	ble .Ladvance
	lbzx 8,29,25
	cmpwi 8,47
	bne .Ladvance
	mr 3,29
	mr 4,24
	mr 5,25
	bl strncasecmp
	cmpwi 3,0
	bne .Ladvance
	mr 3,28
	mr 4,23
	bl ag_fix_same
	cmpwi 3,0
	bne .Lsame
	/* First other-drive match is a template only until a local match. */
	cmpwi 26,0
	bge .Ladvance
	mr 26,27
	b .Ladvance
.Lsame:
	mr 26,27
	/* seen[i] is 0 for unmatched, 1 for present, 2 for a covered
	 * path and 6 for a covered usb* path. Keep earlier matches. */
	lbzx 8,19,27
	cmpwi 8,0
	bne .Lbucket
	li 8,2
	lbz 9,0(28)
	cmpwi 9,117
	bne .Lcovered
	lbz 9,1(28)
	cmpwi 9,115
	bne .Lcovered
	lbz 9,2(28)
	cmpwi 9,98
	bne .Lcovered
	li 8,6
.Lcovered:
	stbx 8,19,27
.Lbucket:
	cmpwi 20,0
	beq .Ladvance
	add 31,29,25
	addi 5,31,1
	mr 31,5
.Lsegment:
	cmplw 31,30
	bge .Ladd
	lbz 8,0(31)
	cmpwi 8,47
	beq .Ladd
	addi 31,31,1
	b .Lsegment
.Ladd:
	mr 3,20
	mr 4,27
	subf 6,5,31
	bl ag_fix_index
.Ladvance:
	addi 21,21,4
	addi 27,27,1
	cmpw 27,22
	blt .Lrecord
.Lreturn:
	mr 3,26
	lwz 19,12(1)
	lmw 20,16(1)
	lwz 0,68(1)
	mtlr 0
	addi 1,1,64
	blr
	.size ag_fix_prepare,.-ag_fix_prepare

	/* r3 line, r4 count, r5 seen, r6 selected lines, r7 status bits.
	 * Return -1 when any path is outside the scanned folders. Check
	 * Brawl and Project M only on retained records, before insertions. */
	.globl ag_fix_collect
	.type ag_fix_collect,@function
ag_fix_collect:
	li 8,0
	li 9,0
	cmpwi 4,0
	ble .Lcollected
	mtctr 4
.Litem:
	lbz 10,0(5)
	cmpwi 10,0
	beq .Linvalid
	cmpwi 10,1
	beq .Lretain
	andi. 10,10,4
	or 9,9,10
	b .Lmore
.Lretain:
	lwz 10,0(3)
	stw 10,0(6)
	addi 6,6,4
	addi 8,8,1
	andi. 0,9,1
	bne .LcheckPM
	/* "WII\tRSBE01\t" */
	.macro expect offset,byte
	lbz 11,\offset(10)
	cmpwi 11,\byte
	bne .LcheckPM
	.endm
	expect 0,87
	expect 1,73
	expect 2,73
	expect 3,9
	expect 4,82
	expect 5,83
	expect 6,66
	expect 7,69
	expect 8,48
	expect 9,49
	expect 10,9
	ori 9,9,1
.LcheckPM:
	andi. 0,9,2
	bne .Lmore
	addi 10,10,-1
.Lbyte:
	lbzu 11,1(10)
	cmpwi 11,0
	beq .Lmore
	cmpwi 11,9
	bne .Lbyte
	/* "\tplaypm="; advance from the tab on mismatch so that a
	 * second tab in a partial match is still considered. */
	.macro match_pm offset,byte
	lbz 11,\offset(10)
	cmpwi 11,\byte
	bne .Lbyte
	.endm
	match_pm 1,112
	match_pm 2,108
	match_pm 3,97
	match_pm 4,121
	match_pm 5,112
	match_pm 6,109
	match_pm 7,61
	ori 9,9,2
.Lmore:
	addi 3,3,4
	addi 5,5,1
	bdnz .Litem
.Lcollected:
	stw 9,0(7)
	mr 3,8
	blr
.Linvalid:
	li 3,-1
	blr
	.size ag_fix_collect,.-ag_fix_collect
