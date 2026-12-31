/* glN64_GX geometry state from Orkin and sepp256's gSP.cpp.
 * GPL-2.0-or-later. Paired loads with the GQR setup in n64.c.
 * See gSP.cpp for ABI checks and the portable reference. */
#if !defined(AFTERGLOW_PORTABLE) && !defined(DEBUG)
	.text
	.macro begin name
	.globl \name
	.type \name,@function
\name:
	.endm
	.macro finish name
	.size \name,.-\name
	.endm
	.macro load fd,off,ra,gqr,one=0
	.long (56<<26)|(\fd<<21)|(\ra<<16)|(\one<<15)|(\gqr<<12)|(\off)
	.endm
	.macro pair fs,off,ra
	.long (60<<26)|(\fs<<21)|(\ra<<16)|(\off)
	.endm
	.macro state
	lis 12,gSP@ha
	addi 12,12,gSP@l
	.endm
	/* Segment-relative address in r3. Mirror first, then check the entire
	 * record fits, just as in RSP_SegmentToPhysical and each caller. */
	.macro source size
	state
	lis 11,RDRAMSize@ha
	lwz 11,RDRAMSize@l(11)
	rlwinm 6,3,10,26,29
	clrlwi 5,3,8
	lwzx 6,12,6
	addi 7,11,-1
	add 5,5,6
	and 5,5,7
	addi 7,5,\size
	cmplw 7,11
	bgtlr
	lis 6,RDRAM@ha
	lwz 6,RDRAM@l(6)
	add 3,6,5
	.endm

	begin gSPViewport
	source 16
	addi 5,12,17072
	lis 6,0x3e80
	lis 7,0x3a80
	stw 6,0(5)
	stw 7,4(5)
	lfs 8,0(5)
	lfs 9,4(5)
	.irp i,0,1,2,3,4,5,6,7
	load \i,2*\i,3,7,1
	.endr
	fmuls 0,0,8
	fmuls 1,1,8
	fmadds 2,2,9,9
	fmuls 4,4,8
	fmuls 5,5,8
	fmadds 6,6,9,9
	/* A missing microcode preserves the signed Y scale. */
	lis 6,GBI@ha
	addi 6,6,GBI@l
	lwz 6,1032(6)
	cmpwi 6,0
	beq .Lsigned
	lwz 6,20(6)
	cmpwi 6,0
	bne .Lsigned
	fabs 1,1
.Lsigned:
	fsubs 8,4,0
	fsubs 9,5,1
	fadds 10,0,0
	fadds 11,1,1
	fsubs 12,6,2
	fadds 13,6,2
	lwz 6,17184(12)
	.irp i,0,1,2,3,4,5,6,7,8,9,10,11,12,13
	stfs \i,4*\i(5)
	.endr
	ori 6,6,1
	stw 6,17184(12)
	blr
	finish gSPViewport

	begin gSPLight
	addi 4,4,-1
	cmplwi 4,7
	bgtlr
	source 16
	mulli 4,4,48
	addi 5,12,16628
	add 5,5,4
	/* Directional bytes and Zelda attenuation bytes retain the full
	 * address. Position uses the original halfword index (address>>1). */
	clrrwi 6,3,1
	load 0,0,3,2
	load 1,2,3,2,1
	load 2,8,3,6
	load 3,10,3,6,1
	load 4,8,6,7
	load 5,12,6,7,1
	load 6,3,3,4,1
	load 7,7,3,4,1
	load 8,14,3,4,1
	pair 0,0,5
	stfs 1,8(5)
	pair 2,12,5
	stfs 3,20(5)
	pair 4,24,5
	stfs 5,32(5)
	stfs 6,36(5)
	stfs 7,40(5)
	stfs 8,44(5)
	addi 3,5,12
	b ag_geometry_normalize
	finish gSPLight

	begin gSPLightAcclaim
	cmplwi 4,7
	bgtlr
	source 16
	mulli 4,4,48
	addi 5,12,16628
	add 5,5,4
	clrrwi 6,3,1
	load 0,6,3,2
	load 1,8,3,2,1
	load 2,0,6,7
	load 3,4,6,7,1
	load 4,10,6,7,1
	load 5,12,6,3,1
	load 6,14,6,5,1
	pair 0,0,5
	stfs 1,8(5)
	pair 2,24,5
	stfs 3,32(5)
	stfs 4,36(5)
	stfs 5,40(5)
	stfs 6,44(5)
	blr
	finish gSPLightAcclaim

	begin gSPLookAt
	source 12
	mulli 5,4,12
	addi 6,12,17012
	add 5,5,6
	load 0,8,3,6
	load 1,10,3,6,1
	lbz 7,8(3)
	lbz 8,9(3)
	cntlzw 4,4
	srwi 4,4,5
	or 7,7,8
	or 7,7,4
	addic 7,7,-1
	li 7,0
	addze 7,7
	pair 0,0,5
	stfs 1,8(5)
	stw 7,24(6)
	mr 3,5
	b ag_geometry_normalize
	finish gSPLookAt

	begin gSPModifyVertex
	state
	cmplwi 4,16
	mulli 3,3,56
	add 3,3,12
	bne .Lst
	addi 3,3,2312
	stw 5,0(3)
	load 0,0,3,2
	load 1,2,3,2
	pair 0,0,3
	pair 1,8,3
	b .Lvertex_done
.Lst:
	cmplwi 4,20
	bnelr
	lis 6,0x3d00
	addi 3,3,2328
	stw 5,0(3)
	stw 6,4(3)
	load 0,0,3,7,1
	load 1,2,3,7,1
	lfs 2,4(3)
	lfs 3,17044(12)
	lfs 4,17048(12)
	fmuls 0,0,2
	fmuls 1,1,2
	fdivs 0,0,3
	fdivs 1,1,4
	stfs 0,0(3)
	stfs 1,4(3)
.Lvertex_done:
	blr
	finish gSPModifyVertex

	begin gSPLightColor
	addi 3,3,-1
	cmplwi 3,7
	bgtlr
	state
	mulli 3,3,48
	addi 5,12,16628
	add 5,5,3
	stw 4,0(5)
	load 0,0,5,2
	load 1,2,5,2,1
	pair 0,0,5
	stfs 1,8(5)
	blr
	finish gSPLightColor

	begin gSPNumLights
	cmpwi 3,8
	bgtlr
	state
	stw 3,17180(12)
	blr
	finish gSPNumLights

	begin gSPPopMatrix
	state
	lwz 5,64(12)
	cmpwi 5,0
	beqlr
	lwz 6,17184(12)
	addi 5,5,-1
	ori 6,6,2
	stw 5,64(12)
	stw 6,17184(12)
	blr
	finish gSPPopMatrix
	begin gSPPopMatrixN
	state
	lwz 5,64(12)
	addi 6,4,-1
	cmplw 5,6
	blelr
	lwz 6,17184(12)
	subf 5,4,5
	ori 6,6,2
	stw 5,64(12)
	stw 6,17184(12)
	blr
	finish gSPPopMatrixN
#endif
