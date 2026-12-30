/* SPDX-License-Identifier: GPL-2.0-or-later
 * r3 aligned 256-byte mask, r4 selection, r5 logic, r6..9 L1 R1 L2 R2.
 * Merge the two pairs of edges in order, emitting at most five constant
 * spans. r4 holds the two membership bits and r5 the logic truth table.
 */
	.text
	.balign 4
	.globl ag_snes_dual_window
	.type ag_snes_dual_window,@function
ag_snes_dual_window:
	/* Both windows enabled. An inverted, empty interval contributes one. */
	cmpw 6,7
	cmpw 1,8,9
	addi 7,7,1
	addi 9,9,1
	ble 3f
	li 6,256
3:
	ble 1,4f
	li 8,256
4:
	/* OR, AND, XOR, XNOR in successive nibbles. */
	li 0,0
	ori 0,0,0x968e
	slwi 5,5,2
	srw 5,0,5
	rlwimi 4,4,31,30,30
	andi. 4,4,3
	li 10,0
.Lspan:
	srw 12,5,4
	cmpw 6,8
	mr 11,6
	ble 5f
	mr 11,8
5:
	/* Resolve both transitions at a shared edge before the next span. */
	cmpw 1,11,6
	cmpw 5,11,8
	subf. 0,10,11
	bne 1,6f
	xori 4,4,1
	mr 6,7
	li 7,256
6:
	bne 5,7f
	xori 4,4,2
	mr 8,9
	li 9,256
7:
	beq .Lspan
	andi. 12,12,1
	neg 12,12
.Lalign:
	andi. 11,10,3
	beq .Lbulk
	stbx 12,3,10
	addi 10,10,1
	addic. 0,0,-1
	bne .Lalign
	b .Lnext
.Lbulk:
	srwi. 11,0,4
	beq .Lwords
	mtctr 11
	add 11,3,10
8:
	stw 12,0(11)
	stw 12,4(11)
	stw 12,8(11)
	stw 12,12(11)
	addi 11,11,16
	addi 10,10,16
	bdnz 8b
.Lwords:
	rlwinm. 11,0,30,30,31
	beq .Ltail
	mtctr 11
9:
	stwx 12,3,10
	addi 10,10,4
	bdnz 9b
.Ltail:
	andi. 0,0,3
	beq .Lnext
	mtctr 0
0:
	stbx 12,3,10
	addi 10,10,1
	bdnz 0b
.Lnext:
	cmpwi 10,256
	blt .Lspan
	blr
	.size ag_snes_dual_window,.-ag_snes_dual_window
