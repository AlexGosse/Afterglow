/* SPDX-License-Identifier: GPL-2.0-or-later
 * Afterglow / VBA-M, Broadway EABI. Scroll state uses a saved register frame.
 * Screen entries and palette RAM are little endian. Pixel buffers are native.
 */
	.text
	.balign 4
	.macro entry sym
	.globl \sym
	.type \sym,@function
\sym:
	.endm
	.macro finish sym
	blr
	.size \sym,.-\sym
	.endm

/* Video DMA with non-overlapping, contiguous, aligned spans.
 * r3 destination, r4 source, r5 count >= 8, r6 source step (0 or width).
 * Host byte order cancels between loads and stores. Only the open bus
 * result returned in r3 needs a little-endian load. */
	.macro dma_copy name,load,store,reverse,width
	entry \name
	srwi 7,5,3
	mtctr 7
	cmpwi 6,0
	beq 2f
1:
	.irp i,0,4
	\load 7,(\i+0)*\width(4)
	\load 8,(\i+1)*\width(4)
	\load 9,(\i+2)*\width(4)
	\load 10,(\i+3)*\width(4)
	\store 7,(\i+0)*\width(3)
	\store 8,(\i+1)*\width(3)
	\store 9,(\i+2)*\width(3)
	\store 10,(\i+3)*\width(3)
	.endr
	addi 4,4,8*\width
	addi 3,3,8*\width
	bdnz 1b
	b 4f
2:
	\load 7,0(4)
3:
	.irp i,0,1,2,3,4,5,6,7
	\store 7,\i*\width(3)
	.endr
	addi 3,3,8*\width
	bdnz 3b
4:
	andi. 5,5,7
	beq 6f
	mtctr 5
5:
	\load 7,0(4)
	\store 7,0(3)
	add 4,4,6
	addi 3,3,\width
	bdnz 5b
6:
	subf 4,6,4
	\reverse 3,0,4
	.if \width == 2
	rlwimi 3,3,16,0,15
	.endif
	finish \name
	.endm
	dma_copy ag_gba_dma_words,lwz,stw,lwbrx,4
	dma_copy ag_gba_dma_halves,lhz,sth,lhbrx,2

/* r3 = aligned map of 65536 RGB555 halfwords. Each group of 32 shares
 * green and blue. Advance both packed red channels by two per store. */
	entry ag_gba_map
	li 4,0
	li 5,2048
	mtctr 5
	lis 6,0x0800
	ori 6,6,0x0800
1:
	andi. 7,4,0x3e0
	rlwimi 7,4,22,27,31
	ori 8,7,0x400
	rlwimi 8,7,16,0,15
	.irp off,0,4,8,12,16,20,24,28,32,36,40,44,48,52,56,60
	stw 8,\off(3)
	.if \off != 60
	add 8,8,6
	.endif
	.endr
	addi 4,4,32
	addi 3,3,64
	bdnz 1b
	finish ag_gba_map

/* r3 = four CorePad button words, r4 = four VBA button words. */
	entry ag_gba_pads
	.irp off,0,4,8,12
	lwz 5,\off(3)
	andi. 6,5,15           /* A, B, Select, Start */
	rlwimi 6,5,2,24,25     /* Up, Down */
	rlwimi 6,5,29,27,27    /* Right */
	rlwimi 6,5,31,26,26    /* Left */
	rlwimi 6,5,29,23,23    /* R */
	rlwimi 6,5,31,22,22    /* L */
	srwi 7,6,1
	and 7,7,6
	andi. 7,7,0x50         /* simultaneous presses on each axis */
	mulli 7,7,3
	andc 6,6,7
	stw 6,\off(4)
	.endr
	finish ag_gba_pads

/* r3 = 240 sprite/window words. 0x80000000 is the transparent sentinel. */
	entry ag_gba_blank
	li 5,0x7fff
	b .Lfill_line
	.size ag_gba_blank,.-ag_gba_blank
	entry ag_gba_clear
	lis 5,0x8000
.Lfill_line:
	li 4,15
	mtctr 4
	addi 3,3,-4
1:
	.irp off,4,8,12,16,20,24,28,32,36,40,44,48,52,56,60
	stw 5,\off(3)
	.endr
	stwu 5,64(3)
	bdnz 1b
	finish ag_gba_clear

/* r3 = destination, r4 = line mix, r5 = native color map, r6 = GB border
 * in pixels. GBA pixels have an extra high halfword of priority flags.
 * gbLineMix is word aligned. The destination may start on an odd pixel.
 * Update forms on the final pixel advance both pointers by 16 pixels. */
	.macro scanline sym, groups, stride
	entry \sym
	li 7,\groups
	mtctr 7
	addi 3,3,-2
	.if \stride == 4
	addi 4,4,-2
	.else
	addi 4,4,-4
	.endif
1:
	.irp x,0,4,8,12
	.if \stride == 4
	lhz 7,(\x+1)*4(4)
	lhz 8,(\x+2)*4(4)
	lhz 9,(\x+3)*4(4)
	.if \x == 12
	lhzu 10,64(4)
	.else
	lhz 10,(\x+4)*4(4)
	.endif
	.irp reg,7,8,9,10
	slwi \reg,\reg,1
	.endr
	.else
	lwz 11,2*\x+4(4)
	.if \x == 12
	lwzu 12,32(4)
	.else
	lwz 12,2*\x+8(4)
	.endif
	rlwinm 7,11,17,15,30
	rlwinm 8,11,1,15,30
	rlwinm 9,12,17,15,30
	rlwinm 10,12,1,15,30
	.endif
	.irp reg,7,8,9,10
	lhzx \reg,5,\reg
	.endr
	sth 7,2*\x+2(3)
	sth 8,2*\x+4(3)
	sth 9,2*\x+6(3)
	.if \x == 12
	sthu 10,32(3)
	.else
	sth 10,2*\x+8(3)
	.endif
	.endr
	bdnz 1b
	li 7,0
	.if \stride == 2
	slwi 6,6,1
	add 3,3,6
	.endif
	sth 7,2(3)
	finish \sym
	.endm
	scanline ag_gba_line,15,4
	scanline ag_gb_line,10,2

/* r3 = map entry, r4 = y, r5 = tile data, r6 = palette, r7 = priority,
 * r8 = eight output words. Palette index zero is transparent in each bank.
 * 4bpp pixels are stored low nibble first, including on a big-endian host. */
	.macro pixel bpp, x, out
	.if \bpp == 8
	.if \x < 4
	rlwinm. 10,3,(9+8*\x)&31,23,30
	.else
	rlwinm. 10,4,(9+8*\x)&31,23,30
	.endif
	.else
	rlwinm. 10,3,(33-4*\x)&31,27,30
	.endif
	lis 11,0x8000
	beq 3f
	lhbrx 11,6,10
	or 11,11,7
3:
	stw 11,\out(8)
	.endm

	.macro draw_tile bpp, shift, standalone=0
	lhbrx 9,0,3
	.if \bpp == 4
	rlwinm 10,9,25,23,26   /* palette bank * 32 bytes */
	add 6,6,10
	.endif
	andi. 10,9,0x0800
	beq 1f
	xori 4,4,7             /* vertical flip */
1:
	andi. 4,4,7
	andi. 10,9,0x03ff
	slwi 10,10,3
	or 10,10,4
	slwi 10,10,\shift      /* (tile * 8 + row) * bytes per row */
	add 5,5,10
	/* Rows are always word-aligned. One reversed word puts the first
	 * 4bpp texel in the low nibble. Keep 8bpp texels in byte order. */
	.if \bpp == 8
	lwz 3,0(5)
	lwz 4,4(5)
	or. 10,3,4
	.else
	lwbrx 3,0,5
	cmpwi 3,0
	.endif
	beq .Lempty_tile\@
	andi. 10,9,0x0400
	bne 2f
	.irp pos,0,1,2,3,4,5,6,7
	pixel \bpp,\pos,4*\pos
	.endr
	.if \standalone
	blr
	.else
	b 4f
	.endif
2:
	.irp pos,0,1,2,3,4,5,6,7
	pixel \bpp,\pos,28-4*\pos
	.endr
	b 4f
.Lempty_tile\@:
	lis 11,0x8000
	.irp off,0,4,8,12,16,20,24,28
	stw 11,\off(8)
	.endr
4:
	.endm

	.macro tile sym, bpp, shift
	entry \sym
	draw_tile \bpp,\shift,1
	finish \sym
	.endm
	tile ag_gba_tile8,8,3
	tile ag_gba_tile4,4,2

/* Text backgrounds in modes 0 and 1. Arguments are control, horizontal
 * and vertical offsets, output, VRAM, palette RAM, VCOUNT and MOSAIC.
 * The first and last tile may straddle the visible screen. They decode
 * to the stack. All other tiles go straight to their final addresses.
 */
	entry ag_gba_text
	stwu 1,-112(1)
	stmw 18,56(1)
	mr 18,6
	addi 31,18,928           /* last aligned tile start */
	mr 29,3
	mr 26,8
	rlwinm 27,3,25,5,6
	oris 27,27,0x0100
	rlwinm 25,3,12,16,17
	add 25,25,7
	rlwinm 23,3,3,16,20
	add 23,23,7
	li 30,0
	andi. 11,3,64
	beq 1f
	andi. 30,10,15           /* mosaic width minus one */
	rlwinm 11,10,28,28,31
	addi 11,11,1
	divwu 12,9,11
	mullw 9,12,11
1:
	add 24,5,9
	li 22,31
	rlwimi 22,3,23,26,26     /* width in tiles minus one */
	srwi 21,4,3
	and 21,21,22
	rlwinm 20,4,2,27,29
	subf 19,20,18            /* virtual left edge, including clipped pixels */
	andi. 11,3,0x8000
	beq 2f
	andi. 11,24,256
	beq 2f
	addi 11,22,1
	slwi 11,11,6             /* second map row, 2 or 4 KiB */
	add 23,23,11
2:
	rlwinm 11,24,3,21,25     /* (yyy & 0xf8) * 8 */
	add 23,23,11
	addi 20,18,960
.Ltext_tile:
	rlwinm 3,21,1,26,30
	rlwimi 3,21,6,20,20      /* second 2 KiB block if tile index >=32 */
	add 3,3,23
	mr 4,24
	mr 5,25
	mr 6,26
	mr 7,27
	mr 8,19
	cmplw 19,18
	blt 1f
	cmplw 19,31
	ble 2f
1:
	addi 8,1,16
2:
	andi. 11,29,128
	beq .Ltext_4
	draw_tile 8,3
	b .Ltext_written
.Ltext_4:
	draw_tile 4,2
.Ltext_written:
	cmplw 8,19
	beq .Ltext_next
	mr 9,19
	addi 10,19,32
	cmplw 19,18
	bge 1f
	subf 11,19,18
	add 8,8,11
	mr 9,18
	b 2f
1:
	mr 10,20
2:
	lwz 11,0(8)
	addi 8,8,4
	stw 11,0(9)
	addi 9,9,4
	cmplw 9,10
	blt 2b
.Ltext_next:
	addi 21,21,1
	addi 19,19,32
	and 21,21,22
	cmplw 19,20
	blt .Ltext_tile
	cmpwi 30,0
	beq .Ltext_done
	/* Repeat the first pixel of each mosaic group, clipping the last. */
1:
	lwz 11,0(18)
	addi 18,18,4
	mtctr 30
2:
	cmplw 18,20
	bge .Ltext_done
	stw 11,0(18)
	addi 18,18,4
	bdnz 2b
	cmplw 18,20
	blt 1b
.Ltext_done:
	lmw 18,56(1)
	addi 1,1,112
	finish ag_gba_text

/* Horizontal window: clip the sorted boundaries and emit three
 * constant runs. If the original bounds wrap, invert all runs. */
	.macro window_run end
	cmplw 3,\end
	bge 4f
1:
	andi. 9,3,3
	beq 2f
	stb 8,0(3)
	addi 3,3,1
	cmplw 3,\end
	blt 1b
	b 4f
2:
	subf 9,3,\end
	srwi. 10,9,4
	beq 2f
	mtctr 10
1:
	stw 8,0(3)
	stw 8,4(3)
	stw 8,8(3)
	stw 8,12(3)
	addi 3,3,16
	bdnz 1b
2:
	rlwinm. 10,9,30,30,31
	beq 2f
	mtctr 10
1:
	stw 8,0(3)
	addi 3,3,4
	bdnz 1b
2:
	andi. 9,9,3
	beq 4f
	mtctr 9
3:
	stb 8,0(3)
	addi 3,3,1
	bdnz 3b
4:
	.endm

	entry ag_gba_window_x
	rlwinm 5,4,24,24,31
	clrlwi 6,4,24
	lis 11,0x0101
	ori 11,11,0x0101
	li 8,0
	cmpw 5,6
	ble 1f
	mr 8,11
	mr 9,5
	mr 5,6
	mr 6,9
1:
	cmpwi 5,240
	ble 1f
	li 5,240
1:
	cmpwi 6,240
	ble 1f
	li 6,240
1:
	add 5,3,5
	add 6,3,6
	addi 7,3,240
	window_run 5
	xor 8,8,11
	window_run 6
	xor 8,8,11
	window_run 7
	finish ag_gba_window_x

/* Vertical latches persist between frames. A coincident bottom
 * boundary wins, and transient VCOUNT 228 never changes state. */
	.macro latch addr, bounds
	clrlwi 8,\bounds,24
	cmpw 8,5
	beq 1f
	srwi 8,\bounds,8
	cmpw 8,5
	bne 2f
	li 8,1
	b 3f
1:
	li 8,0
3:
	stb 8,0(\addr)
2:
	.endm
	entry ag_gba_window_y
	cmplwi 5,227
	bgtlr
	latch 3,6
	latch 4,7
	finish ag_gba_window_y
