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

	/* The 176-byte slot is addressed either directly or by the one-based
	 * position in its hash chain. This layout is checked in Textures.cpp. */
	.set next,38
	.set prev,50
	.set key,60
	.set lower,160
	.set higher,164
	.macro slot_index index,ptr
	subf \index,3,\ptr
	srwi \index,\index,4
	/* Divide by 11 modulo 65536 (11 * -29789 == 1 mod 65536).
	 * Only low halfwords are stored, and the slot count fits in 16 bits. */
	mulli \index,\index,-29789
	addi \index,\index,1
	.endm
	.macro hash offset,crc
	srwi \offset,\crc,10
	xor \offset,\offset,\crc
	rlwinm \offset,\offset,1,21,30
	.endm

	.globl ag_texture_init
	.type ag_texture_init,@function
ag_texture_init:
	li 0,0
	li 6,32
	mtctr 6
1:	.irp off,0,4,8,12,16,20,24,28,32,36,40,44,48,52,56,60
	stw 0,\off(4)
	.endr
	addi 4,4,64
	bdnz 1b
	stw 0,lower(3)
	addi 5,5,-1
	srwi. 6,5,2
	beq 3f
	mtctr 6
2:	addi 7,3,176
	addi 8,3,352
	addi 9,3,528
	stw 3,336(3)
	stw 7,512(3)
	stw 8,688(3)
	stw 9,864(3)
	addi 3,3,704
	bdnz 2b
3:	andi. 5,5,3
	beqlr
	mtctr 5
4:	stw 3,336(3)
	addi 3,3,176
	bdnz 4b
	blr
	.size ag_texture_init,.-ag_texture_init

	.globl ag_texture_add
	.type ag_texture_add,@function
ag_texture_add:
	lwz 7,0(6)
	lwz 8,4(5)
	lwz 9,lower(7)
	lwz 10,24(5)
	lhz 11,0(4)
	stw 9,0(6)
	li 0,0
	slot_index 12,7
	cmpwi 8,0
	cmpwi 1,11,0
	/* Zero the full reused slot, except lower which is assigned below. */
	.set byteoff,0
	.rept 40
	stw 0,byteoff(7)
	.set byteoff,byteoff+4
	.endr
	stw 8,lower(7)
	stw 0,higher(7)
	stw 0,168(7)
	stw 0,172(7)
	beq 1f
	stw 7,higher(8)
	b 2f
1:	stw 7,0(5)
2:	stw 7,4(5)
	addi 10,10,1
	stw 10,24(5)
	sth 11,next(7)
	sth 12,0(4)
	beq 1,3f
	mulli 11,11,176
	add 11,3,11
	sth 12,prev-176(11)
3:	mr 3,7
	blr
	.size ag_texture_add,.-ag_texture_add

	/* Unlink r5 from a bucket. r7 and r8 contain previous/next indices.
	 * r9 is the current node's one-based index, r10 the head byte offset. */
	.macro unlink
	cmpwi 1,8,0
	mulli 11,7,176
	add 11,11,3
	lhz 9,next-176(11)
	sth 8,next-176(11)
	beq 1,1f
	mulli 11,8,176
	add 11,11,3
	sth 7,prev-176(11)
1:
	.endm
	.macro link
	lhzx 11,4,10
	li 0,0
	cmpwi 11,0
	sthx 9,4,10
	sth 11,next(5)
	sth 0,prev(5)
	beq 2f
	mulli 11,11,176
	add 11,11,3
	sth 9,prev-176(11)
2:
	.endm

	.globl ag_texture_rekey
	.type ag_texture_rekey,@function
ag_texture_rekey:
	lwz 12,key(5)
	lhz 7,prev(5)
	lhz 8,next(5)
	stw 6,key(5)
	cmpwi 7,0
	hash 10,6
	bne 3f
	hash 12,12
	cmpw 12,10
	beqlr
	lhzx 9,4,12
	sthx 8,4,12
	cmpwi 8,0
	beq 4f
	mulli 11,8,176
	add 11,11,3
	sth 7,prev-176(11)
	b 4f
3:	unlink
4:	link
	blr
	.size ag_texture_rekey,.-ag_texture_rekey

	.globl ag_texture_promote
	.type ag_texture_promote,@function
ag_texture_promote:
	lhz 7,prev(5)
	lhz 8,next(5)
	lwz 12,key(5)
	hash 10,12
	unlink
	link
3:	lwz 7,higher(5)
	lwz 8,lower(5)
	lwz 9,4(6)
	li 0,0
	cmpwi 8,0
	stw 8,lower(7)
	beq 4f
	stw 7,higher(8)
	b 5f
4:	stw 7,0(6)
5:	stw 0,higher(5)
	stw 9,lower(5)
	stw 5,higher(9)
	stw 5,4(6)
	blr
	.size ag_texture_promote,.-ag_texture_promote
#endif
