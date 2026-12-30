/* glN64_GX Fast3D command decoders from Orkin's F3D/F3DEX/F3DEX2.cpp.
 * GPL-2.0-or-later. Command words arrive in r3 and r4. Tail-call the
 * existing state setters, except for Tri4 with four stack arguments.
 */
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
	.macro field d,s,shift,width
	rlwinm \d,\s,(32-\shift)&31,32-\width,31
	.endm
	.irp fn,F3D_Reserved0,F3D_Reserved1,F3D_Reserved2,F3D_Reserved3,F3D_CullDL,F3D_Line3D,F3DEX_CullDL,F3DEX2_Reserved1,F3DEX2_Special_2,F3DEX2_Special_3
	begin \fn
	blr
	finish \fn
	.endr
	begin F3D_SPNoOp
	b gSPNoOp
	finish F3D_SPNoOp
	begin F3D_EndDL
	b gSPEndDisplayList
	finish F3D_EndDL
	.irp op,SetGeometryMode,ClearGeometryMode
	begin F3D_\op
	mr 3,4
	b gSP\op
	finish F3D_\op
	.endr
	begin F3DEX2_GeometryMode
	clrlwi 3,3,8
	not 3,3
	b gSPGeometryMode
	finish F3DEX2_GeometryMode

	begin F3D_Mtx
	clrlwi 5,3,16
	cmpwi 5,64
	bnelr
	mr 5,4
	field 4,3,16,8
	mr 3,5
	b gSPMatrix
	finish F3D_Mtx
	begin F3DEX2_Mtx
	lis 5,G_MTX_PUSH@ha
	lwz 5,G_MTX_PUSH@l(5)
	xor 5,3,5
	mr 3,4
	clrlwi 4,5,24
	b gSPMatrix
	finish F3DEX2_Mtx
	begin F3D_PopMtx
	mr 3,4
	b gSPPopMatrix
	finish F3D_PopMtx
	begin F3DEX2_PopMtx
	li 3,0
	srwi 4,4,6
	b gSPPopMatrixN
	finish F3DEX2_PopMtx
	begin F3D_DList
	field 5,3,16,8
	mr 3,4
	cmpwi 5,0
	bne 1f
	b gSPDisplayList
1:
	cmpwi 5,1
	bnelr
	b gSPBranchList
	finish F3D_DList

	begin F3D_Vtx
	field 5,3,16,4
	field 6,3,20,4
	mr 3,4
	addi 4,6,1
	b gSPVertex
	finish F3D_Vtx
	begin F3DEX_Vtx
	field 5,3,17,7
	field 6,3,10,6
	mr 3,4
	mr 4,6
	b gSPVertex
	finish F3DEX_Vtx
	begin F3DEX2_Vtx
	field 5,3,1,7
	field 6,3,12,8
	mr 3,4
	subf 5,6,5
	mr 4,6
	b gSPVertex
	finish F3DEX2_Vtx
	begin F3DEX_ModifyVtx
	mr 5,4
	field 4,3,16,8
	field 3,3,1,15
	b gSPModifyVertex
	finish F3DEX_ModifyVtx

	/* For all 8-bit indices floor(x*205/2048) == floor(x/10). */
	.macro vertices op,quad
	begin \op
	.if \quad
	srwi 3,4,24
	.endif
	field 7,4,16,8
	field 8,4,8,8
	clrlwi 9,4,24
	.if \quad
	mulli 3,3,205
	.endif
	mulli 7,7,205
	mulli 8,8,205
	mulli 9,9,205
	.if \quad
	srwi 3,3,11
	srwi 4,7,11
	srwi 5,8,11
	srwi 6,9,11
	b gSP1Quadrangle
	.else
	srwi 3,7,11
	srwi 4,8,11
	srwi 5,9,11
	b gSP1Triangle
	.endif
	finish \op
	.endm
	vertices F3D_Tri1,0
	vertices F3D_Quad,1
	begin F3DEX_Tri1
	field 3,4,17,7
	field 5,4,1,7
	field 4,4,9,7
	b gSP1Triangle
	finish F3DEX_Tri1
	begin F3DEX2_Tri1
	field 4,3,9,7
	field 5,3,1,7
	field 3,3,17,7
	b gSP1Triangle
	finish F3DEX2_Tri1
	begin F3DEX_Quad
	field 3,4,25,7
	field 5,4,9,7
	field 6,4,1,7
	field 4,4,17,7
	b gSP1Quadrangle
	finish F3DEX_Quad
	begin F3DEX_Tri2
	begin F3DEX2_Quad
	field 6,4,17,7
	field 7,4,9,7
	field 8,4,1,7
	field 4,3,9,7
	field 5,3,1,7
	field 3,3,17,7
	b gSP2Triangles
	finish F3DEX2_Quad
	finish F3DEX_Tri2

	begin F3D_Tri4
	mflr 0
	stwu 1,-32(1)
	stw 0,36(1)
	field 11,4,20,4
	field 12,3,12,4
	field 6,3,4,4
	field 7,4,8,4
	stw 11,8(1)
	stw 12,12(1)
	field 11,4,24,4
	srwi 12,4,28
	field 8,4,12,4
	field 9,3,8,4
	field 10,4,16,4
	stw 11,16(1)
	stw 12,20(1)
	field 5,4,4,4
	clrlwi 4,4,28
	clrlwi 3,3,28
	bl gSP4Triangles
	lwz 0,36(1)
	addi 1,1,32
	mtlr 0
	blr
	finish F3D_Tri4

	/* Normalize the offset and selector, then share common MoveWord cases.
	 * r6 distinguishes the two light strides and the meaning of index 12. */
	begin F3D_MoveWord
	clrlwi 5,3,24
	field 3,3,8,16
	li 6,0
	b .Lword
	finish F3D_MoveWord
	begin F3DEX2_MoveWord
	field 5,3,16,8
	clrlwi 3,3,16
	li 6,1
.Lword:
	cmpwi 5,6
	beq .Lsegment
	bgt .Lhigh
	cmpwi 5,0
	beq .Lmatrix
	cmpwi 5,4
	beq .Lclip
	cmpwi 5,2
	bnelr
	cmpwi 6,0
	bne .Llights2
	lis 5,0x8000
	ori 5,5,0x20
	cmplw 4,5
	bltlr
	subf 3,5,4
	srwi 3,3,5
	b gSPNumLights
.Llights2:
	lis 5,0xaaaa
	ori 5,5,0xaaab
	mulhwu 3,4,5
	srwi 3,3,4
	b gSPNumLights
.Lmatrix:
	b gSPInsertMatrix
.Lclip:
	mr 3,4
	b gSPClipRatio
.Lsegment:
	srwi 3,3,2
	clrlwi 4,4,8
	b gSPSegment
.Lhigh:
	cmpwi 5,8
	beq .Lfog
	cmpwi 5,10
	beq .Lcolor
	cmpwi 5,14
	beq .Lnorm
	cmpwi 5,12
	bnelr
	cmpwi 6,0
	bne .Lforce
	/* The 16-bit point offset is expressed in 40-byte vertex records. */
	mr 5,4
	li 6,0
	ori 6,6,0xcccd
	mullw 6,3,6
	srwi 6,6,21
	mulli 4,6,40
	subf 4,4,3
	mr 3,6
	b gSPModifyVertex
.Lforce:
	mr 3,4
	b ag_gbi_force_matrix
.Lfog:
	srawi 3,4,16
	extsh 4,4
	b gSPFogFactor
.Lnorm:
	clrlwi 3,4,16
	b gSPPerspNormalize
.Lcolor:
	cmpwi 6,0
	bne .Lcolor2
	andi. 5,3,0xff1f
	bnelr
	srwi 3,3,5
	addi 3,3,1
	b gSPLightColor
.Lcolor2:
	cmplwi 3,168
	bgtlr
	mulli 5,3,171
	srwi 5,5,12
	mulli 6,5,24
	cmpw 3,6
	bnelr
	addi 3,5,1
	b gSPLightColor
	finish F3DEX2_MoveWord
#endif
