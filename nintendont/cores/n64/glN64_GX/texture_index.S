/* glN64_GX texture cache search, based on Textures.cpp (Orkin, sepp256).
 * GPL-2.0-or-later. One-based indices follow the eviction list within a
 * single bucket. Match all key fields to disambiguate CRC collisions. */
#ifndef AFTERGLOW_PORTABLE
	.text
	.macro tile_word cached,tile
	lwz 0,\cached(11)
	lwz 12,\tile(8)
	cmpw 0,12
	bne .Lnext_tile
	.endm

	.macro tile_flags mirror,clamp,tile
	lwz 12,\tile(8)
	lwz 0,\mirror(11)
	clrlwi 12,12,31
	cmpw 0,12
	bne .Lnext_tile
	lwz 12,\tile(8)
	lwz 0,\clamp(11)
	rlwinm 12,12,31,31,31
	cmpw 0,12
	bne .Lnext_tile
	.endm

	/* r3 slots, r4 head, r5 crc, r6 width, r7 height.
	 * Tile: r8 descriptor, r9 clamp width, r10 clamp height.
	 * Background: r8 format, r9 size. */
	.macro search kind
	.globl ag_texture_\kind
	.type ag_texture_\kind,@function
ag_texture_\kind:
	cmpwi 4,0
	addi 3,3,-176
	beq .Lmiss_\kind
.Lslot_\kind:
	mulli 11,4,176
	add 11,11,3
	lwz 0,60(11)
	lhz 4,38(11)
	cmpw 0,5
	bne .Lnext_\kind
	lwz 0,116(11)
	lwz 12,120(11)
	cmpw 0,6
	bne .Lnext_\kind
	cmpw 12,7
	bne .Lnext_\kind
	.ifc \kind,tile
	lwz 0,124(11)
	lwz 12,128(11)
	cmpw 0,9
	bne .Lnext_tile
	cmpw 12,10
	bne .Lnext_tile
	tile_word 72,36
	tile_word 76,32
	tile_word 104,0
	tile_word 100,4
	tile_flags 88,80,20
	tile_flags 92,84,24
	.else
	lwz 0,104(11)
	lwz 12,100(11)
	cmpw 0,8
	bne .Lnext_background
	cmpw 12,9
	bne .Lnext_background
	.endif
	mr 3,11
	blr
.Lnext_\kind:
	cmpwi 4,0
	bne .Lslot_\kind
.Lmiss_\kind:
	li 3,0
	blr
	.size ag_texture_\kind,.-ag_texture_\kind
	.endm

	search tile
	search background
#endif
