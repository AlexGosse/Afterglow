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
