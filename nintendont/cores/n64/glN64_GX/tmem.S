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
#endif
