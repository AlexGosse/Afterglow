/* glN64_GX vertex loaders based on gSP.cpp, Orkin and sepp256.
 * GPL-2.0-or-later. Paired loads use the GQRs selected in n64.c.
 * The freestanding assembler lacks psq mnemonics, so encode D-form
 * psq_l and psq_st directly. All disp values here are nonnegative.
 */
#ifndef AFTERGLOW_PORTABLE
	.text
	.macro qload fd,disp,ra,one,gqr
	.long (56<<26)|(\fd<<21)|(\ra<<16)|(\one<<15)|(\gqr<<12)|(\disp)
	.endm
	.macro qstore fs,disp,ra,one=0
	.long (60<<26)|(\fs<<21)|(\ra<<16)|(\one<<15)|(\disp)
	.endm

	/* AM: apply a packed 2x2 texture transform with a 16-bit offset
	 * per coordinate. Arithmetic wraps modulo 2^32 before truncation. */
	.macro transform hi,lo,bias,slot
	lhz 10,\hi(31)
	lhz 11,\lo(31)
	lhz 12,\bias(31)
	mullw 10,10,8
	mullw 11,11,9
	add 10,10,11
	addi 10,10,0x4000
	srwi 10,10,15
	add 10,10,12
	sth 10,\slot(1)
	.endm

	/* r25 source, r26 destination, r27 remaining, r28 index, r29 lighting,
	 * r30 gSPProcessVertex, r31 optional color table or texture transform. */
	.macro batch name,step,kind
	.globl \name
	.type \name,@function
\name:
	cmpwi 5,0
	beqlr
	mflr 0
	stwu 1,-80(1)
	stw 0,84(1)
	stmw 25,52(1)
	mr 25,3
	mr 26,4
	mr 27,5
	mr 28,6
	mr 29,7
	mr 30,8
	mr 31,9
	.ifnc \kind,dma
	lis 10,0x3d00            /* 1/32 */
	stw 10,8(1)
	.endif
.Lvtx_loop\@:
	qload 1,0,25,0,7
	qload 2,4,25,1,7
	.ifnc \kind,dma
	lfs 0,8(1)
	.ifc \kind,am
	lha 8,8(25)
	lha 9,10(25)
	transform 8,10,0,16
	transform 4,6,2,18
	qload 3,16,1,1,7
	qload 4,18,1,1,7
	.else
	qload 3,8,25,1,7
	qload 4,10,25,1,7
	.endif
	fmuls 3,3,0
	fmuls 4,4,0
	lhz 10,6(25)
	.ifc \kind,ci
	li 10,0
	.endif
	.ifc \kind,ni
	li 10,0
	.endif
	sth 10,52(26)
	stfs 3,44(26)
	stfs 4,48(26)
	.endif
	qstore 1,0,26
	qstore 2,8,26,1
	.ifc \kind,ci
	lbz 10,7(25)
	add 10,31,10
	.else
	addi 10,25,\step-4
	.endif
	cmpwi 29,0
	beq .Lvertex_color\@
	.ifc \kind,ni
	slwi 11,28,1
	add 11,31,11
	qload 5,0,11,0,6
	qload 6,7,25,1,6
	.else
	qload 5,0,10,0,6
	qload 6,2,10,1,6
	.endif
	qload 7,3,10,1,2
	qstore 5,16,26
	qstore 6,24,26,1
	qstore 7,40,26,1
	b .Lvertex_process\@
.Lvertex_color\@:
	qload 5,0,10,0,2
	qload 6,2,10,0,2
	qstore 5,28,26
	qstore 6,36,26
.Lvertex_process\@:
	mtctr 30
	mr 3,28
	bctrl
	.ifc \kind,ni
	cmpwi 29,0
	beq .Lnext_vertex\@
	lfs 1,28(26)
	lfs 2,32(26)
	lfs 3,36(26)
	qload 4,12,25,1,2
	qload 5,13,25,1,2
	qload 6,14,25,1,2
	fmuls 1,1,4
	fmuls 2,2,5
	fmuls 3,3,6
	stfs 1,28(26)
	stfs 2,32(26)
	stfs 3,36(26)
	.endif
.Lnext_vertex\@:
	addi 25,25,\step
	addi 26,26,56
	addi 28,28,1
	addic. 27,27,-1
	bne .Lvtx_loop\@
	lmw 25,52(1)
	lwz 0,84(1)
	addi 1,1,80
	mtlr 0
	blr
	.size \name,.-\name
	.endm
	batch ag_vtx,16,standard
	batch ag_vtx_am,16,am
	batch ag_vtx_ni,16,ni
	batch ag_vtx_ci,12,ci
	batch ag_vtx_dma,10,dma
#endif
