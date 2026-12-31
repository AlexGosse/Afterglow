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
	bl ag_fb_end

	/* The range is invalidated before touching either partial line.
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
#endif
