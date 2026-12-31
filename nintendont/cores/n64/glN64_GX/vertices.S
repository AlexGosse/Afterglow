/* glN64_GX vertex loaders based on gSP.cpp, Orkin and sepp256.
 * GPL-2.0-or-later. Paired loads use the GQRs selected in n64.c.
 * The freestanding assembler lacks psq mnemonics, so encode D-form
 * psq_l and psq_st directly. All disp values here are nonnegative.
 */
#ifndef AFTERGLOW_PORTABLE
	.text
	.macro qload fd,disp,ra,one,gqr
	.long (56<<26)|((\fd)<<21)|(\ra<<16)|(\one<<15)|(\gqr<<12)|(\disp)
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

	.macro read_vertex kind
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
	.endm
	.macro color_ptr kind,step
	.ifc \kind,ci
	lbz 10,7(25)
	add 10,31,10
	.else
	addi 10,25,\step-4
	.endif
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
	rlwinm 29,7,0,14,14  /* G_LIGHTING */
	mr 30,8
	mr 31,9
	.ifnc \kind,dma
	lis 11,0x3d00            /* 1/32 */
	stw 11,8(1)
	.endif
	/* A non-null eighth argument supplies the position and optional normal matrices.
	 * Keep its first three rows in the six volatile pairs f8..f13. */
	cmpwi 10,0
	beq .Lvtx_loop\@
	lwz 30,0(10)
	lwz 3,4(10)
	cmpwi 1,3,0           /* CR1.eq = unlit */
	andi. 0,7,1
	cmpwi 5,0,0           /* CR5.eq = force z to -w */
	qload 8,0,30,0,0
	qload 9,8,30,0,0
	qload 10,16,30,0,0
	qload 11,24,30,0,0
	qload 12,32,30,0,0
	qload 13,40,30,0,0
.Lproject\@:
	read_vertex \kind
	/* Match 3DMath.h's single-rounding order. The original paired XY
	 * input provides both scalars without reloading the Y component. */
#ifdef __clang__
	/* LLVM lacks the Broadway mnemonics. A-form: d,a,b,c,xo. */
	.long (4<<26)|(5<<21)|(8<<16)|(1<<6)|(12<<1)
	.long (4<<26)|(6<<21)|(9<<16)|(1<<6)|(12<<1)
	.long (4<<26)|(5<<21)|(10<<16)|(5<<11)|(1<<6)|(15<<1)
	.long (4<<26)|(6<<21)|(11<<16)|(6<<11)|(1<<6)|(15<<1)
	.long (4<<26)|(5<<21)|(12<<16)|(5<<11)|(2<<6)|(14<<1)
	.long (4<<26)|(6<<21)|(13<<16)|(6<<11)|(2<<6)|(14<<1)
#else
	ps_muls0 5,8,1
	ps_muls0 6,9,1
	ps_madds1 5,10,1,5
	ps_madds1 6,11,1,6
	ps_madds0 5,12,2,5
	ps_madds0 6,13,2,6
#endif
	qload 3,48,30,0,0
	qload 4,56,30,0,0
	color_ptr \kind,\step
#ifdef __clang__
	.long (4<<26)|(5<<21)|(3<<16)|(5<<11)|(21<<1)
	.long (4<<26)|(6<<21)|(4<<16)|(6<<11)|(21<<1)
#else
	ps_add 5,3,5
	ps_add 6,4,6
#endif
	bne 5,.Ldepth\@
#ifdef __clang__
	.long (4<<26)|(3<<21)|(6<<11)|(40<<1)
	.long (4<<26)|(6<<21)|(3<<16)|(6<<11)|(624<<1)
#else
	ps_neg 3,6
	ps_merge11 6,3,6
#endif
.Ldepth\@:
	qstore 5,0,26
	qstore 6,8,26
	beq 1,.Lrgba\@
	/* TransformVector: upper 3x3 of modelView. Preserve the original
	 * XYZ rounding order, and never touch RGB via the final Z store. */
	.ifc \kind,ni
	slwi 11,28,1
	add 11,31,11
	qload 1,0,11,0,6
	qload 2,7,25,1,6
	addi 28,28,1
	.else
	qload 1,0,10,0,6
	qload 2,2,10,1,6
	.endif
	qload 3,0,3,0,0
	qload 4,8,3,1,0
	qload 7,3,10,1,2
#ifdef __clang__
	.long (4<<26)|(5<<21)|(3<<16)|(1<<6)|(12<<1)
	.long (4<<26)|(6<<21)|(4<<16)|(1<<6)|(12<<1)
#else
	ps_muls0 5,3,1
	ps_muls0 6,4,1
#endif
	qload 3,16,3,0,0
	qload 4,24,3,1,0
	qstore 7,40,26,1
#ifdef __clang__
	.long (4<<26)|(5<<21)|(3<<16)|(5<<11)|(1<<6)|(15<<1)
	.long (4<<26)|(6<<21)|(4<<16)|(6<<11)|(1<<6)|(15<<1)
#else
	ps_madds1 5,3,1,5
	ps_madds1 6,4,1,6
#endif
	qload 3,32,3,0,0
	qload 4,40,3,1,0
#ifdef __clang__
	.long (4<<26)|(5<<21)|(3<<16)|(5<<11)|(2<<6)|(14<<1)
	.long (4<<26)|(6<<21)|(4<<16)|(6<<11)|(2<<6)|(14<<1)
#else
	ps_madds0 5,3,2,5
	ps_madds0 6,4,2,6
#endif
	qstore 5,16,26
	qstore 6,24,26,1
	b .Ladvance\@
.Lrgba\@:
	qload 1,0,10,0,2
	qload 2,2,10,0,2
	qstore 1,28,26
	qstore 2,36,26
.Ladvance\@:
	addi 25,25,\step
	addi 26,26,56
	addic. 27,27,-1
	bne .Lproject\@
	b .Lreturn\@
.Lvtx_loop\@:
	read_vertex \kind
	qstore 1,0,26
	qstore 2,8,26,1
	color_ptr \kind,\step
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
.Lreturn\@:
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

	/* Matrix multiplication follows 3DMath.h's GEKKO order. Cache the
	 * entire base in f6..f13 before writing any results, including when
	 * the destination aliases the base. Operate on two rows together. */
	.macro matrix_base
	.irp i,0,1,2,3,4,5,6,7
	qload 6+\i,8*\i,4,0,0
	.endr
	.endm

	/* LLVM lacks ps_muls0, ps_madds0 and ps_madds1. These are the
	 * A-form encodings, using the destination as the addend. */
	.macro matrix_step op,fx,fy,scalar,x,y
	.if \op==12
	.long (4<<26)|(\x<<21)|(\fx<<16)|(\scalar<<6)|(12<<1)
	.long (4<<26)|(\y<<21)|(\fy<<16)|(\scalar<<6)|(12<<1)
	.else
	.long (4<<26)|(\x<<21)|(\fx<<16)|(\x<<11)|(\scalar<<6)|(\op<<1)
	.long (4<<26)|(\y<<21)|(\fy<<16)|(\y<<11)|(\scalar<<6)|(\op<<1)
	.endif
	.endm

	.globl ag_matrix_mul
	.type ag_matrix_mul,@function
ag_matrix_mul:
	matrix_base
	.irp off,0,32
	qload 0,\off,5,0,0
	qload 1,\off+16,5,0,0
	matrix_step 12,6,7,0,2,3
	matrix_step 12,6,7,1,4,5
	matrix_step 15,8,9,0,2,3
	matrix_step 15,8,9,1,4,5
	qload 0,\off+8,5,0,0
	qload 1,\off+24,5,0,0
	matrix_step 14,10,11,0,2,3
	matrix_step 14,10,11,1,4,5
	matrix_step 15,12,13,0,2,3
	matrix_step 15,12,13,1,4,5
	qstore 2,\off,3
	qstore 3,\off+8,3
	qstore 4,\off+16,3
	qstore 5,\off+24,3
	.endr
	blr
	.size ag_matrix_mul,.-ag_matrix_mul

	.globl ag_matrix_fixed
	.type ag_matrix_fixed,@function
ag_matrix_fixed:
	matrix_base
	/* Decode both 16.16 pairs for one operand row in volatile registers.
	 * GQR3 loads unsigned fractions, GQR7 the signed integer plane. */
	.irp off,0,8,16,24
	qload 0,32+\off,5,0,3
	qload 1,36+\off,5,0,3
	qload 2,\off,5,0,7
	qload 3,4+\off,5,0,7
	.long (4<<26)|(0<<21)|(0<<16)|(2<<11)|(21<<1) /* ps_add 0,0,2 */
	.long (4<<26)|(1<<21)|(1<<16)|(3<<11)|(21<<1) /* ps_add 1,1,3 */
	matrix_step 12,6,7,0,4,5
	matrix_step 15,8,9,0,4,5
	matrix_step 14,10,11,1,4,5
	matrix_step 15,12,13,1,4,5
	qstore 4,2*\off,3
	qstore 5,2*\off+8,3
	.endr
	blr
	.size ag_matrix_fixed,.-ag_matrix_fixed
#endif
