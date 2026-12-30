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

/* Decode the two halves of a 16-dot Mode 5/6 map entry together.
 * r3 VRAM, r4/r5 bit tables, r6/r7 aligned colour and priority scratch,
 * r8 depth, r9 BgLine. 33 entries cover the full fine-scroll range. */
	.globl ag_snes_wide
	.type ag_snes_wide,@function
ag_snes_wide:
	stwu 1,-80(1)
	stmw 14,8(1)
	cmpwi 6,8,4
	lwz 14,8(9)
	lwz 15,12(9)
	lwz 16,36(9)
	lwz 17,0(9)
	lwz 18,16(9)
	lwz 19,32(9)
	lwz 20,4(9)
	lwz 21,20(9)
	lwz 8,28(9)
	li 22,0
	lis 23,0x7f7f
	ori 23,23,0x7f7f
	li 0,33
	mtctr 0
	cmpwi 1,8,0
	cmpwi 5,20,0
.LwideEntry:
	mr 9,17
	mr 10,18
	beq 1,.LwideMap
	lhz 11,0(8)
	lhz 12,2(8)
	addi 8,8,4
	cmplwi 11,65535
	beq .LwideX
	srwi 9,11,3
.LwideX:
	cmplwi 12,65535
	beq .LwideMap
	add 10,19,12
.LwideMap:
	add 9,9,22
	srw 11,10,20
	slwi 12,9,6
	and 12,12,15
	rlwimi 12,9,1,26,30
	rlwimi 12,11,3,21,25
	andi. 0,11,256
	add 12,12,14
	beq .LwideRow
	add 12,12,16
.LwideRow:
	clrlwi 12,12,16
	lhzx 9,3,12
	/* Repeat the priority across both halves, even for empty dots. */
	rlwinm 11,9,19,31,31
	rlwimi 11,11,8,16,23
	rlwimi 11,11,16,0,15
	stw 11,0(7)
	stw 11,4(7)
	stw 11,8(7)
	stw 11,12(7)
	/* Compute the shared fine row and optionally move down 16 tiles.
	 * Reversing X exchanges the two 8-dot tiles as well as their bits. */
	srwi 11,9,15
	neg 11,11
	xor 10,10,11
	mr 12,9
	beq 5,.LwideShort
	rlwinm 11,10,1,27,27
	add 12,12,11
.LwideShort:
	rlwinm 10,10,1,28,30
	add 10,10,21
	addi 11,12,1
	andi. 0,9,16384
	mr 24,4
	beq .LwideForward
	mr 24,5
	mr 0,12
	mr 12,11
	mr 11,0
.LwideForward:
	bne 6,.LwideTwo
	rlwinm 27,9,26,25,27
	rlwinm 12,12,5,17,26
	rlwinm 11,11,5,17,26
	add 12,12,10
	add 11,11,10
	clrlwi 12,12,16
	clrlwi 11,11,16
	add 12,12,3
	add 11,11,3
	lhz 28,0(12)
	lhz 29,16(12)
	lhz 30,0(11)
	lhz 31,16(11)
	b .LwidePalette
.LwideTwo:
	rlwinm 27,9,24,27,29
	rlwinm 12,12,4,18,27
	rlwinm 11,11,4,18,27
	add 12,12,10
	add 11,11,10
	clrlwi 12,12,16
	clrlwi 11,11,16
	lhzx 28,3,12
	lhzx 30,3,11
.LwidePalette:
	rlwimi 27,27,8,16,23
	rlwimi 27,27,16,0,15
	.macro wideHalf low,high,off
	rlwinm 9,\low,3,21,28
	rlwinm 10,\low,27,21,28
	lwzux 25,9,24
	lwzux 26,10,24
	lwz 9,4(9)
	lwz 10,4(10)
	slwi 26,26,1
	slwi 10,10,1
	or 25,25,26
	or 26,9,10
	bne 6,.LtwoOnly\off
	rlwinm 9,\high,3,21,28
	rlwinm 10,\high,27,21,28
	lwzux 11,9,24
	lwzux 12,10,24
	lwz 9,4(9)
	lwz 10,4(10)
	slwi 11,11,2
	slwi 12,12,3
	slwi 9,9,2
	slwi 10,10,3
	or 11,11,12
	or 9,9,10
	or 25,25,11
	or 26,26,9
.LtwoOnly\off:
	add 9,25,23
	add 10,26,23
	andc 9,9,23
	andc 10,10,23
	srwi 9,9,7
	srwi 10,10,7
	mulli 9,9,255
	mulli 10,10,255
	and 9,9,27
	and 10,10,27
	or 25,25,9
	or 26,26,10
	stw 25,\off(6)
	stw 26,\off+4(6)
	.endm
	wideHalf 28,29,0
	wideHalf 30,31,8
	addi 22,22,1
	addi 6,6,16
	addi 7,7,16
	bdnz .LwideEntry
	lmw 14,8(1)
	addi 1,1,80
	blr
	.size ag_snes_wide,.-ag_snes_wide
