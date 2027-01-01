/* Broadway TMEM transfers. Derived from glN64_GX gDP.cpp, Orkin and sepp256.
 * GPL-2.0-or-later. RDRAM and TMEM are disjoint, cached big-endian buffers.
 * Store directly in TMEM order, avoiding the second pass over odd rows.
 */
#ifndef AFTERGLOW_PORTABLE
	.text
	.macro pair a,b,c,d
	lwz 9,0(4)
	lwz 10,4(4)
	lwz 11,8(4)
	lwz 12,12(4)
	stw 9,\a(3)
	stw 10,\b(3)
	stw 11,\c(3)
	stw 12,\d(3)
	addi 4,4,16
	addi 3,3,16
	.endm

	/* So many units in the order they have: through the FPU, as it
	 * moves 8 bytes at once. The source must be at a multiple of 4. */
	.macro straight count,half
	srwi. \half,\count,1
	beq 2f
	mtctr \half
1:	lfd 0,0(4)
	lfd 1,8(4)
	addi 4,4,16
	stfd 0,0(3)
	stfd 1,8(3)
	addi 3,3,16
	bdnz 1b
2:	andi. \half,\count,1
	beq 3f
	lfd 0,0(4)
	addi 4,4,8
	stfd 0,0(3)
	addi 3,3,8
3:
	.endm

	/* r3 dst, r4 src, r5 8-byte units per row, r6 height, r7 stride,
	 * r8 nonzero for 32-bit pixels (always an even unit count). */
	.globl ag_tmem_tile
	.type ag_tmem_tile,@function
ag_tmem_tile:
	cmpwi 6,0
	beqlr
	cmpwi 5,0
	beqlr
	slwi 9,5,3
	subf 7,9,7
.Lplain:
	andi. 0,4,3
	bne .Lplain_any
	straight 5,0
	b .Lplain_done
.Lplain_any:
	srwi. 0,5,1
	beq .Lplain_tail
	mtctr 0
.Lplain_pair:
	pair 0,4,8,12
	bdnz .Lplain_pair
	andi. 0,5,1
	beq .Lplain_done
.Lplain_tail:
	lwz 9,0(4)
	lwz 10,4(4)
	stw 9,0(3)
	stw 10,4(3)
	addi 4,4,8
	addi 3,3,8
.Lplain_done:
	addic. 6,6,-1
	beqlr
	add 4,4,7
	cmpwi 8,0
	bne .Lwide
	srwi. 0,5,1
	beq .Lnarrow_tail
	mtctr 0
.Lnarrow_pair:
	pair 4,0,12,8
	bdnz .Lnarrow_pair
	andi. 0,5,1
	beq .Lodd_done
.Lnarrow_tail:
	lwz 9,0(4)
	lwz 10,4(4)
	stw 9,4(3)
	stw 10,0(3)
	addi 4,4,8
	addi 3,3,8
	b .Lodd_done
.Lwide:
	srwi 0,5,1
	mtctr 0
.Lwide_pair:
	pair 8,12,0,4
	bdnz .Lwide_pair
.Lodd_done:
	addic. 6,6,-1
	add 4,4,7
	bne .Lplain
	blr
	.size ag_tmem_tile,.-ag_tmem_tile

	/* r3 dst, r4 src, r5 units, r6 dxt, r7 wide.
	 * DXT bit 11 selects the swapped rows. For 32-bit textures,
	 * swap complete pairs only within each contiguous odd run. */
	.globl ag_tmem_block
	.type ag_tmem_block,@function
ag_tmem_block:
	cmpwi 6,0
	bne .Ldxt
	li 6,1
	b ag_tmem_tile
.Ldxt:
	cmpwi 5,0
	beqlr
	li 8,0
	cmpwi 7,0
	bne .Lblock_wide
	andi. 0,4,3
	cmplwi 1,6,0x800
	bne .Lblock_any
	bge 1,.Lblock_any
	/* A row has as many units as fit before the next multiple of 0x800,
	 * and that is one of two numbers. r8 DXT sum. */
	li 9,0x800
	divwu 7,9,6
	mullw 9,7,6
.Lrun:
	clrlwi 10,8,21
	andi. 0,8,0x800
	subfic 10,10,0x800
	cmplw 1,9,10
	mr 11,7
	add 8,8,9
	bge 1,1f
	addi 11,11,1
	add 8,8,6
1:	cmplw 1,11,5
	ble 1,2f
	mr 11,5
2:	subf 5,11,5
	bne .Lswapped
	straight 11,0
	cmpwi 5,0
	bne .Lrun
	blr
.Lswapped:
	srwi. 0,11,1
	beq 2f
	mtctr 0
	andi. 11,11,1
1:	lwz 10,0(4)
	lwz 12,4(4)
	stw 10,4(3)
	stw 12,0(3)
	lwz 10,8(4)
	lwzu 12,12(4)
	stw 10,12(3)
	addi 4,4,4
	stwu 12,8(3)
	addi 3,3,8
	bdnz 1b
	beq 3f
2:	lwz 10,0(4)
	lwz 12,4(4)
	addi 4,4,8
	stw 10,4(3)
	stw 12,0(3)
	addi 3,3,8
3:	cmpwi 5,0
	bne .Lrun
	blr
.Lblock_any:
	mtctr 5
.Lblock_narrow:
	lwz 9,0(4)
	lwz 10,4(4)
	rlwinm 11,8,23,29,29
	xori 12,11,4
	add 8,8,6
	stwx 9,3,11
	stwx 10,3,12
	addi 4,4,8
	addi 3,3,8
	bdnz .Lblock_narrow
	blr
.Lblock_wide:
	add 0,8,6
	and 9,8,0
	andi. 9,9,0x800
	beq .Lsingle
	cmplwi 5,2
	blt .Lsingle
	pair 8,12,0,4
	add 8,0,6
	addic. 5,5,-2
	bne .Lblock_wide
	blr
.Lsingle:
	lwz 9,0(4)
	lwz 10,4(4)
	mr 8,0
	stw 9,0(3)
	stw 10,4(3)
	addi 4,4,8
	addi 3,3,8
	addic. 5,5,-1
	bne .Lblock_wide
	blr
	.size ag_tmem_block,.-ag_tmem_block

	/* One GX output row. r3 destination, r4 source, r5 texel columns,
	 * r6 row XOR in halfword units (0 or 2), r7 palette base.
	 * All input and output words are big-endian. These private leaf
	 * converters preserve r5, r7 and CTR across rows of a tile. */
	.macro texel j,kind
	lhz 8,2*\j(5)
	.ifc \kind,nibble
	srwi 9,8,1
	xor 9,9,6
	lbzx 10,4,9
	andi. 8,8,1
	bne 1f
	srwi 10,10,4
1:	clrlwi 10,10,28
	.endif
	.ifc \kind,byte
	xor 8,8,6
	lbzx 10,4,8
	.endif
	.ifc \kind,short
	xor 8,8,6
	slwi 8,8,1
	lhzx 10,4,8
	.endif
	.endm

	.macro rgb5a3 j
	andi. 8,10,1
	beq 1f
	srwi 11,10,1
	ori 11,11,0x8000
	b 2f
1:	rlwinm 11,10,28,20,23
	rlwimi 11,10,29,24,27
	rlwimi 11,10,30,28,31
2:	sth 11,2*\j(3)
	.endm

	.macro start name
	.globl ag_\name
	.type ag_\name,@function
ag_\name:
	.endm
	.macro done name
	blr
	.size ag_\name,.-ag_\name
	.endm

	start ia31
	slwi 6,6,1
	.irp j,0,1,2,3,4,5,6,7
	texel \j,nibble
	andi. 9,10,1
	neg 9,9
	rlwimi 10,10,29,31,31
	rlwimi 10,9,0,24,27
	stb 10,\j(3)
	.endr
	done ia31

	start i4
	slwi 6,6,1
	.irp j,0,1,2,3,4,5,6,7
	texel \j,nibble
	rlwimi 10,10,4,24,27
	stb 10,\j(3)
	.endr
	done i4

	start ia44
	slwi 6,6,1
	.irp j,0,1,2,3,4,5,6,7
	texel \j,byte
	srwi 9,10,4
	rlwimi 9,10,4,24,27
	stb 9,\j(3)
	.endr
	done ia44

	.macro indexed name,kind,format
	start \name
	.ifnc \kind,short
	slwi 6,6,1
	.endif
	.irp j,0,1,2,3
	texel \j,\kind
	rlwinm 9,10,3,21,28
	.ifc \format,ia
	lhbrx 10,7,9
	sth 10,2*\j(3)
	.else
	lhzx 10,7,9
	rgb5a3 \j
	.endif
	.endr
	done \name
	.endm
	indexed ci4ia,nibble,ia
	indexed ci8ia,byte,ia
	indexed ci16ia,short,ia
	indexed ci4rgb,nibble,rgb
	indexed ci8rgb,byte,rgb
	indexed ci16rgb,short,rgb

	start i8
	slwi 6,6,1
	.irp j,0,1,2,3
	texel \j,byte
	rlwimi 10,10,8,16,23
	sth 10,2*\j(3)
	.endr
	done i8

	start ia88
	.irp j,0,1,2,3
	texel \j,short
	srwi 9,10,8
	rlwimi 9,10,8,16,23
	sth 9,2*\j(3)
	.endr
	done ia88

	start rgba16
	.irp j,0,1,2,3
	texel \j,short
	rgb5a3 \j
	.endr
	done rgba16

	start rgba32
	.irp j,0,1,2,3
	lhz 8,2*\j(5)
	xor 8,8,6
	slwi 8,8,2
	lwzx 10,4,8
	rotlwi 9,10,8
	srwi 11,10,8
	sth 9,2*\j(3)
	sth 11,32+2*\j(3)
	.endr
	done rgba32

	/* UYVY pairs. r7 points to signed k0..k3 instead of a palette.
	 * The GX alpha byte stores the original luma for this format. */
	.macro yuv_clamp reg
	addi \reg,\reg,128
	srawi \reg,\reg,8
	add \reg,\reg,8
	cmplwi \reg,255
	ble 1f
	srawi \reg,\reg,31
	nor \reg,\reg,\reg
1:
	.endm
	start uyvy
	.irp j,0,1,2,3
	lhz 8,2*\j(5)
	xor 8,8,6
	rlwinm 9,8,1,15,29
	slwi 8,8,1
	add 11,4,9
	lhzx 8,4,8
	lbz 9,0(11)
	lbz 10,2(11)
	clrlwi 8,8,24
	addi 9,9,-128
	addi 10,10,-128
	lwz 11,0(7)
	lwz 12,4(7)
	lwz 0,8(7)
	mullw 11,11,10
	mullw 12,12,9
	mullw 0,0,10
	yuv_clamp 11
	stb 8,2*\j(3)
	stb 11,2*\j+1(3)
	add 12,12,0
	lwz 11,12(7)
	mullw 11,11,9
	yuv_clamp 12
	yuv_clamp 11
	stb 12,32+2*\j(3)
	stb 11,33+2*\j(3)
	.endr
	done uyvy

	/* Whole texture: r3 row converter, r4 aligned output, r5 source,
	 * r6 coefficients/palette, r7 GXRowPlan. wrapS==0 selects TMEM.
	 * Stack +8 holds up to 8 columns, +24 four XORs, +40 four inputs. */
	start gx_tiles
	stwu 1,-128(1)
	mflr 0
	stw 0,132(1)
	stmw 14,56(1)
	mr 31,3
	mr 30,4
	mr 29,5
	mr 28,6
	mr 19,7
	lwz 27,0(7)
	lwz 26,4(7)
	lwz 25,8(7)
	lwz 24,12(7)
	lwz 8,16(7)
	lwz 18,36(7)
	cmpwi 18,0
	bne .Lgx_wrap
	lhz 14,20(7)
	lhz 15,22(7)
	lhz 16,24(7)
	lhz 17,26(7)
	b .Lgx_sizes
.Lgx_wrap:
	/* Backgrounds use r14/r15 for running X/Y remainders. */
	li 15,0
	lwz 16,40(7)
.Lgx_sizes:
	cmpwi 8,1
	li 23,4
	li 22,32
	bne 1f
	li 23,8
1:	cmpwi 8,4
	bne 2f
	li 22,64
2:	cmpwi 26,0
	beq .Lgx_done
	cmpwi 27,0
	beq .Lgx_done
	li 20,0
.Lgx_y:
	cmpwi 18,0
	li 21,0
	bne .Lgx_background
	lhz 3,28(19)
	lhz 4,30(19)
	lhz 5,32(19)
	lhz 6,34(19)
	.irp k,0,1,2,3
	addi 8,20,\k
	cmplw 8,3
	mr 9,8
	ble 1f
	mr 9,3
1:	and. 8,8,5
	and 9,9,4
	beq 2f
	xor 9,9,4
2:	cmplw 9,6
	ble 3f
	mr 9,6
3:	mullw 10,9,25
	rlwinm 11,9,1,30,30
	add 10,10,24
	stw 11,24+4*\k(1)
	rlwinm 10,10,3,20,28
	add 10,10,29
	stw 10,40+4*\k(1)
	.endr
	b .Lgx_x
.Lgx_background:
	li 14,0
	li 0,0
	.irp k,0,1,2,3
	clrlwi 9,15,16
	mullw 10,9,25
	stw 0,24+4*\k(1)
	addi 15,15,1
	cmplw 15,16
	add 10,10,29
	stw 10,40+4*\k(1)
	bne 1f
	li 15,0
1:
	.endr
.Lgx_x:
	dcbz 0,30
	cmpwi 22,64
	bne 1f
	li 8,32
	dcbz 30,8
1:	cmpwi 18,0
	bne .Lgx_bg_columns
	/* Tiles are power-of-two aligned, so their final X contains every
	 * bit set by any X in the group. Test identity mapping once. */
	add 8,21,23
	addi 8,8,-1
	cmplw 8,14
	bgt .Lgx_mapped
	cmplw 8,17
	bgt .Lgx_mapped
	andc 9,8,15
	and 10,8,16
	or. 9,9,10
	bne .Lgx_mapped
	mr 8,21
	b .Lgx_linear
.Lgx_bg_columns:
	mr 8,14
	add 14,14,23
	cmplw 14,18
	bgt .Lgx_cross
	bne 1f
	li 14,0
1:	/* Packing is safe only while a group fits in one 16-bit range. */
	cmplwi 8,65528
	bgt .Lgx_cross
.Lgx_linear:
	/* Pack two consecutive columns in each word. */
	clrlwi 8,8,16
	addi 9,8,1
	rlwimi 9,8,16,0,15
	lis 10,2
	ori 10,10,2
	stw 9,8(1)
	add 9,9,10
	stw 9,12(1)
	cmpwi 23,4
	beq .Lgx_write
	add 9,9,10
	stw 9,16(1)
	add 9,9,10
	stw 9,20(1)
	b .Lgx_write
.Lgx_cross:
	mtctr 23
	addi 9,1,6
1:	sthu 8,2(9)
	addi 8,8,1
	cmplw 8,18
	bne 2f
	li 8,0
2:	bdnz 1b
	mr 14,8
	b .Lgx_write
.Lgx_mapped:
	mtctr 23
	addi 9,1,6
	mr 8,21
1:	cmplw 8,14
	mr 10,8
	ble 2f
	mr 10,14
2:	and. 11,8,16
	and 10,10,15
	beq 3f
	xor 10,10,15
3:	cmplw 10,17
	ble 4f
	mr 10,17
4:	sthu 10,2(9)
	addi 8,8,1
	bdnz 1b
.Lgx_write:
	/* Private row kernels above leave columns, lookup and CTR live. */
	mtctr 31
	addi 5,1,8
	mr 7,28
	.irp k,0,1,2,3
	addi 3,30,8*\k
	lwz 4,40+4*\k(1)
	lwz 6,24+4*\k(1)
	bctrl
	.endr
	dcbf 0,30
	cmpwi 22,64
	bne 1f
	li 8,32
	dcbf 30,8
1:	add 21,21,23
	add 30,30,22
	cmplw 21,27
	blt .Lgx_x
	addi 20,20,4
	cmplw 20,26
	blt .Lgx_y
.Lgx_done:
	lwz 0,132(1)
	lmw 14,56(1)
	mtlr 0
	addi 1,1,128
	done gx_tiles
#endif
