/* glN64_GX framebuffer writeback, adapted from gDP.cpp. GPL-2.0-or-later.
 * r3 RDRAM offset, r4 optional source, r5 fill pattern, r6 byte count,
 * r7 RDRAM base. Align on the original RDRAM offset, including fill phase.
 * The libogc wrappers in gDP.cpp redirect and restore the write gather pipe.
 */
#if !defined(AFTERGLOW_PORTABLE) && !defined(DEBUG)
	.text
	.globl ag_fb_write
	.type ag_fb_write,@function
ag_fb_write:
	neg 8,3
	add 3,7,3
	clrlwi 8,8,27
	subf 9,8,6
	cmpwi 9,32
	blt .Ledge
	stwu 1,-48(1)
	mflr 0
	stw 0,52(1)
	stmw 25,20(1)
	mr 31,3
	mr 30,4
	mr 29,5
	mr 28,8
	clrrwi 27,9,5
	clrlwi 26,9,27
	add 25,3,8
	mr 3,25
	mr 4,27
	mr 5,30
	bl ag_fb_begin
	cmpwi 30,0
	srwi 8,27,5
	mtctr 8
	bne .Lcopy
	/* Use the same 64-bit port writes as the copy path. The duplicated
	 * fill pattern is only loaded and stored, never interpreted as FP. */
	stw 29,8(1)
	stw 29,12(1)
	lfd 0,8(1)
.Lfill:
	.rept 4
	stfd 0,0(3)
	.endr
	bdnz .Lfill
	b .Lrestore

.Lcopy:
	add 4,30,28
	andi. 8,4,7
	bne .Lunaligned
	/* Preserve the source bits (including NaNs) with raw double transfers. */
.Lquad:
	lfd 0,0(4)
	lfd 1,8(4)
	lfd 2,16(4)
	lfd 3,24(4)
	addi 4,4,32
	stfd 0,0(3)
	stfd 1,0(3)
	stfd 2,0(3)
	stfd 3,0(3)
	bdnz .Lquad
	b .Lrestore
.Lunaligned:
	mr 3,4
	mr 4,27
	bl ag_fb_unaligned
.Lrestore:
	mr 3,25
	mr 4,27
	mr 5,30
	bl ag_fb_end

	/* No line of the range is cached before touching either partial line.
	 * Source offsets for the edges are relative to the original source. */
	cmpwi 28,0
	beq .Ltail
	mr 3,31
	mr 4,30
	mr 5,29
	mr 6,28
	bl .Ledge
.Ltail:
	cmpwi 30,0
	add 3,25,27
	mr 4,30
	mr 5,29
	mr 6,26
	beq .Lreturn
	add 4,4,28
	add 4,4,27
.Lreturn:
	lwz 0,52(1)
	lmw 25,20(1)
	mtlr 0
	addi 1,1,48
.Ledge:
	cmpwi 6,0
	beqlr
	cmpwi 4,0
	beq .Lpattern
	mr 5,6
	b memcpy

	/* RDRAM is cache-line aligned. Strip bytes up to the first word,
	 * copy whole words and write any leftover bytes from the high end. */
.Lpattern:
	andi. 8,3,3
	beq .Lwords
	slwi 9,8,3
	rotlw 10,5,9
	subfic 8,8,4
	mtctr 8
.Lprefix:
	rotlwi 10,10,8
	addic. 6,6,-1
	stb 10,0(3)
	beqlr
	addi 3,3,1
	bdnz .Lprefix
.Lwords:
	srwi. 8,6,2
	beq .Lremaining
	mtctr 8
.Lword:
	stw 5,0(3)
	addi 3,3,4
	bdnz .Lword
	andi. 6,6,3
	beqlr
.Lremaining:
	mtctr 6
.Lbyte:
	rotlwi 5,5,8
	stb 5,0(3)
	addi 3,3,1
	bdnz .Lbyte
	blr
	.size ag_fb_write,.-ag_fb_write

	/* RGBA8 GX tiles (split AR and GB planes) to N64 RGBA5551.
	 * r3 destination, r4 texture, r5/r6 output width/height, r7/r8
	 * texture width/height, r9 pitch in texels. Preserve pitch >> 2
	 * for odd source pitches, matching FrameBuffer_CopyToRDRAM. */
	.macro pixel dst,ar,gb
	rlwinm \dst,\ar,8,16,20
	rlwimi \dst,\gb,27,21,25
	rlwimi \dst,\gb,30,26,30
	ori \dst,\dst,1
	.endm
	.globl ag_fb_rgba16
	.type ag_fb_rgba16,@function
ag_fb_rgba16:
	stwu 1,-64(1)
	stmw 18,8(1)
	mr 31,3
	mr 30,4
	mr 29,5
	mr 28,6
	mr 27,7
	mr 26,8
	rlwinm 25,9,4,0,25
	cmpw 27,29
	bne .Lscale
	li 24,0
	.macro read_row
	mullw 4,24,26
	divwu 4,4,28
	srwi 5,4,2
	rlwinm 6,4,3,27,28
	mullw 5,5,25
	add 6,6,30
	add 7,6,5
	.endm
.Lread_y:
	read_row
	srwi. 8,29,2
	beq .Lsmall
	mtctr 8
.Ltile:
	/* Each row of a 4x4 tile has eight bytes in each plane. */
	lwz 3,0(7)
	lwz 4,32(7)
	lwz 5,4(7)
	lwz 6,36(7)
	addi 7,7,64
	.irp i,0,2
	pixel 8,3+\i,4+\i
	rlwinm 9,3+\i,24,16,20
	rlwimi 9,4+\i,11,21,25
	rlwimi 9,4+\i,14,26,30
	ori 9,9,1
	sth 9,2*\i(31)
	sth 8,2*\i+2(31)
	.endr
	addi 31,31,8
	bdnz .Ltile
.Lsmall:
	andi. 8,29,3
	beq .Ladvance
	mtctr 8
.Lread_tail:
	lhz 3,0(7)
	lhz 4,32(7)
	addi 7,7,2
	pixel 8,3,4
	sth 8,0(31)
	addi 31,31,2
	bdnz .Lread_tail
.Ladvance:
	addi 24,24,1
	cmplw 24,28
	blt .Lread_y
	b .Lread_done

.Lscale:
	/* 32-column strips bound scratch to 128 bytes regardless of width.
	 * Precompute all byte offsets once per strip and reuse them for
	 * each scanline. The remainder continues across strip boundaries. */
	stwu 1,-144(1)
	divwu 23,27,29
	mullw 22,23,29
	subf 22,22,27
	slwi 27,29,1
	li 21,0
	li 20,0
	mr 19,29
.Lstrip:
	cmplwi 19,32
	mr 18,19
	ble 1f
	li 18,32
1:	mtctr 18
	addi 5,1,4
.Lmap:
	rlwinm 10,21,4,0,25
	rlwimi 10,21,1,29,30
	add 20,20,22
	add 21,21,23
	cmplw 20,29
	stwu 10,4(5)
	blt 1f
	subf 20,29,20
	addi 21,21,1
1:	bdnz .Lmap
	li 24,0
	mr 12,31
.Lstrip_row:
	read_row
	addi 6,7,32
	addi 5,1,8
	mr 11,12
	srwi. 8,18,2
	beq .Lstrip_tail
	mtctr 8
.Lstrip_four:
	lwz 8,0(5)
	lwz 9,4(5)
	lwz 10,8(5)
	lwz 0,12(5)
	.macro read_at index,offset
	lhzx 3,7,\index
	lhzx 4,6,\index
	pixel 3,3,4
	sth 3,\offset(11)
	.endm
	read_at 8,0
	read_at 9,2
	read_at 10,4
	read_at 0,6
	addi 5,5,16
	addi 11,11,8
	bdnz .Lstrip_four
.Lstrip_tail:
	andi. 8,18,3
	beq .Lstrip_next
	mtctr 8
1:	lwz 8,0(5)
	read_at 8,0
	addi 5,5,4
	addi 11,11,2
	bdnz 1b
.Lstrip_next:
	addi 24,24,1
	add 12,12,27
	cmplw 24,28
	blt .Lstrip_row
	addic. 19,19,-32
	addi 31,31,64
	bgt .Lstrip
	addi 1,1,144
.Lread_done:
	lmw 18,8(1)
	addi 1,1,64
	blr
	.size ag_fb_rgba16,.-ag_fb_rgba16
#endif
