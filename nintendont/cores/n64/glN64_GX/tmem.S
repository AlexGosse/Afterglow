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
	 * All input and output words are big-endian. */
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
#endif
