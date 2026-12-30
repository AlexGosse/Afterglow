/* FCE Ultra ppu.cpp and pputile.inc, GPL v2 or later.
 * Broadway, 32-bit big-endian EABI. */
#if defined(__powerpc__) && (defined(HW_RVL) || defined(GEKKO)) && !defined(AFTERGLOW_PORTABLE)
	.macro background name,extended
	.section .text.\name,"ax",@progbits
	.balign 4
	.globl \name
	.type \name,@function
/* r3 output, r4 NesBackground, r5 first tile, r6 count (16..34).
 * Extended MMC5: r7 ExRAM, r8 CHR base, r9 4 KiB bank mask. */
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
	mr 26,8
	mr 25,9
	.else
	lwz 26,20(4)
	.endif
	lwz 6,24(4)
	lwz 7,28(4)
	lwz 8,32(4)
	lwz 9,36(4)
	lwz 28,40(4)
	lwz 27,44(4)
	.if \extended
	clrlwi 27,27,20
	add 26,26,27
	.else
	rlwinm 25,12,28,29,29
	.endif
	slwi 0,28,2
	add 8,8,0
	addi 28,28,26
	/* CR1 EQ marks a valid previous tile in this run. */
	crclr 6
	li 24,0
	b .Lname\@
.Lwrap\@:
	addi 12,12,-32
	xori 12,12,0x400
.Lname\@:
	/* Resolve nametable and attribute rows only when crossing the edge. */
	lwz 10,16(4)
	rlwinm 29,12,24,28,29
	rlwinm 30,12,0,22,26
	lwzx 10,10,29
	.if \extended
	add 11,20,30
	.else
	rlwinm 31,12,28,26,28
	addi 31,31,0x3c0
	add 11,10,31
	.endif
	add 10,10,30
.Ltile\@:
	cmpwi 5,2
	blt .Lfetch\@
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
	bne 1,.Lexpand\@
	lwz 30,-8(3)
	lwz 31,-4(3)
	stw 30,0(3)
	stw 31,4(3)
	b .Lnext\@
.Lexpand\@:
	crset 6
	mr 24,29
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
	clrlwi 29,12,27
	.if \extended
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
	lbzx 29,10,29
	lbzx 30,11,30
	rlwimi 25,12,0,30,30
	slwi 29,29,4
	srw 30,30,25
	add 29,29,27
	srwi 23,23,2
	rlwinm 31,29,24,27,29
	rlwimi 23,30,2,28,29
	lwzx 31,26,31
	add 31,31,29
	.endif
	slwi 21,21,8
	slwi 22,22,8
	lbz 29,0(31)
	lbz 30,8(31)
	addi 5,5,1
	addi 12,12,1
	or 21,21,29
	or 22,22,30
	andi. 0,12,31
	beq .Ledge\@
	bdnz .Ltile\@
	b .Ldone\@
.Ledge\@:
	bdnz .Lwrap\@
	addi 12,12,-32
	xori 12,12,0x400
.Ldone\@:
	stw 21,0(4)
	stw 22,4(4)
	stw 23,8(4)
	stw 12,12(4)
	.if \extended
	lwz 20,48(1)
	.endif
	.irp r,21,22,23,24,25,26,27,28,29,30,31
	lwz \r,(\r-20)*4(1)
	.endr
	addi 1,1,64
	blr
	.size \name,.-\name
	.endm
	background nes_background,0
	background nes_mmc5_extended,1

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
	.section .text.nes_fetch_sprites,"ax",@progbits
	.balign 4
	.globl nes_fetch_sprites
	.type nes_fetch_sprites,@function
nes_fetch_sprites:
	li 10,0
	li 11,8
	cmpwi 1,7,16
	mtctr 11
.Loam:
	.irp byte,0,4,8,12,16,20,24,28
	lbz 11,\byte(3)
	subf 11,11,6
	cmplw 11,7
	bge 4f
	addi 10,10,1
	cmplw 10,9
	bgt .Loverflow
	lwz 12,\byte(3)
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
	.endr
	addi 3,3,32
	bdnz .Loam
.Loverflow:
	mr 3,10
	blr
	.size nes_fetch_sprites,.-nes_fetch_sprites
#endif
