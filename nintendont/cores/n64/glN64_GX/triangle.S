/* GX triangle emission from glN64_GX OpenGL.cpp by Orkin and sepp256.
 * GPL-2.0-or-later. r3 destination, r4..6 sources, r7/r8 and r9/r10
 * optional texture offset/tile pairs, f1/f2 perspective-adjusted scales.
 */
#if !defined(AFTERGLOW_PORTABLE) && !defined(DEBUG)
	.text
	.macro copy src,off
	/* GLVertex has a 68-byte stride and SPVertex keeps its color at 28.
	 * Doubleword copies retain all float payloads, and the float unit
	 * needs only word alignment for them. */
	lfd 0,0(\src)
	lfd 3,8(\src)
	lfd 4,28(\src)
	lfd 5,36(\src)
	stfd 0,\off(3)
	stfd 3,\off+8(3)
	stfd 4,\off+16(3)
	stfd 5,\off+24(3)
	.endm

	/* Paired singles. These assemblers do not all know them. */
	.macro pair op,f,off,base,gqr
	.long (\op<<26)|(\f<<21)|(\base<<16)|(\gqr<<12)|(\off)
	.endm
	.macro ps_two d,a,b,op
	.long (4<<26)|(\d<<21)|(\a<<16)|(\b<<11)|(\op<<1)
	.endm
	.macro ps_times d,a,c
	.long (4<<26)|(\d<<21)|(\a<<16)|(\c<<6)|(25<<1)
	.endm
	.macro ps_plus d,a,c,b			/* a * c + b */
	.long (4<<26)|(\d<<21)|(\a<<16)|(\b<<11)|(\c<<6)|(29<<1)
	.endm
	.macro both_scales
	ps_two 1,1,2,528
	.endm

	/* ((s * shift * f1 - tile + offset) * scale) and the same for t, with
	 * both scales in f1. What does not depend on the vertex comes first,
	 * so a coordinate can differ from the C++ one in its last bits. */
	.macro texture tex,tile,off
	pair 56,3,84,\tex,0
	pair 56,5,56,\tile,0
	pair 56,7,0,\tex,0
	pair 56,9,76,\tex,0
	ps_times 3,3,1
	ps_two 7,7,5,20				/* a - b */
	pair 56,11,44,4,0
	pair 56,12,44,5,0
	ps_times 3,3,9
	pair 56,0,44,6,0
	ps_times 7,7,9
	ps_plus 11,11,3,7
	ps_plus 12,12,3,7
	ps_plus 0,0,3,7
	pair 60,11,\off,3,0
	pair 60,12,\off+68,3,0
	pair 60,0,\off+136,3,0
	.endm

	.globl ag_emit_triangle
	.type ag_emit_triangle,@function
ag_emit_triangle:
	cmpwi 7,0
	both_scales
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

	/* Whether a triangle is drawn with the game's own projection. It is
	 * not when every vertex has w > 0 and is too near for it, or every
	 * vertex lies exactly on the near plane of a depth-buffered draw. The
	 * first vertex that is neither decides. Too near means B/w - A < -1,
	 * which is B < (A-1)*w here, without a division. f1 is A-1, f2 is B.
	 * r3..5 vertices, r6 depth supplied, r7 projection row 2. */
	.macro nearby v,depth,near,own
	lfs 3,12(\v)
	lfs 4,8(\v)
	fcmpu 0,3,0
	fadds 4,4,3
	bng \own
	fcmpu 1,4,0
	beq 1,.Lon\@
	li \depth,0
.Lon\@:
	cmpwi \near,0
	beq .Lfar\@
	fmuls 5,1,3
	fcmpu 0,2,5
	blt .Lnext\@
	li \near,0
.Lfar\@:
	cmpwi \depth,0
	beq \own
.Lnext\@:
	.endm
	.globl ag_triangle_projected
	.type ag_triangle_projected,@function
ag_triangle_projected:
	lis 9,.Lunits@ha
	lfs 1,8(7)
	addi 9,9,.Lunits@l
	lfs 2,12(7)
	lfs 0,0(9)
	lfs 6,4(9)
	li 8,1
	fadds 1,1,6
	nearby 3,6,8,.Lown
	nearby 4,6,8,.Lown
	nearby 5,6,8,.Lown
	li 3,0
	blr
.Lown:
	li 3,1
	blr
	.size ag_triangle_projected,.-ag_triangle_projected

	/* Add a triangle: r3 SPVertex, r4..6 the three numbers. This is
	 * OGL_AddTriangle() for when nothing has changed since the last one.
	 * Whatever else there is to do goes to the C++ function, before
	 * anything is written. OpenGL.cpp checks the offsets. */
	.set OGL_FAR,0x8000			/* r10 is OGL+OGL_FAR */
	.set SECONDARY,0x54-OGL_FAR
	.set VERTICES,0x88-OGL_FAR
	.set NUM_TRIANGLES,0x4578-OGL_FAR
	.set NUM_VERTICES,0x4579-OGL_FAR
	.set COMBW,0xc59c-OGL_FAR
	.set USE_COMBW,0xc68c-OGL_FAR
	.set COMBW_OK,0xc690-OGL_FAR
	.macro ogl
	lis 10,(OGL+OGL_FAR)@ha
	addi 10,10,(OGL+OGL_FAR)@l
	.endm
	.globl ag_add_triangle
	.type ag_add_triangle,@function
ag_add_triangle:
	mulli 4,4,56
	lis 11,gSP@ha
	lis 12,gDP@ha
	mulli 5,5,56
	addi 11,11,gSP@l
	addi 12,12,gDP@l
	mulli 6,6,56
	lwz 0,17184(11)			/* changed */
	lwz 7,11308(12)
	add 4,3,4
	lis 9,(GBI+0x408)@ha
	or. 0,0,7
	add 5,3,5
	lwz 9,(GBI+0x408)@l(9)		/* current microcode */
	add 6,3,6
	bne .Lslow
	cmpwi 9,0
	ogl
	beq .Lslow
	lwz 0,COMBW_OK(10)
	lis 7,.Lunits@ha
	lwz 3,16(9)			/* NoN */
	addi 7,7,.Lunits@l
	cmpwi 0,0
	cmpwi 1,3,0
	lfs 0,0(7)
	beq .Lclip
	lwz 3,17176(11)
	beq 1,.Lclip
	lfs 1,COMBW+40(10)
	clrlwi 3,3,31			/* G_ZBUFFER */
	lfs 2,COMBW+44(10)
	li 8,1
	lfs 6,4(7)
	li 0,1
	fadds 1,1,6
	nearby 4,3,8,.Lchosen
	nearby 5,3,8,.Lchosen
	nearby 6,3,8,.Lchosen
	li 0,0
.Lchosen:
	lwz 3,USE_COMBW(10)
	cmpw 3,0
	beq .Ladd
.Lslow:
	mr 3,4
	mr 4,5
	mr 5,6
	b ag_triangle_slow
	/* Without the game's projection nothing may lie behind the eye. */
.Lclip:
	lwz 3,USE_COMBW(10)
	cmpwi 3,0
	bne .Ladd
	.irp v,4,5,6
	lfs 3,12(\v)
	fcmpu 0,3,0
	cror 2,0,2
	beqlr
	.endr
.Ladd:
	lwz 0,28(9)			/* texturePersp */
	lbz 3,NUM_VERTICES(10)
	lfs 1,17044(11)			/* texture scale */
	cmpwi 0,0
	lfs 2,17048(11)
	mulli 3,3,68
	lis 9,combiner@ha
	beq 1f
	lwz 0,0(12)			/* the same in otherMode */
	andis. 0,0,8
	bne 1f
	lfs 0,12(7)
	fmuls 1,1,0
	fmuls 2,2,0
1:	addi 9,9,combiner@l
	both_scales
	lis 7,cache@ha
	lwz 0,20(9)			/* usesT0 */
	addi 7,7,cache@l
	add 3,3,10
	lwz 10,8(7)
	cmpwi 1,0,0
	lwz 8,17064(11)			/* textureTile[0] */
	addi 3,3,VERTICES
	beq 1,2f
	lwz 0,172(10)			/* frameBufferTexture */
	cmpwi 0,0
	beq 2f
	lwz 0,32(8)			/* maskt, masks */
	cmpwi 0,0
	bne .Lslow
	lwz 0,36(8)
	cmpwi 0,0
	bne .Lslow
2:	copy 4,0
	copy 5,68
	copy 6,136
	beq 1,3f
	addi 10,10,64
	texture 10,8,48
3:	lwz 0,24(9)			/* usesT1 */
	cmpwi 0,0
	beq 4f
	lwz 10,12(7)
	lwz 8,17068(11)
	addi 10,10,64
	texture 10,8,56
4:	ogl
	lhz 5,0(9)
	lhz 6,4(9)
	lwz 8,SECONDARY(10)
	cmplwi 5,4			/* SHADE */
	cmplwi 1,6,12			/* SHADE_ALPHA */
	cmpwi 5,8,0
	bne .Lcolored
	bne 1,.Lcolored
	bne 5,.Lcolored
.Lcount:
	lbz 8,NUM_VERTICES(10)
	lbz 9,NUM_TRIANGLES(10)
	addi 8,8,3
	addi 9,9,1
	cmplwi 8,255
	stb 8,NUM_VERTICES(10)
	stb 9,NUM_TRIANGLES(10)
	bltlr
	b _Z17OGL_DrawTrianglesv
.Lcolored:
	mflr 0
	lhz 7,2(9)
	mtctr 0
	mr 4,12
	bl ag_triangle_colors		/* keeps ctr */
	mfctr 0
	ogl
	mtlr 0
	b .Lcount
	.size ag_add_triangle,.-ag_add_triangle

	/* Send r4 GLVertex (nonzero) from r3 to the graphics chip's pipe r5.
	 * r6 bit 0: the game's projection, bit 1: texture 0, bit 2: texture 1.
	 * GQR2 stores floats as bytes with 1.0 at 256, clamped. Each vertex is
	 * position, color and three coordinate pairs, 40 bytes, and the pipe
	 * takes the pieces in any size as long as their order is kept. */

	.macro coordinates
	fmr 6,12
	fmr 10,12
	bf 30,.Lempty0\@
	lfd 6,48(3)
.Lempty0\@:
	bf 29,.Lempty1\@
	lfd 10,56(3)
.Lempty1\@:
	stfd 6,0(5)
	stfd 10,0(5)
	stfd 12,0(5)
	.endm
	.globl ag_send_vertices
	.type ag_send_vertices,@function
ag_send_vertices:
	lis 9,.Lunits@ha
	mtcrf 1,6
	addi 9,9,.Lunits@l
	mtctr 4
	lfs 12,0(9)
	lfs 11,4(9)
	lfs 13,8(9)
	bf 31,.Ldivide
.Lsend:
	lfd 0,0(3)
	lfs 3,12(3)
	pair 56,4,16,3,0
	pair 56,5,24,3,0
	fneg 3,3
	stfd 0,0(5)
	stfs 3,0(5)
	pair 60,4,0,5,2
	pair 60,5,0,5,2
	coordinates
	addi 3,3,68
	bdnz .Lsend
	blr

	/* Without the game's projection the graphics chip gets x/w and y/w,
	 * and a depth held to -1..1 instead of being clipped. The division for
	 * the next vertex runs while this one's color and coordinates leave.
	 * After the last vertex that reads its unused neighbor, and nothing
	 * uses the result. */
.Ldivide:
	lfs 3,12(3)
	fdivs 7,13,3
	fcmpu 0,3,12
.Ldivided:
	lfs 0,0(3)
	lfs 1,4(3)
	lfs 2,8(3)
	bne .Lnonzero
	fmr 7,12
.Lnonzero:
	fmuls 2,2,7
	pair 56,4,16,3,0
	fmuls 0,0,7
	pair 56,5,24,3,0
	fmuls 1,1,7
	lfs 3,12+68(3)
	fsub 8,11,2
	fsel 2,8,11,2
	stfs 0,0(5)
	fsub 8,2,13
	stfs 1,0(5)
	fsel 2,8,13,2
	stfs 2,0(5)
	fdivs 7,13,3
	fcmpu 0,3,12
	pair 60,4,0,5,2
	pair 60,5,0,5,2
	coordinates
	addi 3,3,68
	bdnz .Ldivided
	blr
	.size ag_send_vertices,.-ag_send_vertices

	.section .rodata
	.balign 4
.Lunits:
	.float 0,-1,1,0.5
	.text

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
