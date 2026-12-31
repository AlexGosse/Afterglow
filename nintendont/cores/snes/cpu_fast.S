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

/* Direct indexed transfer. Both source bytes must be read before either
 * store on overlapping words. Byte loads also allow odd guest addresses. */
	.section .text.ag_snes_indexed_copy,"ax",@progbits
	.balign 4
	.globl ag_snes_indexed_copy
	.type ag_snes_indexed_copy,@function
ag_snes_indexed_copy:
	mtctr 5
	cmpwi 6,1
	beq .Lcopy8
	srwi 11,7,8
	srwi 12,8,8
.Lcopy16:
	lbz 9,0(3)
	lbz 10,1(3)
	addi 3,3,2
	and 9,9,8
	and 10,10,12
	xor 9,9,7
	xor 10,10,11
	stb 9,0(4)
	stb 10,1(4)
	addi 4,4,2
	bdnz .Lcopy16
	rlwimi 9,10,8,16,23
	mr 3,9
	blr
.Lcopy8:
	lbz 9,0(3)
	addi 3,3,1
	and 9,9,8
	xor 9,9,7
	stb 9,0(4)
	addi 4,4,1
	bdnz .Lcopy8
	mr 3,9
	blr
	.size ag_snes_indexed_copy,.-ag_snes_indexed_copy

/* One load followed by a taken back branch. r3 Cpu, r4 load opcode,
 * r5 end, r6 D, r7 shifted DB, r8 fetch clocks, r9 M8, r10 X8.
 * idleFirst has validated the leading LDA, LDX or LDY. Preserve the
 * arguments until we know that only the branch follows the load. */
	.section .text.ag_snes_poll,"ax",@progbits
	.balign 4
	.globl ag_snes_poll
	.type ag_snes_poll,@function
ag_snes_poll:
	lbz 0,0(4)
	subf 11,4,5
	rlwinm 12,0,29,31,31
	cmpwi 0,0xaf
	addi 12,12,4
	bne 1f
	li 12,6
1:	cmpw 11,12
	beq 2f
	b ag_snes_complex_poll
2:	andi. 0,0,1
	mr 5,11
	bne 3f
	mr 9,10
3:	subfic 9,9,2
	lbz 11,1(4)
	mullw 8,8,5
	cmpwi 5,4
	addi 8,8,6
	beq .LpollDirect
	lbz 12,2(4)
	cmpwi 5,5
	rlwimi 11,12,8,16,23
	beq .LpollAbsolute
	lbz 7,3(4)
	rlwimi 11,7,16,8,15
	b .LpollStatus
.LpollAbsolute:
	add 11,11,7
	b .LpollStatus
.LpollDirect:
	add 11,11,6
	andi. 0,6,255
	clrlwi 11,11,16
	beq .LpollStatus
	addi 8,8,6
.LpollStatus:
	/* $4212 mirrors in banks 00..3f and 80..bf. Keep HBlank's
	 * earlier cutoff when the scheduled event is beyond clock 1096. */
	clrlwi 12,11,16
	rlwimi 12,11,0,9,9
	cmpwi 12,0x4212
	bne .LpollMap
	cmpwi 9,1
	bne .LpollMap
	lis 10,ag_snes_primary@ha
	lwz 10,ag_snes_primary@l(10)
	cmpw 3,10
	bne .LpollMap
	lwz 12,4(3)
	lwz 11,0(3)
	addi 3,8,6
	cmplwi 12,1096
	blelr
	subf 11,11,12
	cmplwi 11,1096
	bgelr
	oris 3,3,0x8000
	blr
.LpollMap:
	/* Slow pages and accesses at the edge of an 8 KiB block must
	 * still go through the interpreter on each iteration. */
	srwi 12,11,13
	slwi 4,12,2
	addi 4,4,8
	lwzx 4,3,4
	clrlwi 11,11,19
	cmpwi 4,0
	beq .LpollReject
	cmpwi 11,8191
	beq .LpollReject
	add 12,3,12
	lbz 12,16392(12)
	mullw 9,9,12
	add 3,8,9
	blr
.LpollReject:
	li 3,0
	blr
	.size ag_snes_poll,.-ag_snes_poll
	.text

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
