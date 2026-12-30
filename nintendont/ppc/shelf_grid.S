/* GPL-2.0-or-later. Wii EABI. Visible shelf traversal and pointer targeting.
 * Inputs share the Item layout asserted in shelf.c. */
	.text
	.balign 4
	.globl ag_shelf_grid
	.type ag_shelf_grid,@function
ag_shelf_grid:
	/* r3 = items, r4 = count, r5 = first, r6 = selected, r7 = compact,
	 * r8 = { offset, width, height, headingTop, end, top, bottom }.
	 * Selected cover is enlarged and drawn last by the caller. */
	cmpw 5,4
	bgelr
	mflr 0
	stwu 1,-112(1)
	stw 0,116(1)
	stmw 27,28(1)
	.irp reg,24,25,26,27,28,29,30,31
	stfd \reg,48+(\reg-24)*8(1)
	.endr
	lfs 24,0(8)
	lfs 25,4(8)
	lfs 26,8(8)
	lfs 27,12(8)
	lfs 28,16(8)
	lfs 29,20(8)
	lfs 30,24(8)
	mulli 9,5,88
	add 31,3,9
	mr 30,5
	mr 29,4
	mr 28,6
	li 27,-2
	cmpwi 7,0
	bne .Lvisible
	li 27,-1
	cmpwi 5,0
	beq .Lvisible
	lbz 27,-79(31)
.Lvisible:
	lfs 31,80(31)
	fadds 31,31,24
	fcmpu 0,31,28
	bge .Ldone
	cmpwi 27,-2
	beq .Lcover
	lbz 9,9(31)
	cmpw 9,27
	beq .Lcover
	mr 27,9
	fcmpu 0,31,27
	ble .Lcover
	mr 3,31
	fmr 1,31
	bl ag_grid_heading
.Lcover:
	cmpw 30,28
	beq .Lnext
	fcmpu 0,31,30
	bge .Lnext
	fadds 0,31,26
	fcmpu 0,0,29
	ble .Lnext
	mr 3,31
	fmr 1,31
	fmr 2,25
	fmr 3,26
	bl ag_grid_cover
.Lnext:
	addi 30,30,1
	addi 31,31,88
	cmpw 30,29
	blt .Lvisible
.Ldone:
	lwz 0,116(1)
	lmw 27,28(1)
	.irp reg,24,25,26,27,28,29,30,31
	lfd \reg,48+(\reg-24)*8(1)
	.endr
	mtlr 0
	addi 1,1,112
	blr
	.size ag_shelf_grid,.-ag_shelf_grid

	.globl ag_shelf_point
	.type ag_shelf_point,@function
ag_shelf_point:
	/* r3 = items, r4 = count, r5 = first, r6 = selected,
	 * r7 = { scroll, top, end, px, py, width, height }.
	 * Keep subtract/add order to preserve hits on fractional scroll edges. */
	mulli 8,5,88
	add 8,3,8
	mr 3,6
	subf. 4,5,4
	blelr
	mtctr 4
	lfs 1,0(7)
	lfs 2,4(7)
	lfs 3,8(7)
	lfs 4,12(7)
	lfs 5,16(7)
	lfs 6,20(7)
	lfs 7,24(7)
.Ltest:
	lfs 8,80(8)
	lfs 9,76(8)
	fcmpu 0,8,3
	bgtlr
	fcmpu 0,4,9
	blt .Ladvance
	fadds 9,9,6
	fcmpu 0,4,9
	bge .Ladvance
	fsubs 8,8,1
	fadds 8,8,2
	fcmpu 0,5,8
	blt .Ladvance
	fadds 8,8,7
	fcmpu 0,5,8
	bge .Ladvance
	mr 3,5
.Ladvance:
	addi 8,8,88
	addi 5,5,1
	bdnz .Ltest
	blr
	.size ag_shelf_point,.-ag_shelf_point
