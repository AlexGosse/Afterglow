/* GPL-2.0-only. Wii Broadway EABI. See n64.c for the reference.
 * ROMs up to 1088 KiB are resident at once. Larger ones start with
 * that much, then use 256 slots of 64 KiB each, up to 64 MiB. A piece of
 * the first 16 MiB goes to the slot of its own number while that is free,
 * where the menu may already have put it (play.c). So a ROM of up to
 * 16 MiB is never evicted.
 * All page offsets fit 16 bits. Cache contents belong to the core.
 */
#ifndef AFTERGLOW_PORTABLE
	.set DATA_PTR,0
	.set LENGTH,4
	.set ORDER,8
	.set CLOCK,16
	.set TAGS,32           /* 1024 signed halfwords, -1 means absent */
	.set KEYS,2080         /* 256 signed halfwords, -1 means empty */
	.set STAMPS,2592       /* 256 unsigned access stamps */
	.section .bss
	.balign 32
.Lcache:
	.space 3616
.Lzero:
	.space 65536
	.text
	.macro cache reg
	lis \reg,.Lcache@ha
	addi \reg,\reg,.Lcache@l
	.endm

/* ag_cart_init(file, size). Validate length before touching the header.
 * ag_rom_order accepts a count in complete words. */
	.globl ag_cart_init
	.type ag_cart_init,@function
ag_cart_init:
	mr 6,3
	li 3,0
	cmplwi 4,4096
	bltlr
	lis 7,0x400
	cmplw 4,7
	bgtlr
	lwz 8,0(6)
	lis 7,0x8037
	ori 7,7,0x1240
	li 5,0
	cmpw 8,7
	beq .Lvalid
	lis 7,0x3780
	ori 7,7,0x4012
	li 5,1
	cmpw 8,7
	beq .Lvalid
	lis 7,0x4012
	ori 7,7,0x3780
	li 5,2
	cmpw 8,7
	bnelr
.Lvalid:
	cache 12
	stw 6,DATA_PTR(12)
	stw 4,LENGTH(12)
	lis 7,rom_length@ha
	stw 4,rom_length@l(7)
	stw 5,ORDER(12)
	lis 7,0x11
	cmplw 4,7
	ble .Lpreload
	li 7,17
	mtctr 7
	li 7,1
	stw 7,CLOCK(12)
	li 7,0
	addi 8,12,TAGS
	addi 9,12,KEYS
.Linstall:
	sth 7,0(8)
	sth 7,0(9)
	addi 7,7,1
	addi 8,8,2
	addi 9,9,2
	bdnz .Linstall
	li 7,1024-17
	mtctr 7
	li 10,-1
.Labsent:
	sth 10,0(8)
	addi 8,8,2
	bdnz .Labsent
	li 7,256-17
	mtctr 7
.Lempty:
	sth 10,0(9)
	addi 9,9,2
	bdnz .Lempty
	li 7,256
	mtctr 7
	li 11,0
	addi 10,12,STAMPS-4
.Lunused:
	stwu 11,4(10)
	bdnz .Lunused
	lis 4,0x11
.Lpreload:
	li 3,1
	cmpwi 5,0
	beqlr
	mflr 0
	stwu 1,-32(1)
	stw 0,36(1)
	mr 3,6
	srwi 4,4,2
	andi. 5,5,1
	bl ag_rom_order
	lwz 0,36(1)
	addi 1,1,32
	mtlr 0
	li 3,1
	blr
	.size ag_cart_init,.-ag_cart_init

/* ROMCache_pointer(byte offset). Hits are leaf calls. Keep the page
 * selection order stable when two preload stamps are equal. */
	.globl ROMCache_pointer
	.type ROMCache_pointer,@function
ROMCache_pointer:
	cache 12
	lwz 4,LENGTH(12)
	lwz 5,DATA_PTR(12)
	cmplw 3,4
	bge .Loutside
	lis 6,0x11
	cmplw 4,6
	bgt .Lpaged
	add 3,5,3
	blr
.Loutside:
	lis 4,.Lzero@ha
	addi 4,4,.Lzero@l
	clrlwi 3,3,16
	add 3,4,3
	blr
.Lpaged:
	rlwinm 7,3,17,15,30
	addi 8,12,TAGS
	lhax 6,8,7
	cmpwi 6,0
	blt .Lmiss
.Ltouch:
	lwz 8,CLOCK(12)
	addi 9,12,STAMPS
	slwi 7,6,2
	addi 8,8,1
	stw 8,CLOCK(12)
	stwx 8,9,7
	rlwimi 3,6,16,0,15
	add 3,5,3
	blr
.Lmiss:
	mflr 0
	stwu 1,-64(1)
	stw 0,68(1)
	stw 26,40(1)
	stw 27,44(1)
	stw 28,48(1)
	stw 29,52(1)
	stw 30,56(1)
	stw 31,60(1)
	mr 31,12
	mr 30,3
	srwi 29,3,16
	cmplwi 29,256
	bge .Leviction
	addi 9,31,KEYS
	lhax 10,9,7
	cmpwi 10,0
	blt .Lfill
	/* Least recent use. Slots never used have stamp 0 like the untouched
	 * part of the first read, but follow it, so the last one wins. */
.Leviction:
	addi 9,31,STAMPS
	lwz 10,0(9)
	li 29,0
	li 7,255
	mtctr 7
	li 7,0
.Loldest:
	lwzu 11,4(9)
	addi 7,7,1
	cmplw 11,10
	bgt .Lnext
	mr 10,11
	mr 29,7
.Lnext:
	bdnz .Loldest
	addi 9,31,KEYS
	slwi 7,29,1
	lhax 10,9,7
	cmpwi 10,0
	blt .Lfill
	slwi 10,10,1
	li 11,-1
	sthx 11,8,10
.Lfill:
	clrrwi 3,30,16
	subf 27,3,4
	lis 26,1
	cmplw 27,26
	ble .Lshort
	mr 27,26
.Lshort:
	slwi 28,29,16
	add 28,5,28
	mr 4,28
	mr 5,27
	bl Core_Read
	clrlwi. 3,3,24
	beq .Lfailed
	cmpw 27,26
	beq .Lswap
	add 3,28,27
	li 4,0
	subf 5,27,26
	bl memset
.Lswap:
	lwz 5,ORDER(31)
	cmpwi 5,0
	beq .Lremember
	andi. 5,5,1
	srwi 4,27,2
	mr 3,28
	bl ag_rom_order
	b .Lremember
.Lfailed:
	mr 3,28
	li 4,0
	mr 5,26
	bl memset
.Lremember:
	srwi 7,30,16
	slwi 8,29,1
	addi 9,31,KEYS
	sthx 7,9,8
	slwi 7,7,1
	addi 9,31,TAGS
	sthx 29,9,7
	mr 12,31
	mr 3,30
	mr 6,29
	lwz 5,DATA_PTR(31)
	lwz 0,68(1)
	lwz 26,40(1)
	lwz 27,44(1)
	lwz 28,48(1)
	lwz 29,52(1)
	lwz 30,56(1)
	lwz 31,60(1)
	mtlr 0
	addi 1,1,64
	b .Ltouch
	.size ROMCache_pointer,.-ROMCache_pointer

/* ROMCache_read(dst, offset, count). Clamp before adding to avoid
 * overflow. Tail-call memcpy on the resident path. */
	.globl ROMCache_read
	.type ROMCache_read,@function
ROMCache_read:
	cache 12
	lwz 6,LENGTH(12)
	cmplw 4,6
	bgelr
	cmpwi 5,0
	beqlr
	subf 7,4,6
	cmplw 5,7
	ble .Lclamped
	mr 5,7
.Lclamped:
	lis 7,0x11
	cmplw 6,7
	bgt .Lmulti
	lwz 6,DATA_PTR(12)
	add 4,6,4
	b memcpy
.Lmulti:
	mflr 0
	stwu 1,-48(1)
	stw 0,52(1)
	stw 28,32(1)
	stw 29,36(1)
	stw 30,40(1)
	stw 31,44(1)
	mr 31,3
	mr 30,4
	mr 29,5
.Lcross:
	mr 3,30
	bl ROMCache_pointer
	mr 4,3
	clrlwi 6,30,16
	lis 28,1
	subf 28,6,28
	cmplw 28,29
	ble .Lchunk
	mr 28,29
.Lchunk:
	mr 3,31
	mr 5,28
	bl memcpy
	add 31,31,28
	add 30,30,28
	subf. 29,28,29
	bne .Lcross
	lwz 0,52(1)
	lwz 28,32(1)
	lwz 29,36(1)
	lwz 30,40(1)
	lwz 31,44(1)
	mtlr 0
	addi 1,1,48
	blr
	.size ROMCache_read,.-ROMCache_read
#endif
