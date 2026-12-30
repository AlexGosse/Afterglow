/* GPL-2.0-or-later. Wii EABI. Visible shelf traversal and pointer targeting.
 * Inputs share the Item layout asserted in shelf.c. */
	.text
	.balign 4
	.globl ag_shelf_grid
	.type ag_shelf_grid,@function
ag_shelf_grid:
	/* r3 = items, r4 = count, r5 = first, r6 = selected, r7 = compact,
	 * r8 = { offset, width, height, headingTop, end, top, bottom },
	 * r9 = system name pointers.
	 * Selected cover is enlarged and drawn last by the caller. */
	cmpw 5,4
	bgelr
	mflr 0
	stwu 1,-112(1)
	stw 0,116(1)
	stmw 26,24(1)
	mr 26,9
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
	lis 3,.Lgeo@ha
	addi 3,3,.Lgeo@l
	lfs 1,0(3)
	fsubs 1,31,1
	bl floorf
	fmr 2,1
	lfs 1,76(31)
	fsubs 3,2,2
	li 3,1
	slwi 4,27,2
	lwzx 4,26,4
	lis 5,0xecd0
	ori 5,5,0xdcff
	bl Draw_Text
.Lcover:
	cmpw 30,28
	beq .Lnext
	fcmpu 0,31,30
	bge .Lnext
	fadds 0,31,26
	fcmpu 0,0,29
	ble .Lnext
	mr 3,31
	li 4,0
	lfs 1,76(31)
	fmr 2,31
	fmr 3,25
	fmr 4,26
	bl ag_shelf_cover
.Lnext:
	addi 30,30,1
	addi 31,31,88
	cmpw 30,29
	blt .Lvisible
.Ldone:
	lwz 0,116(1)
	lmw 26,24(1)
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

	.globl ag_shelf_cover
	.type ag_shelf_cover,@function
ag_shelf_cover:
	/* r3 = item, r4 = glow color (0 means shadow), f1..f4 = rect.
	 * Save the rectangle across drawing calls. 16..79 is the local
	 * title copy, 80..95 saved GPRs, 96..143 saved FPRs. */
	mflr 0
	stwu 1,-144(1)
	stw 0,148(1)
	stmw 28,80(1)
	.irp reg,26,27,28,29,30,31
	stfd \reg,96+(\reg-26)*8(1)
	.endr
	mr 31,3
	lis 30,.Lgeo@ha
	addi 30,30,.Lgeo@l
	fmr 28,1
	fmr 29,2
	fmr 30,3
	fmr 31,4
	cmpwi 4,0
	beq .Lshadow
	li 3,0
	lfs 0,4(30)
	lfs 5,8(30)
	fsubs 1,1,0
	fsubs 2,2,0
	fadds 3,3,5
	fadds 4,4,5
	b .Lframe
.Lshadow:
	li 3,1
	li 4,-1
	lfs 0,12(30)
	lfs 6,16(30)
	lfs 7,20(30)
	lfs 8,24(30)
	lfs 5,28(30)
	fsubs 1,1,0
	fsubs 2,2,6
	fadds 3,3,7
	fadds 4,4,8
.Lframe:
	bl Draw_Nine
	lbz 0,8(31)
	fmr 1,28
	fmr 2,29
	fmr 3,30
	fmr 4,31
	cmpwi 0,1
	bne .Lplaceholder
	lwz 3,4(31)
	cmpwi 3,0
	beq .Lplaceholder
	bl Draw_Cover
	b .Lreturn
.Lplaceholder:
	li 3,2
	lis 4,0x5c3a
	ori 4,4,0x70ff
	lfs 5,12(30)
	bl Draw_Nine
	lbz 0,8(31)
	cmpwi 0,2
	bne .Lreturn
	/* Count spaces for centering just as the portable code does.
	 * Tokenization skips repeated spaces, including both ends. */
	addi 3,31,12
	addi 29,1,16
	mr 4,29
	lfs 26,32(30)
	fmr 0,26
.Lcopy:
	lbz 5,0(3)
	stb 5,0(4)
	addi 3,3,1
	addi 4,4,1
	cmpwi 5,32
	bne .Lcopied
	fadds 0,0,26
	b .Lcopy
.Lcopied:
	cmpwi 5,0
	bne .Lcopy
	lfs 1,36(30)
	lfs 2,40(30)
	lfs 3,20(30)
	fsubs 0,31,0
	fadds 31,29,31
	fsubs 31,31,3
	fmuls 0,0,1
	fadds 0,29,0
	fadds 29,29,2
	fcmpu 0,0,29
	blt .Lcenter
	fmr 29,0
.Lcenter:
	fmuls 0,30,1
	fadds 28,28,0
	fsubs 30,30,2
.Lword:
	fcmpu 0,29,31
	bge .Lreturn
.Lspaces:
	lbz 3,0(29)
	cmpwi 3,0
	beq .Lreturn
	cmpwi 3,32
	bne .Lstart
	addi 29,29,1
	b .Lspaces
.Lstart:
	mr 4,29
.Lscan:
	lbzu 3,1(29)
	cmpwi 3,0
	beq .Lfit
	cmpwi 3,32
	bne .Lscan
	li 3,0
	stb 3,0(29)
	addi 29,29,1
.Lfit:
	li 3,0
	fmr 1,30
	bl Draw_Fit
	mr 4,3
	li 3,0
	lis 5,0xecd0
	ori 5,5,0xdcff
	fmr 1,28
	fmr 2,29
	lfs 3,36(30)
	bl Draw_Text
	fadds 29,29,26
	b .Lword
.Lreturn:
	lwz 0,148(1)
	lmw 28,80(1)
	.irp reg,26,27,28,29,30,31
	lfd \reg,96+(\reg-26)*8(1)
	.endr
	mtlr 0
	addi 1,1,144
	blr
	.size ag_shelf_cover,.-ag_shelf_cover
	.section .rodata
	.balign 4
.Lgeo:
	.float 29.0,13.0,26.0,9.0,6.0,18.0,20.0,22.0,19.0,0.5,8.0
