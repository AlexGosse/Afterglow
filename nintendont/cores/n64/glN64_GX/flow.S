/* glN64_GX display-list flow and geometry, based on Orkin and sepp256's
 * gSP.cpp, F3DDKR.cpp and F3DEX2.cpp. GPL-2.0-or-later.
 * Layout checks and the original portable path remain in gSP.cpp.
 */
#if !defined(AFTERGLOW_PORTABLE) && !defined(DEBUG) && !defined(RSPTHREAD)
	.text
	.set PCi,72
	.set HALT,80
	.set IDLE,84
	.set NEXT,108
	.set COUNT,112
	.set GEO,17176
	.set CHANGED,17184
	.macro begin name
	.globl \name
	.type \name,@function
\name:
	.endm
	.macro finish name
	.size \name,.-\name
	.endm
	.macro base reg,name
	lis \reg,\name@ha
	addi \reg,\reg,\name@l
	.endm
	.macro global reg,name
	lis \reg,\name@ha
	lwz \reg,\name@l(\reg)
	.endm
	/* Physical address in r5, segment table r12, RDRAM size r11.
	 * Use only the low nibble of the segment ID, then mirror RAM. */
	.macro address reg
	base 12,gSP
	global 11,RDRAMSize
	rlwinm 6,\reg,10,26,29
	clrlwi 5,\reg,8
	lwzx 6,12,6
	addi 7,11,-1
	add 5,5,6
	and 5,5,7
	.endm
	.macro target reg
	address \reg
	addi 6,5,8
	cmplw 6,11
	bgtlr
	base 10,RSP
	lwz 9,PCi(10)
	cmplwi 9,17
	bgtlr
	.endm
	.macro push
	lis 8,GBI+1024@ha
	lwz 8,GBI+1024@l(8)
	cmplwi 9,16
	bgtlr
	addi 9,9,1
	cmplw 9,8
	bgelr
	stw 9,PCi(10)
	slwi 9,9,2
	.endm

	begin gSPDisplayList
	address 3
	addi 6,5,8
	cmplw 6,11
	bgtlr
	base 10,RSP
	lwz 9,PCi(10)
	push
	b .Ljump
	finish gSPDisplayList

	begin F3DDKR_DMA_DList
	rlwinm 3,3,16,24,31
	begin gSPDlistCount
	address 4
	cmpwi 5,0
	beqlr
	addi 6,5,8
	cmplw 6,11
	bgtlr
	base 10,RSP
	lwz 9,PCi(10)
	push
	addi 3,3,1
	stw 3,COUNT(10)
	b .Ljump
	finish gSPDlistCount
	finish F3DDKR_DMA_DList

	begin gSPBranchList
	target 3
	slwi 9,9,2
	lwzx 6,10,9
	addi 6,6,-8
	cmpw 5,6
	bne .Ljump
	/* Gauntlet Legends idles by jumping to the current instruction. */
	li 7,1
	stwx 5,10,9
	stw 7,IDLE(10)
	stw 7,HALT(10)
	blr
.Ljump:
	global 8,RDRAM
	lbzx 6,8,5
	stwx 5,10,9
	stw 6,NEXT(10)
	blr
	finish gSPBranchList

	.macro conditional name,offset,equal
	begin \name
	cmplwi 4,255
	bgtlr
	target 3
	mulli 4,4,56
	slwi 9,9,2
	add 12,12,4
	lfs 0,2284+\offset(12)
	fcmpu 0,0,1
	.if \equal
	cror 0,0,2
	.endif
	bgelr
	stwx 5,10,9
	blr
	finish \name
	.endm
	conditional gSPBranchLessZ,8,1
	conditional gSPBranchLessW,12,0

	begin gSPEndDisplayList
	base 10,RSP
	lwz 9,PCi(10)
	cmpwi 9,0
	beq 1f
	addi 9,9,-1
	stw 9,PCi(10)
	blr
1:	li 9,1
	stw 9,HALT(10)
	blr
	finish gSPEndDisplayList

	begin gSPDMADisplayList
	target 3
	slwi 4,4,3
	add 6,3,4
	cmplw 6,11
	bgtlr
	mflr 0
	stwu 1,-48(1)
	stw 0,52(1)
	stmw 26,16(1)
	slwi 9,9,2
	lwzx 26,10,9
	mr 27,3
	mr 28,4
	mr 29,10
	base 30,GBI
	global 31,RDRAM
	stwx 5,29,9
.Ldma:
	subf 6,27,5
	cmplw 6,28
	bge .Lrestore
	addi 8,5,8
	cmplw 8,11
	bgt .Lrestore
	add 7,31,5
	lwz 3,0(7)
	lwz 4,4(7)
	stwx 8,29,9
	rlwinm 6,3,10,22,29
	lwzx 6,30,6
	/* The original peeks a word beyond the final command. Keep the
	 * same next opcode whenever present, and zero it at end of RAM. */
	li 7,0
	bge 1f
	lbzx 7,31,8
1:	mtctr 6
	stw 7,NEXT(29)
	bctrl
	/* A callback may have changed PC or pushed/popped a list. */
	lwz 9,PCi(29)
	global 11,RDRAMSize
	global 31,RDRAM
	cmplwi 9,17
	bgt .Lexit
	slwi 9,9,2
	lwzx 5,29,9
	b .Ldma
.Lrestore:
	stwx 26,29,9
.Lexit:
	lwz 0,52(1)
	lmw 26,16(1)
	mtlr 0
	addi 1,1,48
	blr
	finish gSPDMADisplayList

	begin gSPSegment
	cmplwi 3,15
	bgtlr
	base 12,gSP
	slwi 3,3,2
	stwx 4,12,3
	blr
	finish gSPSegment
	begin gSPClipRatio
	blr
	finish gSPClipRatio
	begin gSPSprite2DBase
	blr
	finish gSPSprite2DBase
	begin F3DEX2_DMAIO
	address 4
	stw 5,17040(12)
	blr
	finish F3DEX2_DMAIO
	begin gSPSetVertexColorBase
	address 3
	stw 5,16620(12)
	blr
	finish gSPSetVertexColorBase
	begin F3DDKR_DMA_Offsets
	clrlwi 3,3,8
	clrlwi 4,4,8
	begin gSPSetDMAOffsets
	base 12,gSP
	stw 3,17224(12)
	stw 4,17220(12)
	blr
	finish gSPSetDMAOffsets
	finish F3DDKR_DMA_Offsets
	begin F3DDKR_MoveWord
	clrlwi 5,3,24
	cmpwi 5,2
	beq 1f
	cmpwi 5,10
	beq 2f
	b F3D_MoveWord
1:	base 12,gSP
	clrlwi 4,4,31
	stw 4,72(12)
	blr
2:	base 12,gSP
	lwz 5,CHANGED(12)
	rlwinm 4,4,26,30,31
	ori 5,5,2
	stw 4,64(12)
	stw 5,CHANGED(12)
	blr
	finish F3DDKR_MoveWord

	.macro geometry fn,op
	begin \fn
	base 12,gSP
	lwz 6,GEO(12)
	lwz 7,CHANGED(12)
	.ifc \op,set
	or 6,6,3
	.else
	andc 6,6,3
	.ifc \op,both
	or 6,6,4
	.endif
	.endif
	ori 7,7,8
	stw 6,GEO(12)
	stw 7,CHANGED(12)
	blr
	finish \fn
	.endm
	geometry gSPGeometryMode,both
	geometry gSPSetGeometryMode,set
	geometry gSPClearGeometryMode,clear
#endif
