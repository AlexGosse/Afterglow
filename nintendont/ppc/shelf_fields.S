/* GPL-2.0-or-later. Wii EABI. Shelf records are NUL-terminated tab-separated
 * strings with no padding. Use byte loads so unaligned and last fields work. */
	.text
	.balign 4
	.globl ag_shelf_field
	.type ag_shelf_field,@function
ag_shelf_field:
	/* r3 = line, r4 = zero-based field, r5 = length output.
	 * Absent fields yield the end of the line and zero length. */
	cmpwi 4,0
	beq .Lmeasure
.Lseek:
	lbz 6,0(3)
	cmpwi 6,0
	beq .Lmeasure
	cmpwi 6,9
	addi 3,3,1
	bne .Lseek
	addic. 4,4,-1
	bne .Lseek
.Lmeasure:
	mr 7,3
.Llength:
	lbz 6,0(7)
	cmpwi 6,0
	beq .Lend
	cmpwi 6,9
	beq .Lend
	addi 7,7,1
	b .Llength
.Lend:
	subf 7,3,7
	stw 7,0(5)
	blr
	.size ag_shelf_field,.-ag_shelf_field

	.globl ag_shelf_match
	.type ag_shelf_match,@function
ag_shelf_match:
	/* r3 = line, r4 = literal game path or @SYS/id, r5 = SYS length
	 * (zero for literal paths), r6 = end output. Return the old cover
	 * field or NULL. Reject nonmatching records before searching flags. */
	mr 7,3
	cmpwi 5,0
	beq .Lliteral
	addi 4,4,1
	mtctr 5
.Lsys:
	lbz 8,0(7)
	lbz 9,0(4)
	cmpw 8,9
	bne .Lmiss
	addi 4,4,1
	addi 7,7,1
	bdnz .Lsys
	lbz 8,0(7)
	cmpwi 8,9
	bne .Lmiss
	addi 4,4,1
	addi 7,7,1
	li 8,6
	mtctr 8
.Lid:
	lbz 8,0(7)
	lbz 9,0(4)
	cmpwi 8,0
	beq .Lmiss
	cmpw 8,9
	bne .Lmiss
	addi 4,4,1
	addi 7,7,1
	bdnz .Lid
	lbz 8,0(7)
	cmpwi 8,9
	bne .Lmiss
	addi 7,7,1
	li 10,2
	b .Lskip
.Lliteral:
	li 10,3
.Lskip:
	lbz 8,0(7)
	cmpwi 8,0
	beq .Lmiss
	addi 7,7,1
	cmpwi 8,9
	bne .Lskip
	addic. 10,10,-1
	bne .Lskip
	cmpwi 5,0
	bne .Lpicture
.Lpath:
	lbz 8,0(7)
	lbz 9,0(4)
	cmpwi 9,0
	beq .LpathEnd
	cmpw 8,9
	bne .Lmiss
	addi 4,4,1
	addi 7,7,1
	b .Lpath
.LpathEnd:
	cmpwi 8,9
	bne .Lmiss
	addi 7,7,1
.Lpicture:
	mr 10,7
.LpictureEnd:
	lbz 8,0(10)
	cmpwi 8,0
	beq .Lflags
	cmpwi 8,9
	beq .Lflags
	addi 10,10,1
	b .LpictureEnd
.Lflags:
	/* Preserve the existing exclusion of any tab-prefixed playpm= flag. */
	lbz 8,0(3)
	cmpwi 8,0
	beq .Lmatched
	addi 3,3,1
	cmpwi 8,9
	bne .Lflags
	.macro flag offset,byte
	lbz 8,\offset(3)
	cmpwi 8,\byte
	bne .Lflags
	.endm
	flag 0,112
	flag 1,108
	flag 2,97
	flag 3,121
	flag 4,112
	flag 5,109
	flag 6,61
.Lmiss:
	li 3,0
	blr
.Lmatched:
	stw 10,0(6)
	mr 3,7
	blr
	.size ag_shelf_match,.-ag_shelf_match

	.globl ag_shelf_prune
	.type ag_shelf_prune,@function
ag_shelf_prune:
	/* r3 = items, r4 = slots, r5 = count, r6 = selected item.
	 * Keep the last matching slot, defaulting to zero. The caller waits
	 * for the drawing thread before reusing or freeing the pixel buffers. */
	mr 7,3
	li 3,0
	cmpwi 5,0
	blelr
	mtctr 5
	mr 8,5
.Lfind:
	addi 8,8,-1
	slwi 9,8,3
	add 9,4,9
	lwz 10,4(9)
	cmpwi 10,0
	blt .Lmore
	cmpw 10,6
	bne .Lmore
	mr 3,8
	b .Lprune
.Lmore:
	bdnz .Lfind
.Lprune:
	mtctr 5
	li 8,0
	li 9,0
	li 11,-1
.Ldrop:
	cmpw 8,3
	beq .Lnext
	lwz 10,4(4)
	cmpwi 10,0
	blt .Lnext
	mulli 10,10,88
	add 10,7,10
	stb 9,8(10)
	stw 9,4(10)
	stw 11,4(4)
.Lnext:
	addi 8,8,1
	addi 4,4,8
	bdnz .Ldrop
	blr
	.size ag_shelf_prune,.-ag_shelf_prune
