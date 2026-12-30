/* GPL-2.0-or-later. Wii EABI. Refresh the shelf while retaining resident
 * covers. This is entirely on the main thread. The drawing thread still
 * gets the new list through the existing offer/accept handoff. */
	.text
	.balign 4
	.globl ag_shelf_retain
	.type ag_shelf_retain,@function
ag_shelf_retain:
	/* r3 = old items, r4 = slots, r5 = slot count, r6 = new items,
	 * r7 = new count, r8 = signed halfword remapping array.
	 * Stack: 256 byte-sized bucket heads and 100 links (255 = none). */
	cmpwi 5,0
	blelr
	stwu 1,-416(1)
	stmw 21,372(1)
	addi 22,1,272
	addi 23,1,16
	li 9,-1
	li 10,16
	mtctr 10
	mr 11,23
.LclearHeads:
	stw 9,0(11)
	stw 9,4(11)
	stw 9,8(11)
	stw 9,12(11)
	addi 11,11,16
	bdnz .LclearHeads
	/* Both parsers zero-fill the title. Equal records always generate
	 * equal title bytes. Compare the complete line on every bucket hit. */
	.macro bucket item
	lwz 9,12(\item)
	lwz 10,16(\item)
	lwz 11,20(\item)
	lwz 12,24(\item)
	rotlwi 10,10,5
	rotlwi 12,12,15
	rotlwi 11,11,10
	xor 9,9,10
	xor 11,11,12
	xor 9,9,11
	mulli 9,9,4051
	srwi 10,9,16
	xor 9,9,10
	srwi 10,9,8
	xor 9,9,10
	clrlwi 9,9,24
	.endm
	/* Reverse insertion preserves slot order for duplicate records. */
	mr 24,5
	li 21,0
	li 0,-1
	mtctr 5
.Lindex:
	addi 24,24,-1
	slwi 28,24,1
	slwi 29,24,3
	sthx 0,8,28
	add 29,4,29
	lwz 26,4(29)
	cmpwi 26,0
	blt .Lskip
	addi 21,21,1
	mulli 26,26,88
	add 26,3,26
	bucket 26
	lbzx 10,23,9
	stbx 10,22,24
	stbx 24,23,9
.Lskip:
	bdnz .Lindex
	cmpwi 21,0
	beq .Ldone
	li 24,0
	b .Lcheck
.Lrecord:
	bucket 6
	lbzx 27,23,9
.Lcandidate:
	cmpwi 27,255
	beq .Lnext
	slwi 28,27,1
	lhax 10,8,28
	cmpwi 10,0
	bge .Llink
	slwi 29,27,3
	add 29,4,29
	lwz 26,4(29)
	mulli 26,26,88
	lwzx 26,3,26
	lwz 25,0(6)
.Lcompare:
	lbz 30,0(25)
	lbz 31,0(26)
	addi 25,25,1
	addi 26,26,1
	cmpw 30,31
	bne .Llink
	cmpwi 30,0
	bne .Lcompare
	lwz 10,0(29)
	li 11,1
	sthx 24,8,28
	stw 10,4(6)
	stb 11,8(6)
	addic. 21,21,-1
	beq .Ldone
.Llink:
	lbzx 27,22,27
	b .Lcandidate
.Lnext:
	addi 24,24,1
	addi 6,6,88
.Lcheck:
	cmpw 24,7
	blt .Lrecord
.Ldone:
	lmw 21,372(1)
	addi 1,1,416
	blr
	.size ag_shelf_retain,.-ag_shelf_retain

	.globl ag_shelf_rebind
	.type ag_shelf_rebind,@function
ag_shelf_rebind:
	/* Rebind only after the drawing thread accepts the replacement. */
	cmpwi 4,0
	blelr
	mtctr 4
.Lbind:
	lha 6,0(5)
	addi 5,5,2
	stw 6,4(3)
	addi 3,3,8
	bdnz .Lbind
	blr
	.size ag_shelf_rebind,.-ag_shelf_rebind

	.globl ag_shelf_lines
	.type ag_shelf_lines,@function
ag_shelf_lines:
	/* Reconstruct file order. The hidden settings item, if present,
	 * lives at items[count] and belongs at index own. */
	cmpwi 3,0
	beqlr
	cmpwi 6,0
	blt .Lvisible
	mulli 7,5,88
	lwzx 7,4,7
	slwi 6,6,2
	stwx 7,3,6
	add 6,3,6
.Lvisible:
	cmpwi 5,0
	blelr
	mtctr 5
.Lline:
	cmpw 3,6
	bne .Lcopy
	addi 3,3,4
.Lcopy:
	lwz 7,0(4)
	addi 4,4,88
	stw 7,0(3)
	addi 3,3,4
	bdnz .Lline
	blr
	.size ag_shelf_lines,.-ag_shelf_lines
