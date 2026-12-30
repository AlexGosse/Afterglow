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
