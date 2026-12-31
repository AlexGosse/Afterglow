/* Framebuffer tracking from glN64_GX FrameBuffer.cpp (Orkin, sepp256).
 * GPL-2.0-or-later. State layout checks in FrameBuffer.cpp. */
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
	.macro global reg,name
	lis \reg,\name@ha
	lwz \reg,\name@l(\reg)
	.endm
	.set texture,8
	.set start,12
	.set last,16
	.set size,20
	.set width,24
	.set height,28
	.set marker,44
	.set depth,48
	.set checked,52
	.set age,52

	begin FrameBuffer_GetBuffer
	global 4,frameBuffer
	cmpwi 4,0
	beq 2f
1:	lwz 5,start(4)
	cmplw 3,5
	beq 2f
	lwz 4,4(4)
	cmpwi 4,0
	bne 1b
2:	mr 3,4
	blr
	endfn FrameBuffer_GetBuffer

	begin FrameBuffer_FindBuffer
	global 4,frameBuffer
	mr 9,3
	li 3,0
	cmpwi 4,0
	beqlr
	li 8,0
.Lfind:
	lwz 6,start(4)
	cmplw 1,6,9
	bgt 1,.Lnext
	lwz 7,last(4)
	cmplw 7,9
	blt .Lnext
	/* Only a strictly higher start beats an earlier match.
	 * An exact start returns before the threshold could wrap. */
	cmplw 6,8
	blt .Lnext
	mr 3,4
	beqlr 1
	addi 8,6,1
.Lnext:
	lwz 4,4(4)
	cmpwi 4,0
	bne .Lfind
	blr
	endfn FrameBuffer_FindBuffer

	/* Match width and size once. Remember the first qualifying sub-buffer
	 * until an exact target supersedes it, instead of rescanning the list. */
	begin ag_fb_target
	global 6,frameBuffer
	li 7,0
	cmpwi 6,0
	beq .Ltarget_end
.Ltarget:
	lwz 8,start(6)
	cmplw 1,8,3
	bgt 1,.Ltarget_next
	lwz 9,width(6)
	cmplw 9,5
	bne .Ltarget_next
	lwz 10,size(6)
	cmplw 10,4
	bne .Ltarget_next
	beq 1,.Ltarget_exact
	cmpwi 7,0
	bne .Ltarget_next
	lwz 10,last(6)
	cmplw 3,10
	bgt .Ltarget_next
	slw 9,5,4
	subf 8,8,3
	srwi. 9,9,1
	beq .Ltarget_next
	/* diff/stride < 5 and diff%stride != 0. Four subtractions
	 * suffice, including wrap-safe handling of very large strides. */
	.rept 4
	cmplw 8,9
	blt .Lsub
	beq .Ltarget_next
	subf 8,9,8
	.endr
	cmplw 8,9
	bge .Ltarget_next
.Lsub:
	mr 7,6
.Ltarget_next:
	lwz 6,4(6)
	cmpwi 6,0
	bne .Ltarget
.Ltarget_end:
	mr 3,7
	blr
.Ltarget_exact:
	mr 3,6
	blr
	endfn ag_fb_target

	begin FrameBuffer_IsTextureLive
	global 4,frameBuffer
	cmpwi 4,0
	beq .Ldead
1:	lwz 5,texture(4)
	cmpw 5,3
	beq 2f
	lwz 4,4(4)
	cmpwi 4,0
	bne 1b
.Ldead:
	li 3,0
	blr
2:	global 6,REG+40
	lwz 5,start(4)
	cmpwi 6,0
	beq .Lrender
	lwz 7,0(6)
	lwz 8,last(4)
	clrlwi 7,7,8
	cmplw 7,5
	blt .Lrender
	cmplw 7,8
	ble .Llive
.Lrender:
	global 6,gDP+11176
	cmplw 5,6
	bne .Ldead
.Llive:
	li 3,1
	blr
	endfn FrameBuffer_IsTextureLive

	begin FrameBuffer_MoveToTop
	lis 4,frameBuffer@ha
	addi 4,4,frameBuffer@l
	lwz 5,0(4)
	lwz 6,texture(3)
	li 7,0
	cmpw 5,3
	stw 7,age(6)
	beqlr
	lwz 8,0(3)
	lwz 9,4(3)
	cmpwi 9,0
	stw 9,4(8)
	beq 1f
	stw 8,0(9)
	b 2f
1:	stw 8,4(4)
2:	stw 7,0(3)
	stw 5,4(3)
	stw 3,0(5)
	stw 3,0(4)
	mr 3,6
	b ag_fb_texture_top
	endfn FrameBuffer_MoveToTop

	begin FrameBuffer_IncrementVIcount
	global 3,frameBuffer
	cmpwi 3,0
	beqlr
1:	lwz 4,texture(3)
	lwz 3,4(3)
	lwz 5,age(4)
	cmpwi 3,0
	addi 5,5,1
	stw 5,age(4)
	bne 1b
	blr
	endfn FrameBuffer_IncrementVIcount

	begin FrameBuffer_IsValid
	cmpwi 3,0
	beqlr
	global 4,FB_frame
	lwz 5,checked(3)
	lwz 6,marker(3)
	cmpw 4,5
	beq .Lvalid
	stw 4,checked(3)
	cmpwi 6,0
	beq .Lvalid
	global 7,RDRAMSize
	lwz 8,start(3)
	cmplwi 7,16
	blt .Linvalid
	addi 7,7,-16
	cmplw 8,7
	bgt .Linvalid
	global 9,RDRAM
	add 9,9,8
	lwz 4,0(9)
	lwz 5,4(9)
	lwz 6,8(9)
	lwz 7,12(9)
	xori 4,4,2
	xori 5,5,6
	xori 6,6,4
	xori 7,7,3
	or 4,4,5
	or 6,6,7
	or 4,4,6
	lis 5,0xfffe
	ori 5,5,0xfffe
	and. 4,4,5
	bne .Linvalid
.Lvalid:
	li 3,1
	blr
.Linvalid:
	li 3,0
	blr
	endfn FrameBuffer_IsValid

	begin FrameBuffer_CopyRdram
	cmpwi 3,0
	beqlr
	li 0,0
	lwz 4,depth(3)
	lwz 5,height(3)
	stw 0,marker(3)
	cmpwi 4,0
	bnelr
	cmplwi 5,1
	blelr
	lwz 6,width(3)
	lwz 7,size(3)
	global 8,VI
	cmplw 6,8
	bne 1f
	cmplwi 7,2
	bgelr
1:	slw 6,6,7
	srwi. 6,6,1
	beqlr
	global 7,RDRAMSize
	lwz 8,start(3)
	cmplw 8,7
	bgelr
	subf 7,8,7
	cmplwi 7,16
	bltlr
	divwu 9,7,6
	cmplw 9,5
	bge 2f
	cmplwi 9,1
	blelr
	mr 5,9
2:	mullw 5,5,6
	li 6,200
	global 7,RDRAM
	divwu 5,5,6
	add 7,7,8
	li 8,2
	li 9,6
	li 10,4
	li 11,3
	stw 8,0(7)
	stw 9,4(7)
	stw 10,8(7)
	stw 11,12(7)
	cmplwi 5,4
	ble .Lstamped
	addi 5,5,-4
	srwi. 6,5,3
	addi 7,7,16
	beq 4f
	mtctr 6
3:	.irp i,0,4,8,12,16,20,24,28
	stw 0,\i(7)
	.endr
	addi 7,7,32
	bdnz 3b
4:	andi. 5,5,7
	beq .Lstamped
	mtctr 5
5:	stw 0,0(7)
	addi 7,7,4
	bdnz 5b
.Lstamped:
	li 4,1
	stw 4,marker(3)
	blr
	endfn FrameBuffer_CopyRdram

	begin FrameBuffer_RestampMarkers
	global 5,frameBuffer
	cmpwi 5,0
	beqlr
	stwu 1,-32(1)
	mflr 0
	stw 0,36(1)
	stmw 29,20(1)
	mr 31,3
	mr 30,4
	mr 29,5
1:	lwz 6,start(29)
	cmplw 6,31
	blt 2f
	addi 6,6,3
	cmplw 6,30
	bgt 2f
	mr 3,29
	bl FrameBuffer_CopyRdram
2:	lwz 29,4(29)
	cmpwi 29,0
	bne 1b
	lwz 0,36(1)
	lmw 29,20(1)
	mtlr 0
	addi 1,1,32
	blr
	endfn FrameBuffer_RestampMarkers

	/* Cache eviction. Unlink before calling the C++ texture owner, whose
	 * release path may call back into RemoveBufferForTexture. */
	begin FrameBuffer_Remove
	cmpwi 3,0
	beqlr
.Ldetach:
	lwz 5,0(3)
	lwz 6,4(3)
	lwz 4,texture(3)
	cmpwi 5,0
	cmpwi 1,6,0
	li 7,0
	beq 1f
	stw 6,4(5)
	b 2f
1:	lis 8,frameBuffer@ha
	stw 6,frameBuffer@l(8)
2:	beq 1,3f
	stw 5,0(6)
	b 4f
3:	lis 8,frameBuffer+4@ha
	stw 5,frameBuffer+4@l(8)
4:	stw 7,texture(3)
	b ag_fb_release
	endfn FrameBuffer_Remove

	.macro invalidate name,key
	begin \name
	global 4,frameBuffer+4
	cmpwi 4,0
	beqlr
1:	lwz 5,\key(4)
	cmpw 5,3
	beq 2f
	lwz 4,0(4)
	cmpwi 4,0
	bne 1b
	blr
2:	mr 3,4
	.if \key == texture
	/* The calling texture owner is already freeing this one. */
	li 5,0
	stw 5,texture(3)
	.endif
	b .Ldetach
	endfn \name
	.endm
	invalidate FrameBuffer_InvalidateBuffer,start
	invalidate FrameBuffer_RemoveBufferForTexture,texture

	begin FrameBuffer_RemoveBottom
	global 3,frameBuffer+4
	cmpwi 3,0
	beqlr
	global 4,fbUnderConstruction
	global 5,gDP+11176
	global 6,REG+40
	cmpwi 6,0
	beq 1f
	lwz 7,0(6)
	clrlwi 7,7,8
1:	cmpw 3,4
	beq 2f
	lwz 8,start(3)
	cmpw 8,5
	beq 2f
	cmpwi 6,0
	beq .Ldetach
	cmplw 8,7
	bgt .Ldetach
	lwz 9,last(3)
	cmplw 9,7
	blt .Ldetach
2:	lwz 3,0(3)
	cmpwi 3,0
	bne 1b
	blr
	endfn FrameBuffer_RemoveBottom

	.macro save_eviction
	stwu 1,-32(1)
	mflr 0
	stw 0,36(1)
	stmw 29,20(1)
	.endm
	.macro restore_eviction
	lwz 0,36(1)
	lmw 29,20(1)
	mtlr 0
	addi 1,1,32
	blr
	.endm

	begin FrameBuffer_Destroy
	li 5,0
	lis 4,fbUnderConstruction@ha
	stw 5,fbUnderConstruction@l(4)
	global 3,frameBuffer+4
	cmpwi 3,0
	beqlr
	save_eviction
	lis 31,frameBuffer+4@ha
1:	bl .Ldetach
	lwz 3,frameBuffer+4@l(31)
	cmpwi 3,0
	bne 1b
	restore_eviction
	endfn FrameBuffer_Destroy

	begin FrameBuffer_RemoveBuffersOfWidth
	global 4,frameBuffer+4
	cmpwi 4,0
	beqlr
	save_eviction
	mr 31,3
1:	lwz 5,width(4)
	lwz 30,0(4)
	cmplw 5,31
	bne 2f
	mr 3,4
	bl .Ldetach
2:	mr. 4,30
	bne 1b
	restore_eviction
	endfn FrameBuffer_RemoveBuffersOfWidth

	begin FrameBuffer_RemoveIntersections
	cmpwi 3,0
	beqlr
	global 4,frameBuffer+4
	cmpwi 4,0
	beqlr
	save_eviction
	mr 29,3
	mr 30,4
.Lreload:
	lwz 4,start(29)
	lwz 5,last(29)
.Lprobe:
	lwz 31,0(30)
	cmpw 30,29
	beq .Ladvance
	lwz 6,start(30)
	lwz 7,last(30)
	cmplw 1,6,4
	bgt 1,.Llater
	beq 1,.Lsame
	cmplw 7,4
	blt .Ladvance
	cmplw 7,5
	bge .Leviction
	/* The older interval ends within current. */
	subf 8,4,7
	mr 9,30
	b .Ltrim
.Lsame:
	cmplw 7,4
	bge .Leviction
	/* A clipped, empty interval can still share the active start. */
.Llater:
	cmplw 6,5
	bgt .Ladvance
	beq 1,.Leviction
	cmplw 5,7
	bge .Leviction
	subf 8,6,5
	mr 9,29
.Ltrim:
	lwz 10,width(29)
	lwz 11,width(30)
	cmpw 10,11
	bne .Leviction
	lwz 11,size(29)
	lwz 12,size(30)
	cmpw 11,12
	bne .Leviction
	slw 10,10,11
	srwi. 10,10,1
	beq .Leviction
	addi 8,8,1
	/* Power-of-two row strides need only a mask. */
	addi 11,10,-1
	and. 12,11,10
	bne 1f
	and. 12,11,8
	bne .Leviction
	b 2f
1:	divwu 11,8,10
	mullw 11,11,10
	cmpw 11,8
	bne .Leviction
2:	cmpw 9,29
	beq 3f
	addi 7,4,-1
	stw 7,last(30)
	b .Ladvance
3:	addi 5,6,-1
	stw 5,last(29)
	b .Ladvance
.Leviction:
	global 8,gDP+11176
	cmplw 6,8
	beq .Ladvance
	global 8,REG+40
	cmpwi 8,0
	beq .Laux
	lwz 8,0(8)
	clrlwi 8,8,8
	cmplw 6,8
	bgt .Laux
	cmplw 7,8
	bge .Ladvance
.Laux:
	/* Auxiliary targets must preserve the main display surface. */
	global 8,VI
	lwz 9,width(30)
	cmplw 9,8
	bne .Levicted
	lwz 9,size(30)
	cmplwi 9,2
	blt .Levicted
	lwz 9,width(29)
	cmplw 9,8
	bne .Ladvance
	lwz 9,size(29)
	cmplwi 9,2
	blt .Ladvance
.Levicted:
	mr 3,30
	bl .Ldetach
	mr. 30,31
	bne .Lreload
	b .Ldone
.Ladvance:
	mr. 30,31
	bne .Lprobe
.Ldone:
	restore_eviction
	endfn FrameBuffer_RemoveIntersections
#endif
