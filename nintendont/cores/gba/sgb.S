/* SPDX-License-Identifier: GPL-2.0-or-later */
	.text
	.balign 4
	.globl ag_sgb_fill
	.type ag_sgb_fill,@function
ag_sgb_fill:
	slwi 4,4,1
	addi 4,4,-320
	li 6,144
	/* Standard 162/258-halfword pitches allow a paired store. */
	or 7,3,4
	andi. 7,7,3
	bne .Lfillrow
	rlwimi 5,5,16,0,15
.Lfillpairs:
	li 7,5
	mtctr 7
1:
	.irp off,0,4,8,12,16,20,24,28,32,36,40,44,48,52,56,60
	stw 5,\off(3)
	.endr
	addi 3,3,64
	bdnz 1b
	addic. 6,6,-1
	add 3,3,4
	bne .Lfillpairs
	blr
.Lfillrow:
	li 7,10
	mtctr 7
1:
	.irp off,0,2,4,6,8,10,12,14,16,18,20,22,24,26,28,30
	sth 5,\off(3)
	.endr
	addi 3,3,32
	bdnz 1b
	addic. 6,6,-1
	add 3,3,4
	bne .Lfillrow
	blr
	.size ag_sgb_fill,.-ag_sgb_fill

/* 13 rows of 20 tiles from a 32-column map. Retain separate page
 * pointers for 8000 and 9000. In signed mode, indices below 128 use
 * page 9 and negative indices use the upper half of page 8. */
	.globl ag_sgb_transfer
	.type ag_sgb_transfer,@function
ag_sgb_transfer:
	rlwinm 7,6,7,21,21
	add 7,7,5
	addi 7,7,2048
	andi. 6,6,16
	beq 1f
	mr 5,4
1:
	li 8,13
.Ltransferrow:
	li 9,20
	mtctr 9
2:
	lbz 9,0(7)
	addi 7,7,1
	cmplwi 9,128
	slwi 9,9,4
	blt 3f
	add 9,4,9
	b 4f
3:
	add 9,5,9
4:
	lwz 10,0(9)
	lwz 11,4(9)
	lwz 12,8(9)
	lwz 0,12(9)
	stw 10,0(3)
	stw 11,4(3)
	stw 12,8(3)
	stw 0,12(3)
	addi 3,3,16
	bdnz 2b
	addic. 8,8,-1
	addi 7,7,12
	bne .Ltransferrow
	blr
	.size ag_sgb_transfer,.-ag_sgb_transfer

/* Unpack 45 attribute files, 90 bytes each, MSB pair first. */
	.globl ag_sgb_attributes
	.type ag_sgb_attributes,@function
ag_sgb_attributes:
	li 5,405
	mtctr 5
1:
	.irp i,0,1,2,3,4,5,6,7,8,9
	lbz 6,\i(4)
	rlwinm 7,6,18,6,7
	rlwimi 7,6,12,14,15
	rlwimi 7,6,6,22,23
	rlwimi 7,6,0,30,31
	stw 7,4*\i(3)
	.endr
	addi 3,3,40
	addi 4,4,10
	bdnz 1b
	blr
	.size ag_sgb_attributes,.-ag_sgb_attributes

/* The first pair of bitplanes (r25) and the second (r26) each
 * hold a whole tile row. Build a byte offset, then consult the
 * preconverted palette. Zero only passes through in the viewport. */
	.macro sgb_line flip
1:
	lhz 25,0(10)
	lhz 26,16(10)
	.irp i,0,1,2,3,4,5,6,7
	rlwinm 27,25,18+\i,30,30
	rlwimi 27,25,(27+\i)%32,29,29
	rlwimi 27,26,20+\i,28,28
	rlwimi 27,26,(29+\i)%32,27,27
	cmpwi 27,0
	crand 2,2,6
	beq 2f
	lhzx 28,11,27
	.if \flip
	sth 28,14-2*\i(12)
	.else
	sth 28,2*\i(12)
	.endif
2:
	.endr
	addi 10,10,2
	add 12,12,24
	bdnz 1b
	.endm
	.globl ag_sgb_border
	.type ag_sgb_border,@function
ag_sgb_border:
	stwu 1,-176(1)
	stmw 24,144(1)
	/* Four 16-color palettes at stack offset 16. Each entry zero
	 * must use the shared backdrop rather than its bank color. */
	li 8,64
	mtctr 8
	li 8,0
	addi 6,6,128
	addi 11,1,16
	lhz 9,-128(6)
1:
	andi. 10,8,31
	mr 12,9
	beq 2f
	lhzx 12,6,8
2:
	slwi 12,12,1
	lhzx 12,7,12
	sthx 12,11,8
	addi 8,8,2
	bdnz 1b
	li 9,0
.Lborderrow:
	li 8,0
	addi 31,9,-5
	cmplwi 7,31,18
.Lbordertile:
	addi 30,8,-6
	cmplwi 1,30,20
	crand 6,4,28
	lbz 10,0(4)
	lbz 29,1(4)
	addi 4,4,2
	slwi 10,10,5
	add 10,5,10
	rlwinm 11,29,3,25,26
	addi 11,11,16
	add 11,1,11
	andi. 0,29,128
	mr 12,3
	li 24,516
	beq 3f
	addi 12,12,3612
	li 24,-516
3:
	li 0,8
	mtctr 0
	andi. 0,29,64
	bne .Lreverse
	sgb_line 0
	b .Lnext
.Lreverse:
	sgb_line 1
.Lnext:
	addi 8,8,1
	addi 3,3,16
	cmpwi 8,32
	bne .Lbordertile
	addi 9,9,1
	addi 3,3,3616
	cmpwi 9,28
	bne .Lborderrow
	lmw 24,144(1)
	addi 1,1,176
	blr
	.size ag_sgb_border,.-ag_sgb_border
