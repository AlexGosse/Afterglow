/* glN64_GX RDP texture, color and scissor state, from gDP.cpp by
 * Orkin and sepp256. GPL-2.0-or-later. Layout checked in gDP.cpp.
 * Paired load/store opcodes use the quantizers initialized by n64.c.
 */
#if !defined(AFTERGLOW_PORTABLE) && !defined(DEBUG)
	.text
	.macro begin name
	.globl gDPSet\name
	.type gDPSet\name,@function
gDPSet\name:
	lis 12,gDP@ha
	addi 12,12,gDP@l
	.endm
	.macro finish name
	blr
	.size gDPSet\name,.-gDPSet\name
	.endm
	.macro mark mask
	lwz 10,11308(12)
	ori 10,10,\mask
	stw 10,11308(12)
	.endm
	.macro qload fd,disp,quant,one=0
	.long (56<<26)|(\fd<<21)|(1<<16)|(\one<<15)|(\quant<<12)|(\disp)
	.endm
	.macro qstore fd,disp,one=0
	.long (60<<26)|(\fd<<21)|(11<<16)|(\one<<15)|(\disp)
	.endm

	begin TextureImage
	lis 7,gSP@ha
	rlwinm 8,6,10,26,29
	addi 7,7,gSP@l
	lwzx 8,7,8
	lis 9,RDRAMSize@ha
	lwz 9,RDRAMSize@l(9)
	clrlwi 6,6,8
	slw 10,5,4
	add 6,6,8
	addi 9,9,-1
	srwi 10,10,1
	and 6,6,9
	stw 3,11136(12)
	stw 4,11140(12)
	stw 5,11144(12)
	stw 10,11148(12)
	stw 6,11152(12)
	finish TextureImage

	begin Tile
	mulli 7,7,96
	cmplwi 4,1
	add 12,12,7
	bgt 1f
	cmpwi 3,0
	bne 1f
	li 3,2
1:	stw 3,16(12)
	stw 4,20(12)
	stw 5,24(12)
	stw 6,28(12)
	stw 8,32(12)
	/* EABI overflow arguments are maskt, masks, shiftt, shifts.
	 * Force clamping independently on axes with no repeat mask. */
	lwz 3,8(1)
	lwz 4,12(1)
	lwz 5,16(1)
	lwz 6,20(1)
	cmpwi 3,0
	bne 2f
	ori 9,9,2
2:	cmpwi 4,0
	bne 3f
	ori 10,10,2
3:	stw 10,36(12)
	stw 9,40(12)
	stw 3,48(12)
	stw 4,52(12)
	stw 4,56(12)
	stw 3,60(12)
	stw 5,64(12)
	stw 6,68(12)
	finish Tile

	.macro coord src,disp
	stw \src,12(1)
	rlwinm 8,\src,30,22,31
	lfd 1,8(1)
	stw 8,88+\disp(11)
	fsubs 1,1,0
	stfs 1,72+\disp(11)
	.endm
	.macro tile_size
	mulli 3,3,96
	stwu 1,-32(1)
	/* 2^50 has spacing 1/4. Subtract it from a biased double to
	 * handle direct callers with coordinates wider than 12 bits. */
	lis 8,0x4310
	li 9,0
	stw 8,8(1)
	stw 9,12(1)
	lfd 0,8(1)
	add 11,12,3
	coord 4,0
	coord 5,4
	coord 6,8
	coord 7,12
	mark 16
	addi 1,1,32
	.endm
	begin TileSize
	tile_size
	finish TileSize

	/* TLUT: the upper 256 entries of TMEM form a ring. Each carries
	 * a 16-bit palette entry in its top bits and 48 zero bits. */
	.globl gDPLoadTLUT
	.type gDPLoadTLUT,@function
gDPLoadTLUT:
	lis 12,gDP@ha
	addi 12,12,gDP@l
	tile_size
	lwz 3,28(11)
	lwz 4,88(11)
	lwz 5,92(11)
	cmplwi 3,256
	bltlr
	lwz 6,11140(12)
	lwz 7,11148(12)
	lwz 8,11152(12)
	slw 6,4,6
	mullw 7,5,7
	srwi 6,6,1
	add 8,8,7
	add 8,8,6
	/* Match the original fixed 16-entry load for palette banks 1..15. */
	cmplwi 3,272
	li 9,16
	bge .Lvalidate
	lwz 6,96(11)
	lwz 7,100(11)
	subf 6,4,6
	subf 7,5,7
	addi 6,6,1
	addi 7,7,1
	mullw 9,6,7
	clrlwi. 9,9,16
	beq .Ldirty
.Lvalidate:
	lis 5,RDRAMSize@ha
	lwz 5,RDRAMSize@l(5)
	cmplw 8,5
	bgelr
	subf 5,8,5
	slwi 6,9,1
	cmplw 6,5
	bgtlr
	lis 4,RDRAM@ha
	lwz 4,RDRAM@l(4)
	add 4,4,8
	/* Entries older than one complete turn are entirely overwritten. */
	cmplwi 9,256
	ble .Lstart
	addi 6,9,-256
	add 3,3,6
	slwi 6,6,1
	add 4,4,6
	li 9,256
.Lstart:
	lis 5,TMEM@ha
	addi 5,5,TMEM@l
	addi 5,5,2048
	li 0,0
	clrlwi 3,3,24
.Lrun:
	subfic 6,3,256
	cmplw 9,6
	bgt .Lwrap
	mr 6,9
.Lwrap:
	subf 9,6,9
	slwi 3,3,3
	add 3,5,3
	srwi. 7,6,2
	beq .Ltail
	mtctr 7
.Lfour:
	lhz 7,0(4)
	lhz 8,2(4)
	lhz 10,4(4)
	lhz 11,6(4)
	addi 4,4,8
	slwi 7,7,16
	slwi 8,8,16
	slwi 10,10,16
	slwi 11,11,16
	stw 7,0(3)
	stw 0,4(3)
	stw 8,8(3)
	stw 0,12(3)
	stw 10,16(3)
	stw 0,20(3)
	stw 11,24(3)
	stw 0,28(3)
	addi 3,3,32
	bdnz .Lfour
.Ltail:
	andi. 6,6,3
	beq .Lnext
	mtctr 6
.Lone:
	lhz 7,0(4)
	addi 4,4,2
	slwi 7,7,16
	stw 0,4(3)
	stw 7,0(3)
	addi 3,3,8
	bdnz .Lone
.Lnext:
	cmpwi 9,0
	li 3,0
	bne .Lrun
.Ldirty:
	mark 8
	blr
	.size gDPLoadTLUT,.-gDPLoadTLUT

	.macro rgba name,offset,dirty
	begin \name
	stwu 1,-16(1)
	addi 11,12,\offset
	stb 3,8(1)
	stb 4,9(1)
	stb 5,10(1)
	stb 6,11(1)
	qload 1,8,2
	qload 2,10,2
	.if \dirty
	mark \dirty
	.endif
	qstore 1,0
	qstore 2,8
	addi 1,1,16
	finish \name
	.endm
	rgba EnvColor,11060,32
	rgba BlendColor,11044,0
	rgba FogColor,11028,256

	begin PrimColor
	stwu 1,-16(1)
	addi 11,12,11104
	stb 4,8(1)
	stb 5,9(1)
	stb 6,10(1)
	stb 7,11(1)
	stb 8,12(1)
	qload 1,8,2
	qload 2,10,2
	qload 3,12,2,1
	stw 3,0(11)
	mark 32
	qstore 1,4
	qstore 2,12
	qstore 3,20,1
	addi 1,1,16
	finish PrimColor

#ifndef SHOW_DEBUG
	begin PrimDepth
	stwu 1,-16(1)
	addi 11,12,11128
	slwi 3,3,1
	slwi 4,4,1
	sth 3,8(1)
	sth 4,10(1)
	qload 1,8,3
	mark 1
	qstore 1,0
	addi 1,1,16
	finish PrimDepth
#endif

	begin FillColor
	stwu 1,-16(1)
	addi 11,12,11076
	rlwinm 4,3,24,24,28
	rlwinm 5,3,29,24,28
	rlwinm 6,3,2,24,28
	clrlwi 7,3,31
	rlwinm 8,3,30,18,31
	clrlwi 9,3,30
	stb 4,8(1)
	stb 5,9(1)
	stb 6,10(1)
	stb 7,11(1)
	sth 8,12(1)
	sth 9,14(1)
	qload 1,8,2
	qload 2,10,2,1
	qload 3,11,4,1
	qload 4,12,5
	stw 3,24(11)
	qstore 1,0
	qstore 2,8,1
	qstore 3,12,1
	qstore 4,16
	addi 1,1,16
	finish FillColor

	begin KeyR
	stwu 1,-16(1)
	addi 11,12,11244
	stb 3,8(1)
	stb 4,9(1)
	stb 5,10(1)
	qload 1,8,2,1
	qload 2,9,2,1
	qload 3,10,2,1
	qstore 1,0,1
	qstore 2,16,1
	qstore 3,32,1
	addi 1,1,16
	finish KeyR

	begin KeyGB
	stwu 1,-16(1)
	addi 11,12,11244
	stb 3,8(1)
	stb 6,9(1)
	stb 4,10(1)
	stb 7,11(1)
	stb 5,12(1)
	stb 8,13(1)
	qload 1,8,2
	qload 2,10,2
	qload 3,12,2
	qstore 1,4
	qstore 2,20
	qstore 3,36
	addi 1,1,16
	finish KeyGB

	begin Convert
	slwi 3,3,23
	slwi 4,4,23
	slwi 5,5,23
	slwi 6,6,23
	srawi 3,3,22
	srawi 4,4,22
	srawi 5,5,22
	srawi 6,6,22
	ori 3,3,1
	ori 4,4,1
	ori 5,5,1
	ori 6,6,1
	stw 3,11220(12)
	stw 4,11224(12)
	stw 5,11228(12)
	stw 6,11232(12)
	stw 7,11236(12)
	stw 8,11240(12)
	finish Convert

	begin Scissor
	stwu 1,-48(1)
	lis 4,0x4080
	stw 4,8(1)
	lfs 0,8(1)
	stw 3,11192(12)
	stfs 1,11196(12)
	stfs 2,11200(12)
	stfs 3,11204(12)
	stfs 4,11208(12)
	fmuls 1,1,0
	fmuls 2,2,0
	fmuls 3,3,0
	fmuls 4,4,0
	fctiwz 1,1
	fctiwz 2,2
	fctiwz 3,3
	fctiwz 4,4
	stfd 1,8(1)
	stfd 2,16(1)
	stfd 3,24(1)
	stfd 4,32(1)
	mark 4
	lhz 5,14(1)
	lhz 6,22(1)
	lhz 7,30(1)
	lhz 8,38(1)
	sth 5,11212(12)
	sth 6,11214(12)
	sth 7,11216(12)
	sth 8,11218(12)
	addi 1,1,48
	finish Scissor
#endif
