/* GX texture eviction, after glN64_GX Textures.cpp (Orkin, sepp256).
 * GPL-2.0-or-later. Layout assertions and heap policy stay in Textures.cpp. */
#if !defined(AFTERGLOW_PORTABLE) && !defined(DEBUG)
	.text
	.set age,52
	.set bytes,156
	.set lower,160
	.set higher,164
	.set framebuffer,172
	.set bottom,0
	.set top,4
	.set total,20
	.set count,24
	.set dummy,164

	.macro address reg,var
	lis \reg,\var@ha
	addi \reg,\reg,\var@l
	.endm
	.macro save
	stwu 1,-32(1)
	mflr 0
	stw 0,36(1)
	stmw 28,16(1)
	.endm
	.macro restore
	lwz 0,36(1)
	lmw 28,16(1)
	mtlr 0
	addi 1,1,32
	blr
	.endm

	/* Clear all references, including the case of a dual-texture draw
	 * with both stages bound to the same slot. */
	.macro forget reg,offset
	lwz 8,\offset(\reg)
	cmpw 8,3
	bne 1f
	stw 0,\offset(\reg)
1:
	.endm
	.macro clear_refs base
	address 7,bgKeep
	li 0,0
	forget 7,0
	forget 7,4
	forget 7,8
	forget 7,12
	forget \base,8
	forget \base,12
	.endm

	.globl TextureCache_RemoveBottom
	.type TextureCache_RemoveBottom,@function
TextureCache_RemoveBottom:
	save
	address 31,cache
	lwz 3,bottom(31)
	clear_refs 31
	lwz 29,higher(3)
	lwz 7,bytes(3)
	lwz 8,total(31)
	lwz 9,framebuffer(3)
	subf 8,7,8
	cmpwi 9,0
	stw 8,total(31)
	beq 1f
	bl FrameBuffer_RemoveBufferForTexture
	lwz 3,bottom(31)
1:	cmpwi 29,0
	bne 2f
	stw 29,top(31)
2:	bl ag_texture_release
	cmpwi 29,0
	stw 29,bottom(31)
	beq 3f
	li 0,0
	stw 0,lower(29)
3:	lwz 7,count(31)
	addi 7,7,-1
	stw 7,count(31)
	restore
	.size TextureCache_RemoveBottom,.-TextureCache_RemoveBottom

	.globl TextureCache_Remove
	.type TextureCache_Remove,@function
TextureCache_Remove:
	address 5,cache
	clear_refs 5
.Lrelease:
	save
	mr 31,5
	mr 30,3
.Lunlink:
	lwz 7,framebuffer(30)
	cmpwi 7,0
	beq 1f
	mr 3,30
	bl FrameBuffer_RemoveBufferForTexture
1:	lwz 7,higher(30)
	lwz 8,lower(30)
	cmpwi 7,0
	cmpwi 1,8,0
	beq 2f
	stw 8,lower(7)
	b 3f
2:	stw 8,top(31)
3:	beq 1,4f
	stw 7,higher(8)
	b 5f
4:	stw 7,bottom(31)
5:	lwz 7,bytes(30)
	lwz 8,total(31)
	mr 3,30
	subf 8,7,8
	stw 8,total(31)
	bl ag_texture_release
	lwz 7,count(31)
	li 3,1
	addi 7,7,-1
	stw 7,count(31)
	restore
	.size TextureCache_Remove,.-TextureCache_Remove

	.globl ag_texture_evict
	.type ag_texture_evict,@function
ag_texture_evict:
	/* r3 framebuffer policy, r4 permit fallback, r12 first kept
	 * candidate. Eviction never needs a second background scan when
	 * the initial pass found a candidate protected only by BG_KEEP. */
	address 5,cache
	lwz 6,bottom(5)
	lwz 7,dummy(5)
	lwz 8,8(5)
	lwz 9,12(5)
	lis 10,pinnedTexture@ha
	lwz 10,pinnedTexture@l(10)
	address 11,bgKeep
	li 12,0
	cmpwi 6,0
	beq .Lexhausted
.Lsearch:
	cmpw 6,7
	beq .Lnext
	cmpw 6,8
	beq .Lnext
	cmpw 6,9
	beq .Lnext
	cmpw 6,10
	beq .Lnext
	cmpwi 3,0
	beq .Lbg
	lwz 0,framebuffer(6)
	cmpwi 0,0
	beq .Lbg
	lwz 0,age(6)
	cmplwi 0,2
	blt .Lnext
.Lbg:
	.irp offset,0,4,8,12
	lwz 0,\offset(11)
	cmpw 0,6
	beq .Lheld
	.endr
	/* The search has already excluded current and kept textures. */
	mr 3,6
	b .Lrelease
.Lheld:
	cmpwi 12,0
	bne .Lnext
	mr 12,6
.Lnext:
	lwz 6,higher(6)
	cmpwi 6,0
	bne .Lsearch
.Lexhausted:
	cmpwi 4,0
	bne .Lforce
	cmpwi 3,0
	beqlr
	b FrameBuffer_RemoveBottom

.Lforce:
	save
	mr 31,5
	mr 30,12
	lwz 29,count(5)
	mr 28,3
	cmpwi 3,0
	beq .Ldrop
	bl FrameBuffer_RemoveBottom
	lwz 7,count(31)
	cmplw 7,29
	blt .Lsuccess
.Ldrop:
	address 11,bgKeep
	lwz 7,0(11)
	lwz 8,4(11)
	lwz 9,8(11)
	lwz 10,12(11)
	or 7,7,8
	or 9,9,10
	or. 7,7,9
	beq .Llast
	li 0,0
	stw 0,0(11)
	stw 0,4(11)
	stw 0,8(11)
	stw 0,12(11)
	lis 7,bgKeepNext@ha
	stw 0,bgKeepNext@l(7)
	cmpwi 30,0
	bne .Lunlink
	cmpwi 28,0
	beq .Llast
	bl FrameBuffer_RemoveBottom
	lwz 7,count(31)
	cmplw 7,29
	blt .Lsuccess
.Llast:
	/* Only recent framebuffer textures can still be candidates.
	 * Keep the live-surface check even under severe memory pressure. */
	cmpwi 28,0
	beq .Lfailed
	lwz 30,bottom(31)
	cmpwi 30,0
	beq .Lfailed
.Lretry:
	lwz 7,dummy(31)
	cmpw 7,30
	beq .Ladvance
	lwz 7,8(31)
	cmpw 7,30
	beq .Ladvance
	lwz 7,12(31)
	cmpw 7,30
	beq .Ladvance
	lis 7,pinnedTexture@ha
	lwz 7,pinnedTexture@l(7)
	cmpw 7,30
	beq .Ladvance
	mr 3,30
	bl FrameBuffer_IsTextureLive
	cmpwi 3,0
	beq .Lunlink
.Ladvance:
	lwz 30,higher(30)
	cmpwi 30,0
	bne .Lretry
.Lfailed:
	li 3,0
	restore
.Lsuccess:
	li 3,1
	restore
	.size ag_texture_evict,.-ag_texture_evict
#endif
