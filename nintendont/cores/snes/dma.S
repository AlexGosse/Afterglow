/* GPL-2.0-or-later. SNES DMA on mapped memory within one event slice. */
	.text
	.balign 4

/* r3 destination, r4 fixed byte, r5 positive byte count. */
	.globl ag_dma_fill
	.type ag_dma_fill,@function
ag_dma_fill:
	mtctr 5
.LalignFill:
	andi. 6,3,3
	beq .LfillWords
	stb 4,0(3)
	addi 3,3,1
	bdnz .LalignFill
	blr
.LfillWords:
	mfctr 5
	srwi. 6,5,2
	beq .LfillTail
	rlwimi 4,4,8,16,23
	rlwimi 4,4,16,0,15
	mtctr 6
.LfillLoop:
	stw 4,0(3)
	addi 3,3,4
	bdnz .LfillLoop
	andi. 5,5,3
	beqlr
	mtctr 5
.LfillTail:
	stb 4,0(3)
	addi 3,3,1
	bdnz .LfillTail
	blr
	.size ag_dma_fill,.-ag_dma_fill

/* r3 VRAM, r4 aligned source, r5 bytes (positive multiple of four),
 * r6 word address, r7 increment. Address wraps every 32768 words. */
	.globl ag_dma_vram
	.type ag_dma_vram,@function
ag_dma_vram:
	srwi 5,5,2
	mtctr 5
	cmpwi 7,1
	bne .LstridedVideo
	rlwinm 6,6,1,16,30
	or 8,6,4
	or 8,8,3
	andi. 8,8,3
	bne .LunalignedVideo
	/* Consecutive address pairs never straddle the VRAM wrap. */
.LvideoPairs:
	lwbrx 9,0,4
	addi 4,4,4
	rotlwi 9,9,16
	stwx 9,3,6
	addi 6,6,4
	clrlwi 6,6,16
	bdnz .LvideoPairs
	blr
.LunalignedVideo:
	srwi 6,6,1
.LstridedVideo:
	li 8,2
.LvideoWords:
	lhbrx 9,0,4
	rlwinm 11,6,1,16,30
	lhbrx 10,4,8
	add 6,6,7
	sthx 9,3,11
	rlwinm 12,6,1,16,30
	addi 4,4,4
	add 6,6,7
	sthx 10,3,12
	bdnz .LvideoWords
	blr
	.size ag_dma_vram,.-ag_dma_vram

/* r3 CGRAM, r4 cached RGB555 palette, r5 aligned source, r6 bytes,
 * r7 color index. Clear the unused high bit before caching both orders. */
	.globl ag_dma_colors
	.type ag_dma_colors,@function
ag_dma_colors:
	srwi 6,6,1
	mtctr 6
.LcolorWord:
	lhbrx 8,0,5
	rlwinm 9,7,1,23,30
	addi 5,5,2
	clrlwi 8,8,17
	rlwinm 10,8,10,17,21
	sthx 8,3,9
	rlwimi 10,8,0,22,26
	addi 7,7,1
	rlwimi 10,8,22,27,31
	sthx 10,4,9
	bdnz .LcolorWord
	blr
	.size ag_dma_colors,.-ag_dma_colors

/* r3 and r4 word aligned, r5 bytes. A nonzero result marks changed sprites. */
	.globl ag_dma_oam
	.type ag_dma_oam,@function
ag_dma_oam:
	srwi 5,5,2
	li 6,0
	mtctr 5
.LoamWord:
	lwz 7,0(4)
	lwz 8,0(3)
	addi 4,4,4
	stw 7,0(3)
	xor 8,7,8
	addi 3,3,4
	or 6,6,8
	bdnz .LoamWord
	mr 3,6
	blr
	.size ag_dma_oam,.-ag_dma_oam

/* Four controller words, serial bit 0 in the MSB. Three 16-entry
 * tables map the input nibbles independently. Opposing directions
 * cancel in the middle table. The fifth, unused slot must stay intact. */
	.globl ag_snes_pads
	.type ag_snes_pads,@function
ag_snes_pads:
	lis 5,.Lbuttons@ha
	addi 5,5,.Lbuttons@l
	addi 6,5,32
	addi 7,5,64
	.irp off,0,4,8,12
	lwz 8,\off(4)
	rlwinm 9,8,1,27,30
	rlwinm 10,8,29,27,30
	rlwinm 11,8,25,27,30
	lhzx 9,5,9
	lhzx 10,6,10
	lhzx 11,7,11
	or 9,9,10
	or 9,9,11
	slwi 9,9,16
	stw 9,\off(3)
	.endr
	blr
	.size ag_snes_pads,.-ag_snes_pads

	.section .rodata
	.balign 32
.Lbuttons:
	/* A, B, select, start */
	.short 0,0x0080,0x8000,0x8080,0x2000,0x2080,0xa000,0xa080
	.short 0x1000,0x1080,0x9000,0x9080,0x3000,0x3080,0xb000,0xb080
	/* up, down, left, right */
	.short 0,0x800,0x400,0,0x200,0xa00,0x600,0x200
	.short 0x100,0x900,0x500,0x100,0,0x800,0x400,0
	/* X, Y, L, R */
	.short 0,0x0040,0x4000,0x4040,0x0020,0x0060,0x4020,0x4060
	.short 0x0010,0x0050,0x4010,0x4050,0x0030,0x0070,0x4030,0x4070
