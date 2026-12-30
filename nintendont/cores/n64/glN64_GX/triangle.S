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
#endif
