/* GPL-2.0-or-later. Wii EABI: r3 = 32-byte aligned output, r4 = four
 * word-aligned RGB888 scanlines, r5 = tiles across. Pack each tile into
 * a single GX cache line. Input and output are separate allocations. */
	.text
	.balign 4
	.globl ag_cover_strip
	.type ag_cover_strip,@function
ag_cover_strip:
	cmpwi 5,0
	beqlr
	mtctr 5
	mulli 5,5,12
	add 6,4,5
	add 7,6,5
	add 8,7,5

	.macro cover_row src,off
	/* Three adjacent words: R0 G0 B0 R1 | G1 B1 R2 G2 | B2 R3 G3 B3. */
	lwz 9,0(\src)
	lwz 10,4(\src)
	lwz 11,8(\src)
	rlwinm 12,9,0,0,4
	rlwinm 0,10,16,0,4
	rlwimi 12,9,3,5,10
	rlwimi 0,10,19,5,10
	rlwimi 12,9,5,11,15
	rlwimi 0,11,21,11,15
	rlwimi 12,9,8,16,20
	rlwimi 0,11,24,16,20
	rlwimi 12,10,11,21,26
	rlwimi 0,11,27,21,26
	rlwimi 12,10,13,27,31
	rlwimi 0,11,29,27,31
	addi \src,\src,12
	stw 12,\off(3)
	stw 0,\off+4(3)
	.endm

.Lcover:
	dcbz 0,3
	cover_row 4,0
	cover_row 6,8
	cover_row 7,16
	cover_row 8,24
	addi 3,3,32
	bdnz .Lcover
	blr
	.size ag_cover_strip,.-ag_cover_strip
