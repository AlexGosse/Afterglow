/* glN64_GX Fast3D texture and other modes. Based on the work of
 * Orkin and sepp256 in gSP.cpp, gDP.cpp, F3D.cpp and F3DEX2.cpp.
 * GPL-2.0-or-later. Layout assertions reside alongside the C++ reference.
 */
#if !defined(AFTERGLOW_PORTABLE) && !defined(DEBUG)
	.set TEX,17044
	.set TILES,17064
	.set SP_DIRTY,17184
	.set DP_DIRTY,11308
	.text
	.macro begin name
	.globl \name
	.type \name,@function
\name:
	.endm
	.macro finish name
	.size \name,.-\name
	.endm
	.macro dp
	lis 12,gDP@ha
	addi 12,12,gDP@l
	.endm
	.macro sp
	lis 11,gSP@ha
	addi 11,11,gSP@l
	.endm
	.macro mark bits
	lwz 8,DP_DIRTY(12)
	ori 8,8,\bits
	stw 8,DP_DIRTY(12)
	.endm

	/* u16 / 65536 has at most 16 significant bits. Construct the exact
	 * float using exponent 127 + 31 - clz - 16. Zero maps to 1.0. */
	.macro scale src,slot
	cntlzw 6,\src
	cmpwi 6,32
	slw 7,\src,6
	subfic 8,6,142
	bne 1f
	li 8,127
1:	slwi 8,8,23
	rlwimi 8,7,24,9,31
	stw 8,TEX+\slot(11)
	.endm
	begin F3D_Texture
	clrlwi 5,3,24
	b .Ltex
	finish F3D_Texture
	begin F3DEX2_Texture
	rlwinm 5,3,31,25,31
.Ltex:
	sp
	srwi 9,4,16
	clrlwi 4,4,16
	scale 9,0
	scale 4,4
	rlwinm 4,3,24,29,31
	rlwinm 3,3,21,29,31
	b .Lset_texture
	finish F3DEX2_Texture

	/* Direct renderer calls provide f1/f2 scales and r3..r5 level/tile/on. */
	begin gSPTexture
	sp
	stfs 1,TEX(11)
	stfs 2,TEX+4(11)
	lwz 6,TEX(11)
	lwz 7,TEX+4(11)
	lis 8,0x3f80
	clrlwi. 6,6,1
	bne 1f
	stw 8,TEX(11)
1:	clrlwi. 7,7,1
	bne .Lset_texture
	stw 8,TEX+4(11)
.Lset_texture:
	dp
	stw 3,TEX+8(11)
	stw 5,TEX+12(11)
	stw 4,TEX+16(11)
	lwz 10,0(12)
	b .Ldirty_tiles
	finish gSPTexture

	begin needReplaceTex1ByTex0
	dp
	sp
	lwz 6,0(12)
	lwz 7,TEX+8(11)
	rlwinm 6,6,16,29,31
	xori 6,6,1
	or 6,6,7
	cntlzw 3,6
	srwi 3,3,5
	blr
	finish needReplaceTex1ByTex0

	begin gSPUpdateTextureTiles
	dp
	sp
	lwz 10,0(12)
	b .Ltiles
.Lrefresh:
	sp
.Ldirty_tiles:
	lwz 6,SP_DIRTY(11)
	ori 6,6,16
	stw 6,SP_DIRTY(11)
.Ltiles:
	/* bits 18:16 contain detail and LOD. 5 selects the next tile as
	 * base. 1 with level zero reuses tile zero in both texture slots. */
	rlwinm 6,10,16,29,31
	lwz 4,TEX+16(11)
	lwz 3,TEX+8(11)
	cmpwi 6,5
	bne 1f
	addi 4,4,1
	clrlwi 4,4,29
1:	xori 6,6,1
	or. 6,6,3
	addi 5,4,1
	clrlwi 5,5,29
	bne 2f
	mr 5,4
2:	mulli 4,4,96
	mulli 5,5,96
	addi 12,12,16
	add 4,4,12
	add 5,5,12
	stw 4,TILES(11)
	stw 5,TILES+4(11)
	blr
	finish gSPUpdateTextureTiles

	begin gDPSetOtherMode
	dp
	stw 3,0(12)
	stw 4,4(12)
	mr 10,3
	mark 0x83
	b .Lrefresh
	finish gDPSetOtherMode
	begin gDPSetCombine
	dp
	stw 3,8(12)
	stw 4,12(12)
	mark 64
	blr
	finish gDPSetCombine

	/* Original Fast3D has a direct shift and length. EX2 instead counts
	 * from the high end and encodes the length minus one. */
	.macro decode name,mode
	begin F3D_SetOtherMode_\name
	rlwinm 6,3,24,24,31
	clrlwi 7,3,24
	b .L\mode
	finish F3D_SetOtherMode_\name
	begin F3DEX2_SetOtherMode_\name
	rlwinm 6,3,24,24,31
	clrlwi 7,3,24
	subfic 6,6,32
	addi 7,7,1
	subf 6,7,6
.L\mode:
	dp
	.endm
	.macro masked offset,dirty
	li 5,1
	slw 5,5,7
	addi 5,5,-1
	slw 5,5,6
	andc 10,10,5
	and 4,4,5
	or 10,10,4
	stw 10,\offset(12)
	mark \dirty
	blr
	.endm

	decode L,low
	lwz 10,4(12)
	cmpwi 6,3
	beq .Lrender
	cmpwi 6,2
	beq .Ldepth
	cmpwi 6,0
	beq .Lalpha
	masked 4,0x81
	finish F3DEX2_SetOtherMode_L

	begin gDPSetAlphaCompare
	dp
	lwz 10,4(12)
	mr 4,3
.Lalpha:
	rlwimi 10,4,0,30,31
	stw 10,4(12)
	mark 128
	blr
	finish gDPSetAlphaCompare
	begin gDPSetDepthSource
	dp
	lwz 10,4(12)
	slwi 4,3,2
.Ldepth:
	rlwimi 10,4,0,29,29
	stw 10,4(12)
	mark 1
	blr
	finish gDPSetDepthSource
	begin gDPSetRenderMode
	dp
	lwz 10,4(12)
	or 4,3,4
.Lrender:
	/* The two command masks OR to all ones. Preserve existing low
	 * bits before including any incoming alpha/depth bits. */
	clrlwi 10,10,29
	or 10,10,4
	stw 10,4(12)
	mark 1
	blr
	finish gDPSetRenderMode

	.section .rodata
	.balign 4
.Lcases:
	.long .LditherA,.Lgeneric,.LditherC,.Lgeneric
	.long .Lkey,.Lconvert,.Lgeneric,.Lgeneric
	.long .Lfilter,.Lgeneric,.Llut,.Lgeneric
	.long .Llod,.Ldetail,.Lgeneric,.Lpersp
	.long .Lcycle,.Lgeneric,.Lgeneric,.Lpipeline
	.text
	decode H,high
	lwz 10,0(12)
	addi 5,6,-4
	cmplwi 5,19
	bgt .Lgeneric
	lis 8,.Lcases@ha
	slwi 5,5,2
	addi 8,8,.Lcases@l
	lwzx 8,8,5
	mtctr 8
	bctr
.Lgeneric:
	masked 0,2
	finish F3DEX2_SetOtherMode_H

	/* External callers supply unshifted values. Commands enter with the
	 * field in position, so skip the shift and reuse the mode word. */
	.macro highfield fn,label,shift,width,refresh=0,dirty=0
	begin \fn
	dp
	lwz 10,0(12)
	slwi 4,3,\shift
.L\label:
	rlwimi 10,4,0,32-\shift-\width,31-\shift
	stw 10,0(12)
	.if \dirty
	mark \dirty
	.endif
	.if \refresh
	b .Lrefresh
	.else
	blr
	.endif
	finish \fn
	.endm
	highfield gDPPipelineMode,pipeline,23,1
	highfield gDPSetCycleType,cycle,20,2,0,2
	highfield gDPSetTexturePersp,persp,19,1
	highfield gDPSetTextureDetail,detail,17,2,1
	highfield gDPSetTextureLOD,lod,16,1,1
	highfield gDPSetTextureLUT,lut,14,2
	highfield gDPSetTextureFilter,filter,12,2
	highfield gDPSetTextureConvert,convert,9,3
	highfield gDPSetCombineKey,key,8,1
	highfield gDPSetColorDither,ditherC,6,2
	highfield gDPSetAlphaDither,ditherA,4,2
#endif
