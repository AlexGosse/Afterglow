/* GPL-2.0-or-later. Wii EABI. Geometry comes from the launcher, so both
 * shelf sizes share the same code. All arithmetic is single precision. */
	.text
	.balign 4
	.globl ag_shelf_layout
	.type ag_shelf_layout,@function
ag_shelf_layout:
	/* r3 = items, r4 = count, r5 = columns, r6 = category flags,
	 * r7 = layout parameters, r8 = separate systems with headings.
	 * f1 returns the last row origin. Horizontal positions are exact
	 * half-pixels, so advancing by a stride introduces no rounding drift. */
	lfs 1,0(7)
	lfs 2,4(7)
	lfs 3,8(7)
	lfs 4,12(7)
	lfs 5,16(7)
	cmpwi 4,0
	blelr
	mtctr 4
	li 9,-1
	li 10,-1
	li 11,1
	li 12,0
.Lentry:
	lbz 0,9(3)
	stbx 11,6,0
	cmpwi 8,0
	beq .Lcolumns
	cmpw 0,10
	beq .Lcolumns
	fadds 1,1,5
	mr 10,0
	b .Lnew
.Lcolumns:
	cmpwi 12,0
	bne .Lplace
.Lnew:
	cmpwi 9,0
	blt .Lfirst
	fadds 1,1,4
.Lfirst:
	addi 9,9,1
	mr 12,5
	fmr 6,2
.Lplace:
	sth 9,10(3)
	stfs 6,76(3)
	stfs 1,80(3)
	fadds 6,6,3
	addi 12,12,-1
	addi 3,3,88
	bdnz .Lentry
	blr
	.size ag_shelf_layout,.-ag_shelf_layout

	.globl ag_shelf_first
	.type ag_shelf_first,@function
ag_shelf_first:
	/* Lower bound for the first visible row, f1 = y. */
	mr 5,3
	li 3,0
.Lsearch:
	cmpw 3,4
	bgelr
	add 6,3,4
	srwi 6,6,1
	mulli 7,6,88
	add 7,5,7
	lfs 2,80(7)
	fcmpu 0,2,1
	blt .Lhigher
	mr 4,6
	b .Lsearch
.Lhigher:
	addi 3,6,1
	b .Lsearch
	.size ag_shelf_first,.-ag_shelf_first

	.globl ag_shelf_row
	.type ag_shelf_row,@function
ag_shelf_row:
	/* r3 = items, r4 = count, r5 = selection, r6 = row delta.
	 * Find the left edge of the target row, then the closest column.
	 * Distances increase after the minimum because rows are ordered. */
	mr 7,3
	mr 3,5
	cmplw 5,4
	bgelr
	mulli 8,5,88
	add 8,7,8
	lha 9,10(8)
	lfs 1,76(8)
	add 9,9,6
	cmpwi 6,0
	bge .Ldown
.Lup:
	cmpwi 5,0
	beq .Ltarget
	lha 10,-78(8)
	cmpw 10,9
	blt .Ltarget
	addi 5,5,-1
	addi 8,8,-88
	b .Lup
.Ldown:
	cmpw 5,4
	bgelr
	lha 10,10(8)
	cmpw 10,9
	bge .Ltarget
	addi 5,5,1
	addi 8,8,88
	b .Ldown
.Ltarget:
	lha 10,10(8)
	cmpw 10,9
	bnelr
	lfs 2,76(8)
	fsubs 2,2,1
	fabs 2,2
.Lbest:
	mr 3,5
	addi 5,5,1
	cmpw 5,4
	bgelr
	addi 8,8,88
	lha 10,10(8)
	cmpw 10,9
	bnelr
	lfs 3,76(8)
	fsubs 3,3,1
	fabs 3,3
	fcmpu 0,3,2
	bgelr
	fmr 2,3
	b .Lbest
	.size ag_shelf_row,.-ag_shelf_row
