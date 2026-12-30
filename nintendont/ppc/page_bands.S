/* GPL-2.0-or-later. Broadway EABI. Convert dirty four-line bands from
 * RGBA rows into the GX AR/GB tile planes used by Wi-Fi and Updates.
 * Big_Loose and memalign return separate, 32-byte aligned allocations.
 * r3 = destination, r4 = page framebuffer, r5 = band states. */
	.text
	.balign 4
	.globl ag_page_bands
	.type ag_page_bands,@function
ag_page_bands:
	mflr 0
	stwu 1,-32(1)
	stw 0,36(1)
	stmw 28,16(1)
	mr 28,3
	mr 29,4
	mr 30,5
	addi 31,5,120
.Lband:
	lbz 0,0(30)
	cmpwi 0,0
	beq .Lnext
	cmpwi 0,2
	mr 3,28
	beq .Lempty
	mr 4,29
	li 5,32
	li 6,160
	mtctr 6
	/* Pack AR0 AR1 and GB0 GB1 by rotating each of the two inputs.
	 * Source stride is 640 pixels. Each tile fills two whole lines. */
	.macro page_line start,off
	lwz 6,\start(4)
	lwz 7,\start+4(4)
	lwz 8,\start+8(4)
	lwz 9,\start+12(4)
	rotlwi 10,6,24
	rotlwi 11,6,8
	rotlwi 12,8,24
	rotlwi 0,8,8
	rlwimi 10,7,8,16,31
	rlwimi 11,7,24,16,31
	rlwimi 12,9,8,16,31
	rlwimi 0,9,24,16,31
	stw 10,\off(3)
	stw 12,\off+4(3)
	stw 11,\off+32(3)
	stw 0,\off+36(3)
	.endm
.Ltile:
	dcbz 0,3
	dcbz 5,3
	page_line 0,0
	page_line 2560,8
	page_line 5120,16
	page_line 7680,24
	addi 3,3,64
	addi 4,4,16
	bdnz .Ltile
	b .Lflush
.Lempty:
	li 4,320
	mtctr 4
.Lzero:
	dcbz 0,3
	addi 3,3,32
	bdnz .Lzero
.Lflush:
	mr 3,28
	li 4,10240
	bl DCFlushRange
.Lnext:
	addi 30,30,1
	addi 28,28,10240
	addi 29,29,10240
	cmplw 30,31
	blt .Lband
	lwz 0,36(1)
	lmw 28,16(1)
	mtlr 0
	addi 1,1,32
	b GX_InvalidateTexAll
	.size ag_page_bands,.-ag_page_bands
