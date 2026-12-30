/* Based on Mupen64Plus RSP HLE alist.c, GPL-2.0-or-later.
 * Copyright (C) 2014 Bobby Smiles, 2009 Richard Goedeken, 2002 Hacktarux.
 * Broadway EABI. Offsets checked by alist.c. */
#ifndef AFTERGLOW_PORTABLE
	.text
	.macro entry name
	.globl \name
	.type \name,@function
\name:
	.endm
	.macro endfn name
	.size \name,.-\name
	.endm
	.macro clamp reg,tmp
	extsh \tmp,\reg
	cmpw \tmp,\reg
	beq 1f
	srawi \reg,\reg,31
	xori \reg,\reg,32767
1:
	.endm

	/* Forward iteration is significant for overlapping audio buffers. */
	.macro mix name,mode
	entry \name
	.if \mode == 2
	srwi. 5,5,1
	mtctr 5
	extsb 6,6
	.else
	srwi. 6,6,1
	mtctr 6
	add 5,5,3
	addi 5,5,94
	.endif
	beqlr
	add 4,4,3
	addi 4,4,94
2:
	.if \mode == 2
	lhau 8,2(4)
	mullw 8,8,6
	srawi 8,8,4
	.else
	lhau 8,2(5)
	lhau 9,2(4)
	.if \mode == 1
	mullw 8,8,7
	srawi 8,8,15
	.endif
	add 8,8,9
	.endif
	clamp 8,10
	sth 8,0(4)
	bdnz 2b
	blr
	endfn \name
	.endm
	mix alist_add,0
	mix alist_mix,1
	mix alist_multQ44,2

	entry alist_interleave
	srwi. 7,7,2
	beqlr
	addi 3,3,96
	add 4,4,3
	add 5,5,3
	add 6,6,3
	/* Four pairs per iteration, then up to three single pairs. Preserve
	 * the original load-before-store order even when channels overlap. */
	.macro pair pos
	lhz 8,4*\pos(5)
	lhz 9,4*\pos(6)
	lhz 10,4*\pos+2(5)
	lhz 11,4*\pos+2(6)
	sth 8,8*\pos(4)
	sth 9,8*\pos+2(4)
	sth 10,8*\pos+4(4)
	sth 11,8*\pos+6(4)
	.endm
	or 8,4,5
	or 8,8,6
	andi. 8,8,3
	srwi 12,7,2
	bne .Lhalf
	cmpwi 12,0
	beq .Ltail
	mtctr 12
.Lwords:
	.irp p,0,1,2,3
	lwz 8,4*\p(5)
	lwz 9,4*\p(6)
	mr 10,8
	rlwimi 10,9,16,16,31
	rlwimi 9,8,16,0,15
	stw 10,8*\p(4)
	stw 9,8*\p+4(4)
	.endr
	addi 5,5,16
	addi 6,6,16
	addi 4,4,32
	bdnz .Lwords
	b .Ltail
.Lhalf:
	cmpwi 12,0
	beq .Ltail
	mtctr 12
	addi 5,5,-2
	addi 6,6,-2
	addi 4,4,-2
.Lhalves:
	.irp p,0,1,2,3
	lhz 8,2(5)
	lhz 9,2(6)
	lhzu 10,4(5)
	lhzu 11,4(6)
	sth 8,2(4)
	sth 9,4(4)
	sth 10,6(4)
	sthu 11,8(4)
	.endr
	bdnz .Lhalves
	addi 5,5,2
	addi 6,6,2
	addi 4,4,2
.Ltail:
	andi. 7,7,3
	beqlr
	mtctr 7
	pair 0
	bdzlr
	pair 1
	bdzlr
	pair 2
	blr
	endfn alist_interleave

	/* DMA offsets are rounded down, length rounded up in 16 bits. */
	.macro dma name,save
	entry \name
	lwz 8,0(3)
	clrrwi 4,4,2
	clrrwi 5,5,3
	addi 6,6,7
	addi 3,3,96
	add 9,8,5
	add 10,3,4
	rlwinm 5,6,0,16,28
	.if \save
	mr 3,9
	mr 4,10
	.else
	mr 3,10
	mr 4,9
	.endif
	b memcpy
	endfn \name
	.endm
	dma alist_load,0
	dma alist_save,1

	entry alist_clear
	cmpwi 5,0
	beqlr
	mtctr 5
	addi 3,3,96
	li 6,0
4:
	clrlwi 7,4,20
	addi 4,4,1
	stbx 6,3,7
	bdnz 4b
	blr
	endfn alist_clear

	.macro move_samples name,half
	entry \name
	cmpwi 6,0
	beqlr
	mtctr 6
	addi 3,3,96
5:
	clrlwi 7,5,20
	clrlwi 8,4,20
	.if \half
	lhzx 9,3,7
	addi 5,5,4
	addi 4,4,2
	sthx 9,3,8
	.else
	lbzx 9,3,7
	addi 5,5,1
	addi 4,4,1
	stbx 9,3,8
	.endif
	bdnz 5b
	blr
	endfn \name
	.endm
	move_samples alist_move,0
	move_samples alist_copy_every_other_sample,1
#endif
