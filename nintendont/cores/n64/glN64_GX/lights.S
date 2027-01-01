/* Directional lights for the vertices of gSP.cpp, two at a time.
 * GPL-2.0-or-later. Games send thousands of lit vertices for each picture.
 * ag_shade_vertex in gSP.cpp is the reference. */
#if !defined(AFTERGLOW_PORTABLE) && !defined(DEBUG)
	.section .rodata
	.balign 8
.Lnumbers:
	.float 0.5,0.5,3.0,3.0
	.long 0x0da24260,0x0da24260		/* 1e-30 */
.Lhalves:
	.float 512.0,512.0
.Lpoint:
	.float 1.0,1.0,-1.0,-1.0,0.5,4.0
	.float 0.000030517578125,0.0000019073486328125	/* 2^-15, 2^-19 */
	.text
	.macro load fd,off,ra,one=0,gqr=0
	.long (56<<26)|(\fd<<21)|(\ra<<16)|(\one<<15)|(\gqr<<12)|(\off)
	.endm
	.macro store fs,off,ra,one=0
	.long (60<<26)|(\fs<<21)|(\ra<<16)|(\one<<15)|(\off)
	.endm
	/* LLVM doesn't know the paired mnemonics */
	.macro ps d,a,c,b,op
	.long (4<<26)|(\d<<21)|(\a<<16)|(\b<<11)|(\c<<6)|(\op<<1)
	.endm
	.macro ps_mul d,a,c
	ps \d,\a,\c,0,25
	.endm
	.macro ps_madd d,a,c,b
	ps \d,\a,\c,\b,29
	.endm
	.macro ps_merge d,a,b,op
	.long (4<<26)|(\d<<21)|(\a<<16)|(\b<<11)|(\op<<1)
	.endm
	.macro ps_merge00 d,a,b
	ps_merge \d,\a,\b,528
	.endm
	.macro ps_merge11 d,a,b
	ps_merge \d,\a,\b,624
	.endm

	/* r3 vertices, r4 how many (not 0), r5 lights, r6 how many. The light
	 * behind the last one is the ambient color. Makes the normals one long
	 * and sets red, green and blue, 1 at most. */
	.globl ag_light_vertices
	.type ag_light_vertices,@function
ag_light_vertices:
	mulli 7,6,48
	lis 8,.Lnumbers@ha
	addi 8,8,.Lnumbers@l
	add 7,5,7
	load 12,0,7			/* ambient red, green */
	load 13,8,7,1			/* ambient blue, 1 */
	ps 11,12,0,12,20		/* 0: ps_sub */
.Lpair:
	mr 7,3				/* the last one alone goes twice */
	cmpwi 4,1
	beq 1f
	addi 7,3,56
1:	load 1,16,3
	load 2,16,7
	load 3,24,3,1
	load 4,24,7,1
	ps_merge00 5,1,2		/* x of both, y of both, z of both */
	ps_merge11 6,1,2
	ps_merge00 3,3,4
	load 9,16,8
	load 10,8,8
	load 8,0,8
	/* A normal of length 0 stays 0 and gets the ambient color. */
	ps_madd 0,5,5,9
	ps_madd 0,6,6,0
	ps_madd 0,3,3,0
	ps 7,0,0,0,26			/* ps_rsqrte */
	ps_mul 1,7,7
	ps_mul 2,7,8
	ps 1,1,0,10,30			/* 3 - length * estimate^2: ps_nmsub */
	ps_mul 7,1,2
	ps_mul 1,5,7
	ps_mul 2,6,7
	ps_mul 3,3,7
	ps_merge00 4,12,12
	ps_merge11 5,12,12
	ps_merge00 6,13,13
	cmpwi 1,6,0
	mr 9,5
	ble 1,3f
	mtctr 6
2:	load 9,8,9			/* blue, x */
	load 10,16,9			/* y, z */
	load 8,0,9			/* red, green */
	ps 0,1,9,0,13			/* ps_muls1 */
	addi 9,9,48
	ps 0,2,10,0,14			/* ps_madds0 */
	ps 0,3,10,0,15			/* ps_madds1 */
	ps 0,0,0,11,23			/* not below 0: ps_sel */
	ps 4,0,8,4,14
	ps 5,0,8,5,15
	ps 6,0,9,6,14
	bdnz 2b
3:	ps_merge11 7,13,13
	ps 8,7,0,4,20			/* ps_sub, ps_sel */
	ps 9,7,0,5,20
	ps 10,7,0,6,20
	ps 4,8,4,7,23
	ps 5,9,5,7,23
	ps 6,10,6,7,23
	ps_merge11 8,1,2
	ps_merge11 9,3,4
	ps_merge11 10,5,6
	ps_merge00 1,1,2
	ps_merge00 3,3,4
	ps_merge00 5,5,6
	store 8,16,7
	store 9,24,7
	store 10,32,7
	store 1,16,3
	store 3,24,3
	store 5,32,3
	addic. 4,4,-2
	addi 3,3,112
	bgt .Lpair
	blr
	.size ag_light_vertices,.-ag_light_vertices

	/* Texture coordinates from the normals, as mirrors and metal have:
	 * r3 vertices, r4 how many (not 0), r5 two directions of 3 floats. */
	.globl ag_mirror_vertices
	.type ag_mirror_vertices,@function
ag_mirror_vertices:
	load 1,0,5			/* x0, y0 */
	load 2,8,5			/* z0, x1 */
	load 3,16,5			/* y1, z1 */
	lis 8,.Lhalves@ha
	addi 8,8,.Lhalves@l
	load 7,0,8
	mtctr 4
	ps_merge 4,1,2,560		/* x0, x1 */
	ps_merge 5,1,3,592		/* y0, y1 */
	ps_merge 6,2,3,560		/* z0, z1 */
	load 0,16,3
1:	load 1,24,3,1
	ps 2,4,0,0,12			/* ps_muls0 */
	ps 2,5,0,2,15			/* ps_madds1 */
	load 0,16+56,3			/* the next one; unused behind the last */
	ps 2,6,1,2,14			/* ps_madds0 */
	ps_madd 2,2,7,7			/* (v + 1) * 512 */
	store 2,44,3
	addi 3,3,56
	bdnz 1b
	blr
	.size ag_mirror_vertices,.-ag_mirror_vertices

	/* Lights that stand somewhere, as in both Zelda games, and directional
	 * ones between them. r3 up to 32 vertices with normals one long and the
	 * ambient color, r4 how many (not 0), r5 lights, r6 how many, r7 where
	 * the vertices came from, r8 bytes of each there, r9 model matrix.
	 * Everything is kept as pairs of two vertices on the stack meanwhile:
	 * the normal, red, green, blue and the position in front of the eye. */
	.set ROW,72
	.set FRAME,16*ROW+112
	.macro clamp v,t			/* 1 at most; f7 is 1 */
	ps \t,7,0,\v,20
	ps \v,\t,\v,7,23
	.endm
	.macro both v,t			/* and -1 at least */
	clamp \v,\t
	ps \t,7,0,\v,21			/* ps_add */
	ps \v,\t,\v,8,23
	.endm
	.globl ag_point_vertices
	.type ag_point_vertices,@function
ag_point_vertices:
	stwu 1,-FRAME(1)
	.irp i,14,15,16,17,18
	stfd \i,16*ROW+32+16*(\i-14)(1)
	store \i,16*ROW+40+16*(\i-14),1
	.endr
	load 5,0,9			/* x and y of each row, then z */
	load 6,16,9
	load 7,32,9
	load 8,48,9
	load 9,8,9
	load 10,24,9
	load 11,40,9
	load 12,56,9
	mr 9,3
	mr 0,4
	addi 10,1,16
.Lgather:
	mr 11,9
	mr 12,7
	cmpwi 4,1
	beq 1f
	addi 11,9,56
	add 12,7,8
1:	load 0,0,7,0,7			/* 16-bit numbers */
	load 1,0,12,0,7
	load 2,4,7,1,7
	load 3,4,12,1,7
	ps_merge00 4,0,1
	ps_merge11 1,0,1
	ps_merge00 2,2,3
	ps_merge00 0,8,8
	ps_merge11 3,8,8
	ps_merge00 13,12,12
	ps 0,4,5,0,14
	ps 3,4,5,3,15
	ps 13,4,9,13,14
	ps 0,1,6,0,14
	ps 3,1,6,3,15
	ps 13,1,10,13,14
	ps 0,2,7,0,14
	ps 3,2,7,3,15
	ps 13,2,11,13,14
	store 0,48,10
	store 3,56,10
	store 13,64,10
	.irp i,16,24,32
	load 0,\i,9
	load 1,\i,11
	ps_merge00 2,0,1
	ps_merge11 3,0,1
	store 2,\i-16+(\i-16),10
	store 3,\i-8+(\i-16),10
	.endr
	addic. 4,4,-2
	add 7,12,8
	addi 9,9,112
	addi 10,10,ROW
	bgt .Lgather

	lis 11,.Lpoint@ha
	addi 11,11,.Lpoint@l
	lis 12,.Lnumbers@ha
	addi 12,12,.Lnumbers@l
	mr 4,0
	addi 0,4,1
	srwi 0,0,1			/* pairs */
	load 7,0,11			/* 1 */
	load 8,8,11			/* -1 */
	load 10,16,11			/* 0.5, 4 */
	load 9,16,12			/* 1e-30 */
	ps 11,7,0,7,20			/* 0 */
	cmpwi 6,0
	ble .Lscatter
.Llight:
	lwz 12,36(5)
	mtctr 0
	addi 10,1,16
	slwi. 12,12,1			/* 0 and -0 */
	load 4,0,5			/* red, green */
	beq .Lway
	load 1,24,5
	load 3,32,5,1
	lfs 5,8(5)
	lfs 6,40(5)
	lfs 12,24(11)
	lfs 13,44(5)
	lfs 14,28(11)
	fmuls 6,6,12
	fmuls 13,13,14
	ps_merge11 2,1,1
	ps_merge00 1,1,1
	ps_merge00 3,3,3
	ps_merge00 5,5,6		/* blue, falling by distance */
	ps_merge00 6,13,13		/* by its square */
2:	load 12,48,10
	load 13,56,10
	load 14,64,10
	ps 12,1,0,12,20
	ps 13,2,0,13,20
	ps 14,3,0,14,20
	ps_madd 15,12,12,9		/* x^2 + y^2 + 2 z^2 */
	ps 17,14,0,14,21
	ps_madd 15,13,13,15
	ps_madd 15,17,14,15
	ps 16,0,0,15,26			/* 1/root, and a step on it */
	ps_mul 17,16,16
	ps 18,16,10,0,12
	ps 17,17,15,7,30
	ps_madd 16,18,17,16
	ps_mul 15,15,16			/* distance */
	ps 16,16,10,0,13
	ps_mul 12,12,16
	ps_mul 13,13,16
	ps_mul 14,14,16
	both 12,17
	both 13,18
	both 14,17
	load 0,0,10
	load 17,8,10
	load 18,16,10
	ps_mul 0,0,12
	ps_mul 16,15,15
	ps_madd 0,17,13,0
	ps 16,16,6,7,14
	ps_madd 0,18,14,0
	ps 16,15,5,16,15		/* 1 + fall */
	clamp 0,17
	ps 0,0,0,11,23			/* not below 0 */
	ps 0,0,0,16,18			/* ps_div */
	load 12,24,10
	load 13,32,10
	load 14,40,10
	ps 12,0,4,12,14
	ps 13,0,4,13,15
	ps 14,0,5,14,14
	store 12,24,10
	store 13,32,10
	store 14,40,10
	addi 10,10,ROW
	bdnz 2b
	b .Lnext
.Lway:
	load 5,8,5			/* blue, x */
	load 6,16,5			/* y, z */
3:	load 1,0,10
	load 2,8,10
	load 3,16,10
	ps 0,1,5,0,13
	load 12,24,10
	ps 0,2,6,0,14
	load 13,32,10
	ps 0,3,6,0,15
	load 14,40,10
	ps 0,0,0,11,23
	ps 12,0,4,12,14
	ps 13,0,4,13,15
	ps 14,0,5,14,14
	store 12,24,10
	store 13,32,10
	store 14,40,10
	addi 10,10,ROW
	bdnz 3b
.Lnext:
	addic. 6,6,-1
	addi 5,5,48
	bne .Llight

.Lscatter:
	addi 10,1,16
4:	mr 11,3
	cmpwi 4,1
	beq 5f
	addi 11,3,56
5:	load 1,24,10
	load 2,32,10
	load 3,40,10
	clamp 1,4
	clamp 2,5
	clamp 3,6
	ps_merge11 4,1,2
	ps_merge11 5,3,3
	ps_merge00 1,1,2
	store 4,28,11
	store 5,36,11,1
	store 1,28,3
	store 3,36,3,1
	addic. 4,4,-2
	addi 3,3,112
	addi 10,10,ROW
	bgt 4b
	.irp i,14,15,16,17,18
	load \i,16*ROW+40+16*(\i-14),1
	lfd \i,16*ROW+32+16*(\i-14)(1)
	.endr
	addi 1,1,FRAME
	blr
	.size ag_point_vertices,.-ag_point_vertices
#endif
