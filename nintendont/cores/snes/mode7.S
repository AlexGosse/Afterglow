/* GPL-2.0-or-later. SNES affine backgrounds and interleaved wide dots.
 * r3 output, r4 VRAM, r5:r6 coordinates and r7:r8 steps in 8-bit
 * fractional units, r9 M7SEL. The low byte of each big-endian VRAM
 * word stores a map entry, the high byte stores a pixel. */
	.text
	.balign 4
	.globl ag_snes_mode7
	.type ag_snes_mode7,@function
ag_snes_mode7:
	addi 10,4,1
	andi. 0,9,128
	beq .Lwrap
	/* The full line stays inside iff both endpoints are inside. */
	mulli 11,7,255
	mulli 12,8,255
	add 11,11,5
	add 12,12,6
	or 0,5,6
	or 11,11,12
	or 0,0,11
	srwi. 0,0,18
	bne .Lclip
.Lwrap:
	li 0,64
	mtctr 0
	/* Interleave two map fetches before the dependent pixel reads. */
	.macro fetchPair off
	rlwinm 11,6,29,17,23
	rlwimi 11,5,22,24,30
	lbzx 11,10,11
	rlwinm 12,6,28,25,27
	rlwimi 12,5,25,28,30
	add 5,5,7
	add 6,6,8
	rlwinm 9,6,29,17,23
	rlwimi 9,5,22,24,30
	lbzx 9,10,9
	rlwimi 12,11,7,17,24
	lbzx 12,4,12
	rlwinm 0,6,28,25,27
	rlwimi 0,5,25,28,30
	add 5,5,7
	add 6,6,8
	rlwimi 0,9,7,17,24
	lbzx 0,4,0
	stb 12,\off(3)
	stb 0,\off+1(3)
	.endm
.Lmap:
	fetchPair 0
	fetchPair 2
	addi 3,3,4
	bdnz .Lmap
	blr

.Lclip:
	li 0,256
	mtctr 0
	andi. 9,9,64
	cmpwi 1,9,0
.Lcheck:
	or 0,5,6
	srwi. 0,0,18
	li 11,0
	bne .Loutside
	rlwinm 11,6,29,17,23
	rlwimi 11,5,22,24,30
	lbzx 11,10,11
	b .Lsample
.Loutside:
	beq 1,.Lwrite
.Lsample:
	rlwinm 12,6,28,25,27
	rlwimi 12,5,25,28,30
	rlwimi 12,11,7,17,24
	lbzx 11,4,12
.Lwrite:
	add 5,5,7
	add 6,6,8
	stb 11,0(3)
	addi 3,3,1
	bdnz .Lcheck
	blr
	.size ag_snes_mode7,.-ag_snes_mode7

/* EXTBG splits each pixel into a seven-bit colour and a priority bit.
 * Scanline origins are word aligned, 256 bytes each. */
	.globl ag_snes_ext
	.type ag_snes_ext,@function
ag_snes_ext:
	lis 6,0x7f7f
	ori 6,6,0x7f7f
	li 0,16
	mtctr 0
.Lext:
	.irp off,0,4,8,12
	lwz 7,\off(3)
	and 8,7,6
	andc 9,7,6
	srwi 9,9,7
	stw 8,\off(4)
	stw 9,\off(5)
	.endr
	addi 3,3,16
	addi 4,4,16
	addi 5,5,16
	bdnz .Lext
	blr
	.size ag_snes_ext,.-ag_snes_ext

/* Split 512 interleaved dots into 256 even sub-screen and odd main
 * dots. r3/r4 colour/priority input may be offset by two bytes in
 * ordinary cached memory. r5/r6 main and r7/r8 sub are aligned. */
	.globl ag_snes_split
	.type ag_snes_split,@function
ag_snes_split:
	li 0,32
	mtctr 0
	.macro splitDots src,main,sub,off,dst
	lwz 9,\off(\src)
	lwz 10,\off+4(\src)
	rlwinm 11,9,8,0,7
	rlwinm 12,9,0,0,7
	rlwimi 11,9,16,8,15
	rlwimi 12,9,8,8,15
	rlwimi 11,10,24,16,23
	rlwimi 12,10,16,16,23
	rlwimi 11,10,0,24,31
	rlwimi 12,10,24,24,31
	stw 11,\dst(\main)
	stw 12,\dst(\sub)
	.endm
.Lsplit:
	splitDots 3,5,7,0,0
	splitDots 4,6,8,0,0
	splitDots 3,5,7,8,4
	splitDots 4,6,8,8,4
	addi 3,3,16
	addi 4,4,16
	addi 5,5,8
	addi 6,6,8
	addi 7,7,8
	addi 8,8,8
	bdnz .Lsplit
	blr
	.size ag_snes_split,.-ag_snes_split
