/* glN64_GX RDP commands, based on RDP.cpp by Orkin and sepp256.
 * GPL-2.0-or-later. Broadway EABI. Input command words in r3 and r4.
 * Preserve the original field masks and tail-call the state setters.
 */
#if !defined(AFTERGLOW_PORTABLE) && !defined(DEBUG)
	.text
	.macro begin name
	.globl \name
	.type \name,@function
\name:
	.endm
	.macro endfn name
	.size \name,.-\name
	.endm
	.macro field d,s,shift,width
	rlwinm \d,\s,(32-\shift)&31,32-\width,31
	.endm

	begin RDP_Unknown
	blr
	endfn RDP_Unknown
	.macro direct op
	begin RDP_\op
	b gDP\op
	endfn RDP_\op
	.endm
	direct NoOp
	direct FullSync
	direct TileSync
	direct PipeSync
	direct LoadSync

	.macro image op,dest
	begin RDP_\op
	mr 6,4
	field 5,3,0,12
	field 4,3,19,2
	field 3,3,21,3
	addi 5,5,1
	b \dest
	endfn RDP_\op
	.endm
	image SetCImg,gDPSetColorImage
	image SetTImg,gDPSetTextureImage
	begin RDP_SetZImg
	mr 3,4
	b gDPSetDepthImage
	endfn RDP_SetZImg
	begin RDP_SetFillColor
	mr 3,4
	b gDPSetFillColor
	endfn RDP_SetFillColor
	begin RDP_SetCombine
	clrlwi 3,3,8
	b gDPSetCombine
	endfn RDP_SetCombine
	begin RDP_SetOtherMode
	clrlwi 3,3,8
	b gDPSetOtherMode
	endfn RDP_SetOtherMode
	begin RDP_SetPrimDepth
	srwi 3,4,16
	clrlwi 4,4,16
	b gDPSetPrimDepth
	endfn RDP_SetPrimDepth

	.macro color op
	begin RDP_\op
	srwi 3,4,24
	field 5,4,8,8
	field 6,4,0,8
	field 4,4,16,8
	b gDP\op
	endfn RDP_\op
	.endm
	color SetEnvColor
	color SetBlendColor
	color SetFogColor
	begin RDP_SetPrimColor
	srwi 5,4,24
	field 6,4,16,8
	field 7,4,8,8
	field 8,4,0,8
	/* This command uses _SHIFTL(w0,8,8), not a right shift. */
	field 4,3,0,8
	slwi 3,4,8
	b gDPSetPrimColor
	endfn RDP_SetPrimColor
	begin RDP_FillRect
	field 5,3,14,10
	field 6,3,2,10
	field 3,4,14,10
	field 4,4,2,10
	addi 5,5,1
	addi 6,6,1
	b gDPFillRectangle
	endfn RDP_FillRect

	begin RDP_SetTile
	/* Twelve arguments: the last four are in the EABI overflow area. */
	mflr 0
	stwu 1,-32(1)
	stw 0,36(1)
	field 11,4,14,4
	field 12,4,4,4
	stw 11,8(1)
	stw 12,12(1)
	field 11,4,10,4
	field 12,4,0,4
	stw 11,16(1)
	stw 12,20(1)
	field 7,4,24,3
	field 8,4,20,4
	field 9,4,18,2
	field 10,4,8,2
	field 6,3,0,9
	field 5,3,9,9
	field 4,3,19,2
	field 3,3,21,3
	bl gDPSetTile
	lwz 0,36(1)
	addi 1,1,32
	mtlr 0
	blr
	endfn RDP_SetTile

	.macro tile op
	begin RDP_\op
	field 6,4,12,12
	field 7,4,0,12
	field 5,3,0,12
	field 8,3,12,12
	field 3,4,24,3
	mr 4,8
	b gDP\op
	endfn RDP_\op
	.endm
	tile LoadTile
	tile LoadBlock
	tile SetTileSize
	tile LoadTLUT

	begin RDP_SetConvert
	field 5,4,25,5
	rlwimi 5,3,5,23,26
	field 6,4,18,9
	field 7,4,9,9
	field 8,4,0,9
	field 4,3,4,9
	field 3,3,13,9
	b gDPSetConvert
	endfn RDP_SetConvert
	begin RDP_SetKeyR
	field 3,4,8,8
	field 5,4,16,12
	field 4,4,0,8
	b gDPSetKeyR
	endfn RDP_SetKeyR
	begin RDP_SetKeyGB
	field 5,3,12,12
	field 8,3,0,12
	field 6,4,8,8
	field 7,4,0,8
	srwi 3,4,24
	field 4,4,16,8
	b gDPSetKeyGB
	endfn RDP_SetKeyGB

	/* An IEEE single with exponent 21 has a quarter-unit mantissa
	 * step. Insert both 12-bit fields and subtract the common bias.
	 * Rectangles reverse the two source words relative to scissor. */
	.macro coords a,b
	lis 7,0x4a00
	stw 7,8(1)
	field 8,\a,12,12
	field 9,\a,0,12
	field 10,\b,12,12
	field 11,\b,0,12
	or 8,8,7
	or 9,9,7
	or 10,10,7
	or 11,11,7
	stw 8,12(1)
	stw 9,16(1)
	stw 10,20(1)
	stw 11,24(1)
	lfs 0,8(1)
	lfs 1,12(1)
	lfs 2,16(1)
	lfs 3,20(1)
	lfs 4,24(1)
	fsubs 1,1,0
	fsubs 2,2,0
	fsubs 3,3,0
	fsubs 4,4,0
	.endm
	begin RDP_SetScissor
	stwu 1,-32(1)
	coords 3,4
	field 3,4,24,2
	addi 1,1,32
	b gDPSetScissor
	endfn RDP_SetScissor

	/* For signed values flip the sign bit to bias each field by
	 * 32768, then subtract the correspondingly adjusted origin. */
	.macro fixedpair word,bias,off,hi,lo
	lis 7,\bias
	ori 7,7,0x8000
	srwi 8,\word,16
	clrlwi 9,\word,16
	xor 8,8,7
	xor 9,9,7
	stw 7,\off(1)
	stw 8,\off+4(1)
	stw 9,\off+8(1)
	lfs 0,\off(1)
	lfs \hi,\off+4(1)
	lfs \lo,\off+8(1)
	fsubs \hi,\hi,0
	fsubs \lo,\lo,0
	.endm
	.macro rect name,callback
	begin \name
	stwu 1,-64(1)
	coords 4,3
	fixedpair 5,0x4880,28,5,6
	fixedpair 6,0x4600,40,7,8
	field 3,4,24,3
	li 4,0                /* optional color override */
	addi 1,1,64
	b \callback
	endfn \name
	.endm
	rect ag_rdp_rect,gDPTextureRectangle
	rect ag_rdp_flip,gDPTextureRectangleFlip
#endif
