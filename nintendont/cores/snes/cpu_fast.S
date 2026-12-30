/* GPL-2.0-or-later. 65C816 MVN/MVP on directly mapped memory.
 * r3 source, r4 destination, r5 limit (>0), r6 remaining clocks,
 * r7 clocks per byte, r8 step (+1/-1). Return bytes transferred.
 * Keep loads and stores in guest order, including overlapping copies. */
	.text
	.balign 4
	.globl ag_snes_move
	.type ag_snes_move,@function
ag_snes_move:
	mtctr 5
	li 9,0
.LmoveByte:
	lbzx 10,3,9
	subf. 6,7,6
	stbx 10,4,9
	add 9,9,8
	bdnzt 1,.LmoveByte
	mfctr 9
	subf 3,9,5
	blr
	.size ag_snes_move,.-ag_snes_move

/* 65C816 decimal ADC/SBC. r3 accumulator, r4 operand (already complemented
 * for SBC), r5 carry plus bit 8 for SBC and bit 1 for byte width. Return the result
 * with C and V in bits 16 and 22. Preserve even non-BCD digit behavior.
 *
 * Bias an SBC digit by -6 so the same carry threshold works for both
 * operations. q is in [-6,31]. The corrected digit is q + 6*(q >= 10).
 * Overflow uses the raw top sum, before either correction. */
	.macro bcd_digit pos,top
	rlwinm 9,3,(32-\pos)%32,28,31
	rlwinm 10,4,(32-\pos)%32,28,31
	add 11,9,10
	add 11,11,7
	.if \top
	xor 10,10,9
	xor 9,9,11
	andc 9,9,10
	rlwimi 8,9,19,9,9
	.endif
	add 11,11,5
	addi 10,11,-10
	srawi 10,10,31
	addi 7,10,1
	andc 10,12,10
	add 11,11,10
	rlwimi 8,11,\pos,28-\pos,31-\pos
	.endm
	.globl ag_snes_decimal
	.type ag_snes_decimal,@function
ag_snes_decimal:
	andi. 6,5,2
	clrlwi 7,5,31
	srwi 5,5,8
	li 8,0
	li 12,6
	mulli 5,5,-6
	bcd_digit 0,0
	bne .LbyteTop
	bcd_digit 4,0
	bcd_digit 8,0
	bcd_digit 12,1
	rlwimi 8,7,16,15,15
	mr 3,8
	blr
.LbyteTop:
	bcd_digit 4,1
	rlwimi 8,7,16,15,15
	mr 3,8
	blr
	.size ag_snes_decimal,.-ag_snes_decimal
