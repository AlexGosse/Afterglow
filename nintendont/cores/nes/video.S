/* FCE Ultra ppu.cpp and pputile.inc, GPL v2 or later.
 * Broadway, 32-bit big-endian EABI. */
#if defined(__powerpc__) && (defined(HW_RVL) || defined(GEKKO)) && !defined(AFTERGLOW_PORTABLE)
	/* Compare every run, including partial lines and restores. Use direct
	   lookup on a change so raster effects never rebuild on every line. */
	.section .bss.nes_palette_pairs,"aw",@nobits
	.balign 32
.Lpalcache:
	.skip 532
	.section .text.nes_palette_pairs,"ax",@progbits
	.balign 4
	.globl nes_palette_pairs
	.type nes_palette_pairs,@function
nes_palette_pairs:
	lis 4,.Lpalcache@ha
	addi 4,4,.Lpalcache@l
	.irp i,0,4,8,12
	lwz 5,\i(3)
	lwz 6,\i(4)
	cmpw 5,6
	bne .Lchanged
	.endr
	lwz 5,528(4)
	cmpwi 5,0
	beq .Lrebuild
	addi 3,4,16
	blr
.Lchanged:
	.irp i,0,4,8,12
	lwz 5,\i(3)
	stw 5,\i(4)
	.endr
	li 5,0
	stw 5,528(4)
	/* PALRAM is word aligned. Bit zero identifies a direct lookup. */
	addi 3,3,1
	blr
.Lrebuild:
	stwu 1,-16(1)
	stw 14,8(1)
	li 5,1
	stw 5,528(4)
	/* Pixel order is low nibble first. Prepare eight even/odd pairs
	   with holes for the second pixel, then fill one row per high nibble. */
	.irp r,5,6,7,8,9,10,11,12
	lbz \r,(\r-5)*2(3)
	lbz 0,(\r-5)*2+1(3)
	slwi \r,\r,24
	rlwimi \r,0,8,16,23
	.endr
	li 0,16
	mtctr 0
	addi 3,3,-1
.Lpairrow:
	lbzu 14,1(3)
	rlwimi 14,14,16,8,15
	.irp r,5,6,7,8,9,10,11,12
	or 0,\r,14
	stw 0,(\r-5)*4+16(4)
	.endr
	addi 4,4,32
	bdnz .Lpairrow
	addi 3,4,16-512
	lwz 14,8(1)
	addi 1,1,16
	blr
	.size nes_palette_pairs,.-nes_palette_pairs

	.macro background name,extended
	.section .text.\name,"ax",@progbits
	.balign 4
	.globl \name
	.type \name,@function
/* r3 output, r4 NesBackground, r5 first tile, r6 count (1..34).
 * Extended MMC5: r7 ExRAM, r8 CHR base, r9 4 KiB bank mask.
 * Split MMC5: r7 ExRAM, r8 selected CHR page, r9 wrapped tile row.
 * VRC5: r7 QT RAM, r8 CHR base, r9 128 KiB packing, r10 QT page shift. */
\name:
	stwu 1,-64(1)
	.irp r,21,22,23,24,25,26,27,28,29,30,31
	stw \r,(\r-20)*4(1)
	.endr
	mtctr 6
	lwz 21,0(4)
	lwz 22,4(4)
	lwz 23,8(4)
	lwz 12,12(4)
	.if \extended
	stw 20,48(1)
	mr 20,7
	.if \extended == 3
	stw 19,52(1)
	stw 18,56(1)
	stw 17,60(1)
	mr 19,8
	mr 18,9
	mr 17,10
	lwz 26,20(4)
	.else
	mr 26,8
	mr 25,9
	.endif
	.else
	lwz 26,20(4)
	.endif
	lwz 6,24(4)
	lwz 7,28(4)
	lwz 8,32(4)
	lwz 9,36(4)
	andi. 0,9,1
	cmpwi 1,0,0
	clrrwi 9,9,1
	lwz 28,40(4)
	lwz 27,44(4)
	.if \extended == 2
	clrlwi 27,27,29
	add 26,26,27
	rlwinm 10,25,1,26,28
	addi 10,10,0x3c0
	slwi 27,25,5
	rlwinm 25,25,1,29,29
	.elseif \extended == 1
	clrlwi 27,27,20
	add 26,26,27
	.else
	rlwinm 25,12,28,29,29
	.endif
	slwi 0,28,2
	add 8,8,0
	addi 28,28,26
	/* ppulut3 spans at most two adjacent tiles. Palette selectors can
	   change once, so selectors 0,1,0 cannot match the first output. */
	li 24,0x40
	.if \extended != 2
	/* Only the split plane needs X after the first two pipeline fetches.
	   Preserve the prefix check in CR5 across tile and nametable steps. */
	cmpwi 5,5,2
	.endif
	b .Lname\@
	.if \extended != 2
.Lprefix\@:
	addi 5,5,1
	cmpwi 5,5,2
	b .Lfetch\@
	.endif
.Lwrap\@:
	addi 12,12,-32
	xori 12,12,0x400
.Lname\@:
	.if \extended != 2
	/* Resolve nametable and attribute rows only when crossing the edge. */
	lwz 10,16(4)
	rlwinm 29,12,24,28,29
	rlwinm 30,12,0,22,26
	lwzx 10,10,29
	.if \extended == 3
	/* Mirror the QT row horizontally or vertically at each crossing. */
	srw 27,12,17
	rlwinm 27,27,10,21,21
	add 27,27,30
	add 27,27,20
	.endif
	.if \extended == 1
	add 11,20,30
	.else
	rlwinm 31,12,28,26,28
	addi 31,31,0x3c0
	add 11,10,31
	.endif
	add 10,10,30
	.endif
.Ltile\@:
	.if \extended == 2
	cmpwi 5,2
	blt .Lfetch\@
	.else
	blt 5,.Lprefix\@
	.endif
	rlwnm 29,21,28,22,29
	rlwnm 30,22,28,22,29
	slwi 31,23,5
	lwzx 31,8,31
	lwzx 29,6,29
	lwzx 30,7,30
	or 29,29,31
	or 29,29,30
	cmpw 24,29
	bne .Lexpand\@
	lwz 30,-8(3)
	lwz 31,-4(3)
	stw 30,0(3)
	stw 31,4(3)
	b .Lnext\@
.Lexpand\@:
	mr 24,29
	beq 1,.Lpaired\@
	.irp off,0,4
	rlwinm 29,24,(32-\off*4)%32,28,31
	rlwinm 30,24,28-\off*4,28,31
	rlwinm 31,24,24-\off*4,28,31
	rlwinm 0,24,20-\off*4,28,31
	lbzx 29,9,29
	lbzx 30,9,30
	lbzx 31,9,31
	lbzx 0,9,0
	stb 29,\off(3)
	stb 30,\off+1(3)
	stb 31,\off+2(3)
	stb 0,\off+3(3)
	.endr
.Lnext\@:
	addi 3,3,8
.Lfetch\@:
	.if \extended == 2
	/* Split plane uses screen X, even for the two prefetched columns.
	   Keep the upstream bitwise OR with the wrapped ExRAM row. */
	or 29,27,5
	srwi 30,5,2
	lbzx 29,20,29
	add 30,10,30
	clrlwi 30,30,22
	lbzx 30,20,30
	rlwimi 25,5,0,30,30
	slwi 29,29,4
	srw 30,30,25
	srwi 23,23,2
	add 31,26,29
	rlwimi 23,30,2,28,29
	.else
	clrlwi 29,12,27
	.if \extended == 1
	/* ExRAM holds palette bits 7:6 and the 4 KiB CHR bank in bits 5:0. */
	lbzx 30,11,29
	lbzx 29,10,29
	srwi 23,23,2
	and 31,30,25
	rlwimi 23,30,28,28,29
	slwi 29,29,4
	rlwimi 29,31,12,14,19
	add 31,26,29
	.else
	rlwinm 30,12,30,29,31
	.if \extended == 3
	lbzx 0,27,29
	.endif
	lbzx 29,10,29
	lbzx 30,11,30
	rlwimi 25,12,0,30,30
	slwi 29,29,4
	srw 30,30,25
	.if \extended == 3
	rlwimi 29,0,12,14,19
	rlwimi 29,12,20,29,31
	.else
	add 29,29,27
	.endif
	srwi 23,23,2
	rlwimi 23,30,2,28,29
	.if \extended == 3
	andi. 31,0,64
	bne .Lkanji\@
	.endif
	rlwinm 31,29,24,27,29
	lwzx 31,26,31
	add 31,31,29
	.endif
	.endif
	lbz 29,0(31)
	lbz 30,8(31)
.Lplanes\@:
	slwi 21,21,8
	slwi 22,22,8
	.if \extended == 2
	addi 5,5,1
	.endif
	addi 12,12,1
	or 21,21,29
	or 22,22,30
	andi. 0,12,31
	/* Continue while both the run and this nametable have tiles left. */
	bdnzf 2,.Ltile\@
	bne .Ldone\@
	mfctr 0
	cmpwi 0,0
	bne .Lwrap\@
	addi 12,12,-32
	xori 12,12,0x400
.Ldone\@:
	stw 21,0(4)
	stw 22,4(4)
	stw 23,8(4)
	stw 12,12(4)
	.if \extended
	lwz 20,48(1)
	.if \extended == 3
	lwz 19,52(1)
	lwz 18,56(1)
	lwz 17,60(1)
	.endif
	.endif
	.irp r,21,22,23,24,25,26,27,28,29,30,31
	lwz \r,(\r-20)*4(1)
	.endr
	addi 1,1,64
	blr
.Lpaired\@:
	rlwinm 29,24,1,23,30
	rlwinm 30,24,25,23,30
	rlwinm 31,24,17,23,30
	rlwinm 0,24,9,23,30
	lhzx 29,9,29
	lhzx 30,9,30
	lhzx 31,9,31
	lhzx 0,9,0
	sth 29,0(3)
	sth 30,2(3)
	sth 31,4(3)
	sth 0,6(3)
	b .Lnext\@
	.if \extended == 3
.Lkanji\@:
	/* The compact ROM packs two characters in each 16-byte block.
	   QT bit 7 supplies the entire high plane, even on the last row. */
	cmpwi 18,0
	extsb 30,0
	srawi 30,30,31
	clrlwi 30,30,24
	beq .Lfullrom\@
	rlwinm 31,29,31,15,27
	rlwimi 31,29,1,28,30
	rlwimi 29,29,28,31,31
	rlwimi 29,31,0,0,30
.Lfullrom\@:
	lbzx 29,19,29
	b .Lplanes\@
	.endif
	.size \name,.-\name
	.endm
	background nes_background,0
	background nes_mmc5_extended,1
	background nes_mmc5_split,2
	background nes_vrc5_background,3

/* Mapper callbacks may rebind nametables or CHR pages at every fetch.
 * Keep the selected pointer through its callback, reread it next tile,
 * and never reuse palette bytes from before a hook. r7 = &PPU_hook,
 * r8 = &XOffset. The recursion guard remains around this run in C++. */
	.section .text.nes_background_hooked,"ax",@progbits
	.balign 4
	.globl nes_background_hooked
	.type nes_background_hooked,@function
nes_background_hooked:
	mflr 0
	stwu 1,-80(1)
	stw 0,84(1)
	stmw 14,8(1)
	mr 14,3
	mr 15,7
	lwz 16,12(4)
	mr 17,6
	mr 18,5
	mr 19,4
	mr 20,8
	lwz 21,0(4)
	lwz 22,4(4)
	lwz 23,8(4)
	lwz 24,24(4)
	lwz 25,28(4)
	lwz 26,32(4)
	lwz 27,44(4)
	lwz 28,36(4)
	lwz 31,20(4)
.Lmapped_tile:
	cmpwi 18,2
	blt .Lmapped_fetch
	lbz 8,0(20)
	slwi 9,23,5
	rlwimi 9,8,2,27,29
	addi 8,8,26
	rlwnm 10,21,8,22,29
	rlwnm 11,22,8,22,29
	lwzx 9,26,9
	lwzx 10,24,10
	lwzx 11,25,11
	or 9,9,10
	or 9,9,11
	rotlwi 10,9,4
	cmpw 10,9
	bne .Lmapped_pixels
	clrlwi 9,9,28
	lbzx 9,28,9
	rlwimi 9,9,8,16,23
	rlwimi 9,9,16,0,15
	stw 9,0(14)
	stw 9,4(14)
	b .Lmapped_advance
.Lmapped_pixels:
	.irp off,0,4
	rlwinm 6,9,(32-\off*4)%32,28,31
	rlwinm 7,9,28-\off*4,28,31
	rlwinm 8,9,24-\off*4,28,31
	rlwinm 10,9,20-\off*4,28,31
	lbzx 6,28,6
	lbzx 7,28,7
	lbzx 8,28,8
	lbzx 10,28,10
	stb 6,\off(14)
	stb 7,\off+1(14)
	stb 8,\off+2(14)
	stb 10,\off+3(14)
	.endr
.Lmapped_advance:
	addi 14,14,8
.Lmapped_fetch:
	lwz 12,0(15)
	lwz 30,16(19)
	rlwinm 6,16,24,28,29
	clrlwi 7,16,22
	mtctr 12
	lwzx 30,30,6
	clrlwi 3,16,20
	lbzx 29,30,7
	ori 3,3,0x2000
	slwi 29,29,4
	add 29,29,27
	bctrl
	/* Attributes use the prior nametable. Resolve the CHR page only
	 * after the nametable event and before the pattern event. */
	lwz 12,0(15)
	rlwinm 6,16,28,26,28
	rlwimi 6,16,30,29,31
	rlwinm 7,16,28,29,29
	add 6,30,6
	mtctr 12
	rlwimi 7,16,0,30,30
	lbz 6,0x3c0(6)
	rlwinm 8,29,24,27,29
	lwzx 30,31,8
	srw 6,6,7
	srwi 23,23,2
	add 30,30,29
	rlwimi 23,6,2,28,29
	mr 3,29
	bctrl
	lwz 12,0(15)
	lbz 6,0(30)
	lbz 7,8(30)
	addi 16,16,1
	mtctr 12
	andi. 0,16,31
	slwi 21,21,8
	slwi 22,22,8
	bne 1f
	addi 16,16,-32
	xori 16,16,0x400
1:	or 21,21,6
	or 22,22,7
	clrlwi 3,16,20
	ori 3,3,0x2000
	bctrl
	addic. 17,17,-1
	addi 18,18,1
	bne .Lmapped_tile
	stw 21,0(19)
	stw 22,4(19)
	stw 23,8(19)
	stw 16,12(19)
	mr 3,14
	lmw 14,8(1)
	lwz 0,84(1)
	addi 1,1,80
	mtlr 0
	blr
	.size nes_background_hooked,.-nes_background_hooked

/* RefreshSprites draws back to front. C++ retains sprite-zero hit
 * detection. Use the volatile CR0/CR1 bits as the
 * eight visibility flags so transparent pixels never issue a store. */
	.section .text.nes_expand_sprites,"ax",@progbits
	.balign 4
	.globl nes_expand_sprites
	.type nes_expand_sprites,@function
nes_expand_sprites:
	lis 10,0x8080
	ori 10,10,0x8080
	.set offset,0
	.rept 64
	stw 10,offset(3)
	.set offset,offset+4
	.endr
	mtctr 5
	/* Ignore blank rows before preparing the palette. */
.Lfirst:
	lhz 10,0(4)
	cmpwi 10,0
	bne .Lsetup
	addi 4,4,-4
	bdnz .Lfirst
	blr
.Lsetup:
	stwu 1,-48(1)
	lis 11,0x4040
	ori 11,11,0x4040
	addi 5,1,8
	mfctr 12
	cmpwi 12,1
	bne .Lpalette
	/* One visible row left: prepare only its selected four colours. */
	lbz 12,2(4)
	rlwinm 0,12,2,28,29
	lwzx 10,6,0
	rlwimi 0,12,31,27,27
	andi. 12,12,0x20
	and 10,10,9
	beq 1f
	or 10,10,11
1:	stwx 10,5,0
	b .Lsprite
.Lpalette:
	/* Cache the 16 foreground and 16 background colours for this line. */
	.irp i,0,4,8,12
	lwz 10,\i(6)
	and 10,10,9
	or 12,10,11
	stw 10,8+\i(1)
	stw 12,24+\i(1)
	.endr
.Lsprite:
	lbz 9,0(4)
	lbz 10,1(4)
	or. 11,9,10
	beq .Lskip
	lbz 6,2(4)
	lbz 12,3(4)
	slwi 9,9,2
	slwi 10,10,2
	lwzx 9,7,9
	lwzx 10,8,10
	slwi 11,11,24
	add 12,3,12
	rlwinm 0,6,2,28,29
	rlwimi 0,6,31,27,27
	or 10,10,9
	add 9,5,0
	andi. 6,6,0x40
	bne .Lflipped
	mtcrf 0xc0,11
	.irp i,0,1,2,3,4,5,6,7
	bf \i,1f
	rlwinm 6,10,(32-4*\i)%32,30,31
	lbzx 6,9,6
	stb 6,\i(12)
1:
	.endr
	b .Lskip
.Lflipped:
	mtcrf 0xc0,11
	.irp i,0,1,2,3,4,5,6,7
	bf \i,1f
	rlwinm 6,10,(32-4*\i)%32,30,31
	lbzx 6,9,6
	stb 6,7-\i(12)
1:
	.endr
.Lskip:
	addi 4,4,-4
	bdnz .Lsprite
	addi 1,1,48
	blr
	.size nes_expand_sprites,.-nes_expand_sprites

/* Evaluate 64 OAM entries for an uninstrumented scanline. Return the
 * number of matches, including the first beyond the output limit. */
	.macro fetch_oam name,unroll
	.section .text.\name,"ax",@progbits
	.balign 4
	.globl \name
	.type \name,@function
\name:
	.if \unroll == 8
	li 11,8
	mtctr 11
	.else
	/* After eight mapper-visible fetches, r9 is the number of
	 * remaining entries (1..56). No further callbacks are due. */
	mtctr 9
	addi 3,3,-4
	.endif
	li 10,0
	cmpwi 1,7,16
.Loam\@:
	.set .Lslot,0
	.rept \unroll
	.if \unroll == 1
	lbzu 11,4(3)
	subf 11,11,6
	cmplw 11,7
	bdnzf 0,.Loam\@
	bge .Loverflow\@
	addi 10,10,1
	.else
	lbz 11,.Lslot(3)
	subf 11,11,6
	cmplw 11,7
	bge 4f
	addi 10,10,1
	cmplw 10,9
	bgt .Loverflow\@
	.endif
	lwz 12,.Lslot(3)
	andi. 0,12,0x8000
	beq 1f
	subf 11,11,7
	addi 11,11,-1
1:	beq 1,2f
	/* 8x8: tile number at bits 4..11 plus the PPU pattern bank. */
	rlwimi 11,12,20,20,27
	or 11,11,8
	b 3f
2:	/* 8x16: row 8 starts 16 bytes later, tile bit zero selects bank. */
	andi. 0,11,8
	add 11,11,0
	rlwimi 11,12,20,20,26
	rlwimi 11,12,28,19,19
3:	rlwinm 0,11,24,27,29
	lwzx 0,5,0
	add 11,11,0
	lbz 0,0(11)
	lbz 11,8(11)
	rlwimi 12,0,24,0,7
	rlwimi 12,11,16,8,15
	stw 12,0(4)
	addi 4,4,4
4:
	.set .Lslot,.Lslot+4
	.endr
	.if \unroll == 1
	mfctr 11
	cmpwi 11,0
	bne .Loam\@
	.else
	addi 3,3,\unroll*4
	bdnz .Loam\@
	.endif
.Loverflow\@:
	mr 3,10
	blr
	.size \name,.-\name
	.endm
	fetch_oam nes_fetch_sprites,8
	fetch_oam nes_fetch_sprite_tail,1

/* Mapper-visible sprite evaluation. r3 OAM, r4 SPRBUF, r5 NesSpritePorts,
 * r6 latched height, r7 latched base. Return count and bit 8 on overflow
 * at the eight-sprite limit. Unused slots are clocked by FetchSpriteData. */
	.section .text.nes_fetch_hooked,"ax",@progbits
	.balign 4
	.globl nes_fetch_hooked
	.type nes_fetch_hooked,@function
nes_fetch_hooked:
	mflr 0
	stwu 1,-64(1)
	stw 0,68(1)
	stmw 19,12(1)
	slwi 19,6,1
	addi 19,19,-9        /* latched last pattern row, 7 or 23 */
	addi 29,3,-4
	mr 28,4
	mr 27,5
	mr 26,6
	mr 25,7
	li 24,64
	li 23,0
	lwz 30,0(27)
	lwz 31,4(27)
.Lhook_scan:
	mtctr 24
	lwz 6,0(31)
.Lhook_next:
	lbzu 22,4(29)
	subf 22,22,6
	cmplw 22,26
	bdnzf 0,.Lhook_next
	bge .Lhook_done
	mfctr 24
	lwz 8,16(27)
	lwz 9,0(29)
	lbz 8,0(8)
	andi. 10,22,8
	add 22,22,10
	andi. 8,8,32
	beq .Lhook_short
	andi. 0,9,0x8000
	beq 1f
	subf 22,22,19
1:	rlwimi 22,9,20,20,26
	rlwimi 22,9,28,19,19
	b .Lhook_pattern
.Lhook_short:
	andi. 0,9,0x8000
	beq 1f
	subf 22,22,19
1:	/* Addition preserves carry if a mapper changes height mid-line. */
	rlwinm 10,9,20,20,27
	add 22,22,10
	add 22,22,25
.Lhook_pattern:
	lwz 7,12(27)
	lwz 7,0(7)
	cmpwi 7,0
	lwz 5,20(27)
	beq 1f
	lwz 5,24(27)
1:	rlwinm 0,22,24,27,29
	lwzx 21,5,0
	add 21,21,22
	lbz 20,0(21)
	cmpwi 23,8
	bge .Lhook_store
	lwz 12,0(30)
	li 3,0x2000
	mtctr 12
	bctrl
	lwz 12,0(30)
	mr 3,22
	mtctr 12
	bctrl
.Lhook_store:
	/* Plane one uses the original pattern pointer, attributes are live. */
	lbz 8,8(21)
	lhz 9,2(29)
	addi 23,23,1
	rlwimi 9,20,24,0,7
	rlwimi 9,8,16,8,15
	stw 9,0(28)
	addi 28,28,4
	cmpwi 24,0
	beq .Lhook_done
	cmpwi 23,8
	bne .Lhook_scan
	/* Only the ninth match can cross the hardware limit. Read the live
	 * setting after the last hook, then just look for a matching Y. */
	lwz 7,8(27)
	lwz 7,0(7)
	cmpwi 7,64
	beq .Lhook_unlimited
	mtctr 24
	lwz 6,0(31)
1:	lbzu 22,4(29)
	subf 22,22,6
	cmplw 22,26
	bdnzf 0,1b
	bge .Lhook_done
	ori 23,23,0x100
	b .Lhook_done
.Lhook_unlimited:
	/* Reuse the uninstrumented tail when the current height still
	 * matches the latched height. */
	lwz 7,16(27)
	lbz 7,0(7)
	rlwinm 7,7,30,28,28
	addi 7,7,8
	cmpw 7,26
	bne .Lhook_scan
	lwz 5,12(27)
	lwz 5,0(5)
	cmpwi 5,0
	lwz 5,20(27)
	beq 1f
	lwz 5,24(27)
1:	addi 3,29,4
	mr 4,28
	lwz 6,0(31)
	mr 8,25
	mr 9,24
	bl nes_fetch_sprite_tail
	add 23,23,3
.Lhook_done:
	mr 3,23
	lmw 19,12(1)
	lwz 0,68(1)
	addi 1,1,64
	mtlr 0
	blr
	.size nes_fetch_hooked,.-nes_fetch_hooked

/* FCEUX A2007. r3 NesPpuPorts, r4 address captured before line update.
 * Use the live address for incrementing, even after a line update that
 * changed the scroll registers. Mapper and debugger reads stay in C++. */
	.section .text.nes_ppu_read,"ax",@progbits
	.balign 4
	.globl nes_ppu_read
	.type nes_ppu_read,@function
nes_ppu_read:
	mr 12,3
	lwz 5,20(12)
	lwz 6,24(12)
	lwz 7,28(12)
	cmplwi 4,0x3f00
	lwz 8,0(6)
	lbz 9,1(7)
	bge .Lread_palette
	lwz 10,16(12)
	lbz 3,0(5)
	cmplwi 4,0x2000
	stb 3,0(10)
	bge .Lread_name
	lwz 10,0(12)
	rlwinm 11,4,24,27,29
	lwzx 10,10,11
	lbzx 10,10,4
	b .Lfill
.Lread_palette:
	andi. 0,4,3
	clrlwi 11,4,27
	bne .Lread_main
	rlwinm. 11,4,30,30,31
	beq .Lread_main
	lwz 10,12(12)
	addi 11,11,-1
	b .Lread_colour
.Lread_main:
	lwz 10,8(12)
.Lread_colour:
	andi. 0,9,1
	lbzx 3,10,11
	beq .Lread_name
	andi. 3,3,0x30
.Lread_name:
	/* Palette accesses refill the buffer from 0x1000 bytes below;
	 * the mirrored nametable index already discards that bit. */
	lwz 10,4(12)
	rlwinm 11,4,24,28,29
	clrlwi 4,4,22
	lwzx 10,10,11
	lbzx 10,10,4
.Lfill:
	andi. 0,9,0x18
	stb 10,0(5)
	beq .Lread_linear
	lwz 10,40(12)
	lwz 10,0(10)
	cmpwi 10,240
	bge .Lread_linear
	andi. 0,8,0x7000
	cmpwi 0,0x7000
	beq .Lcoarse
	addi 8,8,0x1000
	stw 8,0(6)
	blr
.Lcoarse:
	xori 8,8,0x7000
	andi. 0,8,0x3e0
	cmpwi 0,0x3a0
	beq .Lrow29
	cmpwi 0,0x3e0
	bne .Lread32
	xori 8,8,0x3e0
	stw 8,0(6)
	blr
.Lrow29:
	xori 8,8,0xba0
	stw 8,0(6)
	blr
.Lread_linear:
	lbz 10,0(7)
	andi. 0,10,4
	bne .Lread32
	addi 8,8,1
	stw 8,0(6)
	blr
.Lread32:
	addi 8,8,32
	stw 8,0(6)
	blr
	.size nes_ppu_read,.-nes_ppu_read

/* B2007. r3 ports, r4 optional hook, r5 data.
 * Latch even rejected writes. Invoke the mapper after incrementing. */
	.section .text.nes_ppu_write,"ax",@progbits
	.balign 4
	.globl nes_ppu_write
	.type nes_ppu_write,@function
nes_ppu_write:
	lwz 12,24(3)
	lwz 7,16(3)
	lwz 6,0(12)
	clrlwi 8,6,18
	cmplwi 8,0x2000
	stb 5,0(7)
	blt .Lwrite_chr
	cmplwi 8,0x3f00
	bge .Lwrite_palette
	lwz 9,44(3)
	rlwinm 10,8,22,30,31
	clrlwi 8,8,22
	lwz 9,0(9)
	cmpwi 9,0
	beq .Lwrite_name
	lwz 9,48(3)
	lbz 9,0(9)
	andi. 0,9,1
	beq .Lwrite_name
	srwi 9,9,1
	srw 10,10,9
	lwz 9,52(3)
	rlwimi 8,10,10,21,21
	stbx 5,9,8
	b .Ladvance
.Lwrite_name:
	lwz 9,36(3)
	lwz 11,4(3)
.Lwrite_page:
	lbz 9,0(9)
	srw 9,9,10
	slwi 10,10,2
	andi. 0,9,1
	beq .Ladvance
	lwzx 11,11,10
	stbx 5,11,8
.Ladvance:
	lwz 7,28(3)
	cmpwi 1,4,0
	lbz 7,0(7)
	addi 6,6,1
	andi. 0,7,4
	beq 1f
	addi 6,6,31
1:	stw 6,0(12)
	beqlr 1
	mtctr 4
	clrlwi 3,6,18
	bctr
.Lwrite_chr:
	lwz 9,32(3)
	lwz 11,0(3)
	srwi 10,8,10
	b .Lwrite_page
.Lwrite_palette:
	clrlwi 5,5,26
	andi. 0,8,3
	lwz 9,8(3)
	bne .Lwrite_colour
	rlwinm. 10,8,30,30,31
	bne .Lwrite_unused
	stb 5,0(9)
	stb 5,4(9)
	stb 5,8(9)
	stb 5,12(9)
	b .Ladvance
.Lwrite_unused:
	lwz 9,12(3)
	addi 10,10,-1
	stbx 5,9,10
	b .Ladvance
.Lwrite_colour:
	clrlwi 8,8,27
	stbx 5,9,8
	b .Ladvance
	.size nes_ppu_write,.-nes_ppu_write
#endif
