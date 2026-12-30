/* SPDX-License-Identifier: GPL-2.0-or-later
 * Game Boy monochrome colorization. r3 AgGbPalette, r4 packed shades,
 * r5 flags: sprite, palette already learned, bypass, unchanged mapping.
 * All channel arithmetic uses single precision like the VBA-M fallback.
 */
	.text
	.balign 4
	.globl ag_gb_palette
	.type ag_gb_palette,@function
ag_gb_palette:
	lwz 6,0(3)
	andi. 11,4,3
	stb 11,0(6)
	.irp i,1,2,3
	rlwinm 11,4,(32-2*\i),30,31
	stb 11,\i(6)
	.endr
	andi. 11,5,4
	bnelr
	stwu 1,-128(1)
	stmw 14,48(1)
	lwz 7,4(3)
	lwz 8,8(3)
	lwz 9,24(3)
	lwz 19,28(3)
	lwz 20,32(3)
	lwz 21,36(3)
	andi. 14,5,1
	subfic 15,14,3
	li 16,-1
	andi. 11,5,8
	bne .Lfactor
	/* Walk backwards. VBA's nested search leaves the duplicate
	 * found at the last matching starting position. Record each
	 * shade's index in a four-byte inverse lookup on the stack. */
	li 17,3
	li 18,0
	addi 10,1,8
	li 12,-1
	stw 12,8(1)
.Lrank:
	lbzx 11,6,17
	stbx 17,10,11
	li 12,1
	slw 12,12,11
	and. 0,18,12
	bne .Lduplicate
	or 18,18,12
	addi 17,17,-1
	cmpw 17,14
	bge .Lrank
	lwz 11,12(3)
	li 12,1
	stb 12,0(11)
	li 17,3
	li 18,0
1:
	lbzx 11,10,17
	cmpwi 11,255
	beq 2f
	stbx 11,7,18
	stbx 17,8,18
	addi 18,18,1
2:
	addic. 17,17,-1
	bge 1b
	b .Lremember
.Lduplicate:
	mr 16,11
	andi. 12,5,2
	bne .Lfactor
	/* Before the first complete palette, infer direction from
	 * the two endpoints. Transparent sprite index zero is excluded. */
	lbzx 11,6,14
	lbz 12,3(6)
	cmpw 11,12
	mr 17,14
	li 18,1
	bgt 1f
	li 17,3
	li 18,-1
1:
	li 10,0
1:
	lbzx 11,6,17
	stbx 17,7,10
	stbx 11,8,10
	add 17,17,18
	addi 10,10,1
	cmpw 10,15
	ble 1b
.Lremember:
	lbzx 11,8,15
	lbz 12,0(8)
	subfic 11,11,3
	subfic 12,12,3
	slwi 11,11,2
	slwi 12,12,2
	lfsx 2,9,11
	lfsx 3,9,12
	lwz 11,16(3)
	lwz 12,20(3)
	stfs 2,0(11)
	stfs 3,0(12)
.Lfactor:
	lfs 0,0(21)
	lfs 1,12(9)
	fmr 4,0
	cmpwi 16,0
	beq .Lwhiten
	lbzx 11,7,15
	lbzx 11,6,11
	subfic 11,11,3
	slwi 11,11,2
	lfsx 2,9,11
	lwz 11,16(3)
	lfs 3,0(11)
	fcmpu 0,2,1
	bne .Ldivide
	fcmpu 0,3,1
	bne .Ldivide
	lbz 11,0(7)
	lbzx 11,6,11
	subfic 11,11,3
	slwi 11,11,2
	lfsx 2,9,11
	lwz 11,20(3)
	lfs 3,0(11)
.Ldivide:
	fdivs 5,2,3
	b .Lcolors
.Lwhiten:
	fmr 2,0
	fmr 3,0
	fmr 5,0
	mr 17,14
	li 18,12
1:
	lbzx 11,6,17
	subfic 11,11,3
	slwi 11,11,2
	lfsx 6,9,11
	lfsx 7,9,18
	fsubs 6,6,7
	fsubs 7,1,7
	fadds 2,2,6
	fadds 3,3,7
	addi 18,18,-4
	addi 17,17,1
	cmpwi 17,4
	blt 1b
	cmpwi 14,0
	lfs 6,4(9)
	beq 1f
	lfs 6,128(21)
1:
	fadds 3,3,6
	fdivs 4,2,3
	fcmpu 0,4,0
	beq .Lcolors
	fsubs 10,1,4
	lfs 11,124(21)
	fmuls 11,11,4
	fmr 5,1
.Lcolors:
	/* Each background shade is shared with the window. Reuse its
	 * factor for the second bank instead of dividing twice. */
	li 17,0
.Lshade:
	lbzx 11,8,17
	subfic 11,11,3
	slwi 11,11,2
	lfsx 6,9,11
	add 12,17,14
	slwi 12,12,2
	lfsx 7,9,12
	fmuls 6,6,5
	fdivs 6,6,7
	lbzx 18,7,17
	slwi 18,18,1
	slwi 25,17,1
	mr 26,14
.Lchannel:
	lhzx 22,19,25
	fcmpu 0,6,1
	beq .Lwhite_rgb
	/* The original post-clamp "bonus" adds (31-30)/2, i.e. zero. */
	.macro unpack_rgb
	rlwinm 11,22,2,25,29
	rlwinm 12,22,29,25,29
	rlwinm 0,22,24,25,29
	lfsx 7,21,11
	lfsx 8,21,12
	lfsx 9,21,0
	.endm
	.macro pack_rgb
	fctiwz 7,7
	fctiwz 8,8
	fctiwz 9,9
	stfd 7,16(1)
	stfd 8,24(1)
	stfd 9,32(1)
	lwz 22,20(1)
	lwz 23,28(1)
	lwz 24,36(1)
	.irp c,22,23,24
	cmpwi \c,31
	ble 1f
	li \c,31
1:
	.endr
	slwi 23,23,5
	slwi 24,24,10
	or 22,22,23
	or 22,22,24
	.endm
	unpack_rgb
	fmuls 7,7,6
	fmuls 8,8,6
	fmuls 9,9,6
	pack_rgb
.Lwhite_rgb:
	fcmpu 0,4,0
	beq .Lstore
	unpack_rgb
	fmadds 7,7,10,11
	fmadds 8,8,10,11
	fmadds 9,9,10,11
	pack_rgb
.Lstore:
	sthx 22,20,18
	cmpwi 26,0
	bne 1f
	addi 18,18,8
	addi 25,25,8
	li 26,1
	b .Lchannel
1:
	addi 17,17,1
	cmpw 17,15
	ble .Lshade
	cmpwi 14,0
	beq 1f
	li 11,0
	sth 11,0(20)
1:
	lmw 14,48(1)
	addi 1,1,128
	blr
	.size ag_gb_palette,.-ag_gb_palette
