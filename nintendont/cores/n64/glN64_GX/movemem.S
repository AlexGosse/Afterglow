/* MoveMem variants based on glN64_GX F3D*, Orkin and GLideN64.
 * GPL-2.0-or-later. r3/r4 are the original two display-list words. */
#if !defined(AFTERGLOW_PORTABLE) && !defined(DEBUG) && !defined(RSPTHREAD)
	.text
	.macro begin name
	.globl \name
	.type \name,@function
\name:
	.endm
	.macro finish name
	.size \name,.-\name
	.endm

	/* Fast3D uses even selectors 0x86..0x94 for the eight lights. */
	begin F3D_MoveMem
	rlwinm 5,3,16,24,31
	mr 3,4
	addi 6,5,-134
	andi. 7,6,0xfff1
	bne .Lf3d_special
	srwi 4,6,1
	addi 4,4,1
	b gSPLight
.Lf3d_special:
	cmpwi 5,128
	beq .Lviewport
	cmpwi 5,158
	bnelr
	li 5,24
	b .Lmatrix
	finish F3D_MoveMem

	/* Offset is given in 8-byte units. For x in 0..255, x*171>>9
	 * equals floor(x/3), the slot for each 24-byte record. */
	.macro decode name,special=.Lspecial
	begin \name
	clrlwi 5,3,24
	rlwinm 6,3,24,24,31
	mr 3,4
	cmpwi 5,10
	bne \special
	.endm
	decode F3DEX2_MoveMem
.Lregular:
	mulli 6,6,171
	srwi 4,6,9
	cmpwi 4,2
	blt .Llook
	addi 4,4,-1
	b gSPLight
	finish F3DEX2_MoveMem

	decode F3DEX2ACCLAIM_MoveMem
	/* After offset 72, use 16-byte records starting at offset 96.
	 * Preserve unsigned wrap at 80/88: these indices are rejected. */
	cmplwi 6,9
	ble .Lregular
	slwi 6,6,3
	addi 6,6,-96
	srwi 4,6,4
	addi 4,4,2
	b gSPLightAcclaim
	finish F3DEX2ACCLAIM_MoveMem

	decode F3DCBFD_MoveMem,.Lcbfd
	cmpwi 6,12
	bltlr
	mulli 6,6,171
	srwi 4,6,10
	addi 4,4,-1
	b gSPLight
.Lcbfd:
	/* Conker uses selector 14 for the normal array. */
	cmpwi 5,14
	beq .Lnormal
	cmpwi 5,8
	beq .Lviewport
	blr
.Lnormal:
	b gSPSetVertexColorBase
	finish F3DCBFD_MoveMem

	decode F3DFLX2_MoveMem
	cmpwi 6,3
	bltlr
	cmpwi 6,6
	blt .Lalpha
	b .Lregular
	finish F3DFLX2_MoveMem

.Lspecial:
	cmpwi 5,8
	beq .Lviewport
	cmpwi 5,14
	bnelr
	li 5,8
	b .Lmatrix
.Llook:
	b gSPLookAt
.Lviewport:
	b gSPViewport
.Lmatrix:
	/* RSP dispatch has consumed word pair one. Skip the remaining
	 * three pairs (F3D) or one pair (F3DEX2) even if loading failed. */
	mflr 0
	stwu 1,-16(1)
	stw 0,20(1)
	stw 5,8(1)
	bl gSPForceMatrix
	lis 3,RSP@ha
	addi 3,3,RSP@l
	lwz 4,72(3)
	lwz 5,8(1)
	lwz 0,20(1)
	slwi 4,4,2
	lwzx 6,3,4
	mtlr 0
	add 6,6,5
	stwx 6,3,4
	addi 1,1,16
	blr

	/* F-Zero X alpha light. The last signed 8.8 component is at +12. */
	.type ag_flx_alpha,@function
ag_flx_alpha:
.Lalpha:
	lis 12,gSP@ha
	addi 12,12,gSP@l
	lis 11,RDRAMSize@ha
	lwz 11,RDRAMSize@l(11)
	rlwinm 6,3,10,26,29
	clrlwi 5,3,8
	lwzx 6,12,6
	addi 7,11,-1
	add 5,5,6
	and 5,5,7
	addi 7,5,14
	cmplw 7,11
	bgt .Lalpha_return
	lis 6,RDRAM@ha
	lwz 6,RDRAM@l(6)
	add 6,6,5
	addi 3,12,17012
	lis 4,0x3b80
	stw 4,0(3)
	li 7,1
	lfs 3,0(3)
	.irp i,0,1,2
	/* psq_l fN,8+2*N(r6),1,7 */
	.long (56<<26)|(\i<<21)|(6<<16)|(1<<15)|(7<<12)|(8+2*\i)
	.endr
	fmuls 0,0,3
	fmuls 1,1,3
	fmuls 2,2,3
	stw 7,24(3)
	stfs 0,0(3)
	stfs 1,4(3)
	stfs 2,8(3)
	b ag_geometry_normalize
.Lalpha_return:
	blr
	finish ag_flx_alpha
#endif
