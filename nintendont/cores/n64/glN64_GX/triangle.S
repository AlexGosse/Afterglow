/* GX triangle emission from glN64_GX OpenGL.cpp by Orkin and sepp256.
 * GPL-2.0-or-later. r3 destination, r4..6 sources, r7/r8 and r9/r10
 * optional texture offset/tile pairs, f1/f2 perspective-adjusted scales.
 */
#if !defined(AFTERGLOW_PORTABLE) && !defined(DEBUG)
	.text
	.macro copy src,off
	/* GLVertex has a 68-byte stride. Raw word copies retain all float
	 * payloads and need only the natural four-byte vertex alignment. */
	lwz 0,0(\src)
	lwz 11,4(\src)
	lwz 12,8(\src)
	stw 0,\off(3)
	stw 11,\off+4(3)
	stw 12,\off+8(3)
	lwz 0,12(\src)
	lwz 11,28(\src)
	lwz 12,32(\src)
	stw 0,\off+12(3)
	stw 11,\off+16(3)
	stw 12,\off+20(3)
	lwz 0,36(\src)
	lwz 11,40(\src)
	stw 0,\off+24(3)
	stw 11,\off+28(3)
	.endm

	/* Keep all six coordinates in flight. Use f3/f4 as the third
	 * pair after the last multiply needing the tile shift factors. */
	.macro texture tex,tile,off
	lfs 3,84(\tex)
	lfs 4,88(\tex)
	lfs 11,44(4)
	lfs 12,48(4)
	lfs 0,44(5)
	lfs 13,48(5)
	fmuls 11,11,3
	fmuls 12,12,4
	lfs 7,44(6)
	lfs 8,48(6)
	fmuls 0,0,3
	fmuls 13,13,4
	lfs 5,56(\tile)
	lfs 6,60(\tile)
	fmuls 3,7,3
	fmuls 4,8,4
	lfs 7,0(\tex)
	lfs 8,4(\tex)
	fmsubs 11,11,1,5
	fmsubs 12,12,2,6
	lfs 9,76(\tex)
	lfs 10,80(\tex)
	fmsubs 0,0,1,5
	fmsubs 13,13,2,6
	fmsubs 3,3,1,5
	fmsubs 4,4,2,6
	fadds 11,11,7
	fadds 12,12,8
	fadds 0,0,7
	fadds 13,13,8
	fadds 3,3,7
	fadds 4,4,8
	fmuls 11,11,9
	fmuls 12,12,10
	fmuls 0,0,9
	fmuls 13,13,10
	fmuls 3,3,9
	fmuls 4,4,10
	stfs 11,\off(3)
	stfs 12,\off+4(3)
	stfs 0,\off+68(3)
	stfs 13,\off+72(3)
	stfs 3,\off+136(3)
	stfs 4,\off+140(3)
	.endm

	.globl ag_emit_triangle
	.type ag_emit_triangle,@function
ag_emit_triangle:
	cmpwi 7,0
	copy 4,0
	copy 5,68
	copy 6,136
	beq 1f
	texture 7,8,48
1:	cmpwi 9,0
	beqlr
	texture 9,10,56
	blr
	.size ag_emit_triangle,.-ag_emit_triangle

	/* Evaluate the combiner's per-triangle constant selectors only once.
	 * Primary defaults are the vertex colors copied above. Secondary
	 * defaults are opaque black. r3 output, r4 gDP, r5..8 selectors. */
	.macro scalar index,missing
	cmpwi \index,11
	beq .Lprim_a\@
	cmpwi \index,13
	beq .Lenv_a\@
	cmpwi \index,15
	beq .Llod\@
	cmpwi \index,19
	beq .Lone\@
	cmpwi \index,20
	bne \missing
	li 9,0
	b .Lgot\@
.Lprim_a\@:
	lwz 9,11124(4)
	b .Lgot\@
.Lenv_a\@:
	lwz 9,11072(4)
	b .Lgot\@
.Llod\@:
	lwz 9,11108(4)
	b .Lgot\@
.Lone\@:
	lis 9,0x3f80
.Lgot\@:
	.endm
	.macro rgb index,off,secondary
	cmpwi \index,3
	beq .Lprim\@
	cmpwi \index,5
	beq .Lenv\@
	scalar \index,.Ldefault\@
	b .Lsplat\@
.Ldefault\@:
	.if \secondary
	li 9,0
	.else
	b .Lend\@
	.endif
.Lsplat\@:
	mr 10,9
	mr 11,9
	b .Lstore\@
.Lprim\@:
	lwz 9,11112(4)
	lwz 10,11116(4)
	lwz 11,11120(4)
	b .Lstore\@
.Lenv\@:
	lwz 9,11060(4)
	lwz 10,11064(4)
	lwz 11,11068(4)
.Lstore\@:
	.irp vertex,0,68,136
	stw 9,\off+\vertex(3)
	stw 10,\off+\vertex+4(3)
	stw 11,\off+\vertex+8(3)
	.endr
.Lend\@:
	.endm
	.globl ag_triangle_colors
	.type ag_triangle_colors,@function
ag_triangle_colors:
	cmpwi 5,4
	beq .Lalpha
	rgb 5,16,0
.Lalpha:
	cmpwi 6,12
	beq .Lsecondary
	scalar 6,.Lsecondary
	stw 9,28(3)
	stw 9,96(3)
	stw 9,164(3)
.Lsecondary:
	cmpwi 8,0
	beqlr
	rgb 7,32,1
	lis 9,0x3f80
	stw 9,44(3)
	stw 9,112(3)
	stw 9,180(3)
	blr
	.size ag_triangle_colors,.-ag_triangle_colors

	/* The contracted masked multiply-subtract uses a double origin
	 * and retains double precision up to the final store.
	 * An unmasked axis follows the regular GX single-precision path. */
	.macro axis off,mask,persp,origin
	lfs 5,84+\off(7)
	lfs 6,\off(7)
	lfs 7,76+\off(7)
	lfs 8,44+\off(4)
	lfs 9,44+\off(5)
	lfs 10,44+\off(6)
	andi. 0,8,\mask
	fmuls 8,8,5
	fmuls 9,9,5
	fmuls 10,10,5
	beq .Lplain\@
	fmsub 8,8,\persp,\origin
	fmsub 9,9,\persp,\origin
	fmsub 10,10,\persp,\origin
	fadd 8,6,8
	fadd 9,6,9
	fadd 10,6,10
	fmul 8,8,7
	fmul 9,9,7
	fmul 10,10,7
	frsp 8,8
	frsp 9,9
	frsp 10,10
	b .Lsave\@
.Lplain\@:
	fmsubs 8,8,\persp,\origin
	fmsubs 9,9,\persp,\origin
	fmsubs 10,10,\persp,\origin
	fadds 8,6,8
	fadds 9,6,9
	fadds 10,6,10
	fmuls 8,8,7
	fmuls 9,9,7
	fmuls 10,10,7
.Lsave\@:
	stfs 8,48+\off(3)
	stfs 9,116+\off(3)
	stfs 10,184+\off(3)
	.endm
	.globl ag_triangle_wrapped
	.type ag_triangle_wrapped,@function
ag_triangle_wrapped:
	axis 0,1,1,3
	axis 4,2,2,4
	blr
	.size ag_triangle_wrapped,.-ag_triangle_wrapped

	/* DKR DMA batches. r3 gSP, r4 command stream, r5 count (nonzero),
	 * r6 cull mask, r7 viewport cull side, r8 gSPTriangle callback.
	 * GQR7 loads pairs of signed shorts, GQR0 stores pairs of floats.
	 * Encode paired instructions explicitly for freestanding assemblers. */
	.globl ag_dma_triangles
	.type ag_dma_triangles,@function
ag_dma_triangles:
	stwu 1,-48(1)
	mflr 0
	stw 0,52(1)
	stmw 26,8(1)
	mr 26,3
	mr 27,4
	mr 28,5
	mr 29,6
	mr 30,7
	mr 31,8
	lis 9,0x3d00
	stw 9,32(1)
.Ldma:
	/* Load three S,T pairs and multiply each by 1/32. */
	.irp i,0,1,2
	.long (56<<26)|((1+\i)<<21)|(27<<16)|(7<<12)|(4+4*\i)
	.endr
	.long (56<<26)|(4<<21)|(1<<16)|(1<<15)|32
	lbz 6,0(27)
	lwz 7,17176(26)
	lwz 8,17184(26)
	andi. 6,6,0x40
	andc 7,7,29
	ori 8,8,8
	bne .Ltwo_sided
	or 7,7,30
.Ltwo_sided:
	.irp i,0,1,2
	.long (4<<26)|((1+\i)<<21)|((1+\i)<<16)|(4<<6)|(12<<1)
	lbz 3+\i,1+\i(27)
	.endr
	stw 7,17176(26)
	stw 8,17184(26)
	addi 9,26,2328
	mtctr 31
	.irp i,0,1,2
	mulli 6+\i,3+\i,56
	.endr
	/* A repeated index takes the coordinates of its last occurrence. */
	.irp i,0,1,2
	add 6+\i,6+\i,9
	.long (60<<26)|((1+\i)<<21)|((6+\i)<<16)
	.endr
	addi 27,27,16
	bctrl
	addic. 28,28,-1
	bne .Ldma
	lwz 0,52(1)
	lmw 26,8(1)
	mtlr 0
	addi 1,1,48
	blr
	.size ag_dma_triangles,.-ag_dma_triangles
#endif
