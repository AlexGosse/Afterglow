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

	/* Pairs of signed shorts, GQR7 is set in n64.c. */
	.macro qload fd,disp,ra,one,gqr
	.long (56<<26)|((\fd)<<21)|(\ra<<16)|(\one<<15)|(\gqr<<12)|(\disp)
	.endm
	.macro qstore fs,disp,ra,gqr
	.long (60<<26)|((\fs)<<21)|(\ra<<16)|(\gqr<<12)|(\disp)
	.endm
	/* Operation 12 ps_muls0, 14 ps_madds0, 15 ps_madds1, 21 ps_add, 25 ps_mul */
	.macro pair_math op,d,a,c,b=0
	.long (4<<26)|((\d)<<21)|((\a)<<16)|((\b)<<11)|((\c)<<6)|(\op<<1)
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
	.if \mode < 2
	.if \mode == 1
	cmpwi 7,0
	beqlr				/* silence */
	.endif
	/* Eight samples at a time as pairs of floats, where no pair spans two
	 * words and no sample is read again after it was written. The chip
	 * limits them when it stores. It cuts off towards zero and the
	 * product has 24 bits, so a mix can be off by one from the shift. */
	xori 0,4,2
	xori 9,5,2
	subf 10,5,4
	or 0,0,9
	addi 10,10,-1
	andi. 0,0,3
	cmplwi 1,10,15
	srwi 8,6,3
	bne 2f
	cmpwi 8,0
	blt 1,2f
	beq 2f
	mtctr 8
	.if \mode == 1
	stwu 1,-16(1)
	li 0,2
	sth 7,8(1)
	sth 0,10(1)
	qload 0,8,1,1,7
	qload 1,10,1,1,3
	fmuls 0,0,1			/* gain / 32768 */
	addi 1,1,16
	.endif
	addi 4,4,2
	addi 5,5,2
4:	.irp n,0,1,2,3
	qload 1+\n,4*\n,5,0,7
	qload 5+\n,4*\n,4,0,7
	.endr
	addi 5,5,16
	.irp n,0,1,2,3
	.if \mode == 1
	pair_math 14,1+\n,1+\n,0,5+\n
	.else
	pair_math 21,1+\n,1+\n,0,5+\n
	.endif
	.endr
	.irp n,0,1,2,3
	qstore 1+\n,4*\n,4,7
	.endr
	addi 4,4,16
	bdnz 4b
	andi. 6,6,7
	addi 4,4,-2
	addi 5,5,-2
	beqlr
	mtctr 6
	.endif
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
	/* Nearly always whole doublewords in both places */
	or 0,3,4
	srwi. 6,5,5
	andi. 0,0,7
	cmpwi 1,6,0
	bne 2f
	beq 1,3f
	mtctr 6
1:	.irp n,0,1,2,3
	lfd \n,8*\n(4)
	.endr
	addi 4,4,32
	.irp n,0,1,2,3
	stfd \n,8*\n(3)
	.endr
	addi 3,3,32
	bdnz 1b
3:	rlwinm. 6,5,29,30,31
	beqlr
	mtctr 6
4:	lfd 0,0(4)
	addi 4,4,8
	stfd 0,0(3)
	addi 3,3,8
	bdnz 4b
	blr
2:	b memcpy
	endfn \name
	.endm
	dma alist_load,0
	dma alist_save,1

	entry alist_clear
	cmpwi 5,0
	beqlr
	clrlwi 7,4,20
	addi 3,3,96
	add 8,7,5
	li 6,0
	cmplwi 8,4096
	cmplwi 1,5,20
	bgt 3f				/* wraps */
	blt 1,3f
	/* Bytes up to a whole word, 16 at a time, then the last ones. */
	add 7,7,3
	neg 8,7
	clrlwi. 8,8,30
	beq 1f
	mtctr 8
	subf 5,8,5
	addi 7,7,-1
2:	stbu 6,1(7)
	bdnz 2b
	addi 7,7,1
1:	srwi 8,5,4
	mtctr 8
1:	stw 6,0(7)
	stw 6,4(7)
	stw 6,8(7)
	stw 6,12(7)
	addi 7,7,16
	bdnz 1b
	andi. 5,5,15
	beqlr
	mtctr 5
	addi 7,7,-1
2:	stbu 6,1(7)
	bdnz 2b
	blr
3:	mtctr 5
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
	addi 3,3,96
	.if \half == 0
	/* 16 bytes at a time if nothing wraps and none of them is read again
	 * after it was written. */
	clrlwi 7,5,20
	clrlwi 8,4,20
	add 9,7,6
	add 10,8,6
	subf 11,7,8
	cmplwi 7,9,4096
	cmplwi 1,10,4096
	addi 11,11,-1
	srwi. 12,6,4
	cmplwi 6,11,15
	cror 2,2,29
	cror 2,2,5
	cror 2,2,24
	beq 7f
	mtctr 12
	add 7,7,3
	add 8,8,3
	rlwinm 12,6,0,16,27
6:	lwz 9,0(7)
	lwz 10,4(7)
	lwz 11,8(7)
	lwz 0,12(7)
	addi 7,7,16
	stw 9,0(8)
	stw 10,4(8)
	stw 11,8(8)
	stw 0,12(8)
	addi 8,8,16
	bdnz 6b
	add 5,5,12
	add 4,4,12
	andi. 6,6,15
	beqlr
7:
	.endif
	mtctr 6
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

	/* sample() wraps the sample index at 4096, not the byte address. */
	entry alist_resample_zoh
	srwi. 6,6,1
	beqlr
	mtctr 6
	addi 3,3,96
	rlwinm 4,4,0,19,30
	rlwinm 5,5,0,19,30
	/* Fold the sample cursor into the integer part of Q16.16. Keep
	 * the initial read independent of high bits in the initial phase. */
	slwi 10,5,15
	add 8,8,10
.Lhold:
	lhzx 9,3,5
	add 8,8,7
	rlwinm 5,8,17,19,30
	sthx 9,3,4
	addi 4,4,2
	clrlwi 4,4,19
	bdnz .Lhold
	blr
	endfn alist_resample_zoh

	.section .rodata
.Lwarning:
	.asciz "alist_resample: flag2 is not implemented"
	.text
	entry alist_resample
	cmpwi 5,0
	beq .Lsetup
	/* Only the unimplemented flag needs a call. Preserve volatile inputs
	 * above the parameter save area, and signal no floating arguments. */
	mflr 0
	stwu 1,-80(1)
	stw 0,84(1)
	.irp r,3,4,6,7,8,9,10
	stw \r,32+4*\r(1)
	.endr
	lwz 3,84(3)
	lis 4,.Lwarning@ha
	addi 4,4,.Lwarning@l
	crclr 6
	bl HleWarnMessage
	.irp r,3,4,6,7,8,9,10
	lwz \r,32+4*\r(1)
	.endr
	lwz 0,84(1)
	addi 1,1,80
	mtlr 0
.Lsetup:
	stwu 1,-32(1)
	stw 28,16(1)
	stw 29,20(1)
	stw 30,24(1)
	stw 31,28(1)
	lwz 30,0(3)
	addi 3,3,96
	addi 7,7,-8
	rlwinm 7,7,0,19,30
	rlwinm 6,6,0,19,30
	srwi 8,8,1
	mtctr 8
	cmpwi 4,0
	li 4,0
	/* Restore the four history samples, masking each RDRAM address
	 * independently to preserve wraps at the 24-bit boundary. */
	.irp d,0,2,4,6
	addi 11,7,\d
	clrlwi 11,11,19
	bne 6f
	addi 12,10,\d
	clrlwi 12,12,8
	lhzx 4,30,12
6:	sthx 4,3,11
	.endr
	bne .Lready
	addi 12,10,8
	clrlwi 12,12,8
	lhzx 4,30,12
.Lready:
	cmpwi 8,0
	stw 8,12(1)
	beq .Lsave
	lis 5,RESAMPLE_LUT@ha
	addi 5,5,RESAMPLE_LUT@l
	rlwimi 4,7,15,0,15
	/* Two samples at a time as floats if no index wraps and if nothing
	 * that is written is read as well. */
	srwi. 29,8,1
	mullw 11,8,9
	srwi 12,9,18
	add 11,11,4
	clrlwi 0,6,30
	cmpwi 1,12,0
	lis 12,0x0ffc
	cmpwi 7,0,0
	cmplw 6,11,12
	rlwinm 11,11,17,15,30		/* the input's end */
	slwi 31,8,1
	addi 11,11,8
	add 31,31,6
	beq .Lfir
	cmplwi 31,8192
	bne 1,.Lfir
	bne 7,.Lfir
	bge 6,.Lfir
	bgt .Lfir
	cmplw 31,7
	cmplw 1,11,6
	ble 2f
	bgt 1,.Lfir
2:	lis 11,0x3800			/* 2^-15 */
	stw 11,8(1)
	add 31,6,3
	lfs 0,8(1)
	mtctr 29
.LfirPairs:
	rlwinm 8,4,25,23,28
	rlwinm 11,4,17,19,30
	add 4,4,9
	add 8,8,5
	add 11,11,3
	rlwinm 12,4,25,23,28
	rlwinm 28,4,17,19,30
	qload 1,0,11,0,7
	add 12,12,5
	qload 2,0,8,0,7
	add 28,28,3
	qload 3,4,11,0,7
	add 4,4,9
	qload 4,4,8,0,7
	qload 5,0,28,0,7
	qload 6,0,12,0,7
	pair_math 25,1,1,2
	qload 7,4,28,0,7
	qload 8,4,12,0,7
	pair_math 25,5,5,6
	pair_math 29,1,3,4,1
	pair_math 29,5,7,8,5
	pair_math 528,2,1,0,5		/* ps_merge00 */
	pair_math 624,3,1,0,5		/* ps_merge11 */
	pair_math 21,2,2,0,3
	pair_math 12,2,2,0
	qstore 2,0,31,7
	addi 31,31,4
	bdnz .LfirPairs
	lwz 12,12(1)
	rlwinm 7,4,17,19,30
	subf 6,3,31
	andi. 12,12,1
	beq .Lsave
	mtctr 12
.Lfir:
	rlwinm 8,4,25,23,28
	add 8,8,5
	lhax 11,3,7
	lha 12,0(8)
	addi 28,7,2
	clrlwi 28,28,19
	mullw 31,11,12
	lhax 28,3,28
	lha 29,2(8)
	addi 11,7,4
	clrlwi 11,11,19
	mullw 28,28,29
	lhax 11,3,11
	lha 12,4(8)
	add 31,31,28
	addi 28,7,6
	clrlwi 28,28,19
	mullw 11,11,12
	lhax 28,3,28
	lha 29,6(8)
	add 4,4,9
	mullw 28,28,29
	add 31,31,11
	rlwinm 7,4,17,19,30
	add 31,31,28
	srawi 31,31,15
	clamp 31,11
	sthx 31,3,6
	addi 6,6,2
	clrlwi 6,6,19
	bdnz .Lfir
.Lsave:
	.irp d,0,2,4,6
	addi 11,7,\d
	addi 12,10,\d
	clrlwi 11,11,19
	clrlwi 12,12,8
	lhzx 8,3,11
	sthx 8,30,12
	.endr
	addi 12,10,8
	clrlwi 12,12,8
	sthx 4,30,12
	lwz 28,16(1)
	lwz 29,20(1)
	lwz 30,24(1)
	lwz 31,28(1)
	addi 1,1,32
	blr
	endfn alist_resample

	/* RSP HLE memory.c (Bobby Smiles 2014). The byte and halfword
	 * operations can feed the previous store into the next load. */
	.macro transfer width,load,store,step
	entry store_u\width
	add 3,3,4
	mr 4,5
	b .Lcopy\width
	endfn store_u\width
	entry load_u\width
	add 4,4,5
.Lcopy\width:
	srwi. 7,6,2
	beq .Lrem\width
	mtctr 7
	addi 4,4,-\step
	addi 3,3,-\step
.Lgroup\width:
	.rept 4
	\load 8,\step(4)
	\store 8,\step(3)
	.endr
	bdnz .Lgroup\width
	addi 4,4,\step
	addi 3,3,\step
.Lrem\width:
	andi. 6,6,3
	beqlr
	mtctr 6
	addi 4,4,-\step
	addi 3,3,-\step
.Lone\width:
	\load 8,\step(4)
	\store 8,\step(3)
	bdnz .Lone\width
	blr
	endfn load_u\width
	.endm
	transfer 8,lbzu,stbu,1
	transfer 16,lhzu,sthu,2

	entry load_u32
	add 4,4,5
	slwi 5,6,2
	b memcpy
	endfn load_u32
	entry store_u32
	add 3,3,4
	mr 4,5
	slwi 5,6,2
	b memcpy
	endfn store_u32

	/* Decode a complete ADPCM command. Caller stack arguments at +8/+12
	 * are the loop and final history addresses. Keep the previous frame
	 * at sp+16 and the unpacked deltas at sp+48 across residual calls. */
	entry alist_adpcm
	mflr 0
	stwu 1,-128(1)
	stw 0,132(1)
	.irp r,21,22,23,24,25,26,27,28
	stw \r,4*\r(1)
	.endr
	lwz 11,0(3)
	lwz 12,140(1)
	addi 21,3,96
	mr 22,7
	mr 23,8
	srwi 24,9,5
	mr 25,10
	clrlwi 26,12,8
	add 26,11,26
	mr 27,6

	cmpwi 4,0
	beq .Lprior
	li 0,0
	.irp d,16,20,24,28,32,36,40,44
	stw 0,\d(1)
	.endr
	b .Lemit
.Lprior:
	cmpwi 5,0
	mr 12,26
	beq .LloadFrame
	lwz 12,136(1)
	clrlwi 12,12,8
	add 12,11,12
.LloadFrame:
	.irp d,0,2,4,6,8,10,12,14,16,18,20,22,24,26,28,30
	lhz 0,\d(12)
	sth 0,16+\d(1)
	.endr

.Lemit:
	/* Emit the complete previous frame even on zero-length commands.
	 * The command buffer can wrap within the frame. */
	clrlwi 22,22,20
	cmplwi 22,4064
	bgt .LsplitFrame
	add 11,21,22
	.irp d,0,2,4,6,8,10,12,14,16,18,20,22,24,26,28,30
	lhz 0,16+\d(1)
	sth 0,\d(11)
	.endr
	addi 22,22,32
	b .LnextFrame
.LsplitFrame:
	li 11,16
	mtctr 11
	addi 12,1,14
.LsplitSample:
	lhzu 0,2(12)
	sthx 0,21,22
	addi 22,22,2
	clrlwi 22,22,20
	bdnz .LsplitSample
.LnextFrame:
	cmpwi 24,0
	beq .LstoreFrame
	addi 24,24,-1
	clrlwi 23,23,20
	lbzx 8,21,23
	rlwinm 28,8,5,23,26
	add 28,25,28
	srwi 9,8,4
	cmpwi 27,0
	bne .LtwoBits

	/* Rotate each field to the sign bit, then shift to the requested
	 * scale. Four-bit shifts saturate at 12 and two-bit shifts at 14. */
	cmplwi 9,12
	ble 1f
	li 9,12
1:	subfic 9,9,28
	.irp i,0,1,2,3,4,5,6,7
	addi 23,23,1
	clrlwi 23,23,20
	lbzx 8,21,23
	rlwinm 11,8,24,0,3
	rlwinm 12,8,28,0,3
	sraw 11,11,9
	sraw 12,12,9
	sth 11,48+4*\i(1)
	sth 12,50+4*\i(1)
	.endr
	b .Lpredict

.LtwoBits:
	cmplwi 9,14
	ble 1f
	li 9,14
1:	subfic 9,9,30
	.irp i,0,1,2,3
	addi 23,23,1
	clrlwi 23,23,20
	lbzx 8,21,23
	rlwinm 11,8,24,0,1
	rlwinm 12,8,26,0,1
	rlwinm 3,8,28,0,1
	rlwinm 4,8,30,0,1
	sraw 11,11,9
	sraw 12,12,9
	sraw 3,3,9
	sraw 4,4,9
	sth 11,48+8*\i(1)
	sth 12,50+8*\i(1)
	sth 3,52+8*\i(1)
	sth 4,54+8*\i(1)
	.endr

.Lpredict:
	addi 23,23,1
	addi 3,1,16
	addi 4,1,48
	mr 5,28
	addi 6,1,44
	li 7,8
	bl adpcm_compute_residuals
	addi 3,1,32
	addi 4,1,64
	mr 5,28
	addi 6,1,28
	li 7,8
	bl adpcm_compute_residuals
	b .Lemit

.LstoreFrame:
	.irp d,0,2,4,6,8,10,12,14,16,18,20,22,24,26,28,30
	lhz 0,16+\d(1)
	sth 0,\d(26)
	.endr
	.irp r,21,22,23,24,25,26,27,28
	lwz \r,4*\r(1)
	.endr
	lwz 0,132(1)
	addi 1,1,128
	mtlr 0
	blr
	endfn alist_adpcm

	.section .rodata
.LbadSegment:
	.asciz "Invalid segment %u"
.LbadCommand:
	.asciz "Invalid ABI command %u"
	.text

	.macro segment name,write
	entry \name
	rlwinm 7,4,8,26,31
	clrlwi 4,4,8
	cmplw 7,6
	bge 2f
	slwi 7,7,2
	.if \write
	stwx 4,5,7
	.else
	lwzx 3,5,7
	add 3,3,4
	.endif
	blr
2:
	mflr 0
	stwu 1,-64(1)
	stw 0,68(1)
	stw 4,48(1)
	lwz 3,84(3)
	lis 4,.LbadSegment@ha
	addi 4,4,.LbadSegment@l
	mr 5,7
	crclr 6
	bl HleWarnMessage
	lwz 3,48(1)
	lwz 0,68(1)
	addi 1,1,64
	mtlr 0
	blr
	endfn \name
	.endm
	segment alist_get_address,0
	segment alist_set_address,1

	entry alist_process
	lwz 6,4(3)
	lwz 7,0(3)
	lwz 8,0xff0(6)
	lwz 9,0xff4(6)
	clrlwi 8,8,8
	/* Only a complete command contains both words. */
	srwi. 9,9,3
	beqlr
	mflr 0
	stwu 1,-80(1)
	stw 0,84(1)
	.irp r,27,28,29,30,31
	stw \r,4*\r-48(1)
	.endr
	mr 27,3
	mr 28,4
	mr 29,5
	add 30,7,8
	mr 31,9
.Ldispatch:
	lwz 4,0(30)
	lwz 5,4(30)
	rlwinm 6,4,8,25,31
	cmplw 6,29
	bge .Linvalid
	slwi 6,6,2
	lwzx 12,28,6
	mr 3,27
	mtctr 12
	bctrl
.Ladvance:
	addic. 31,31,-1
	addi 30,30,8
	bne .Ldispatch
	.irp r,27,28,29,30,31
	lwz \r,4*\r-48(1)
	.endr
	lwz 0,84(1)
	addi 1,1,80
	mtlr 0
	blr
.Linvalid:
	lwz 3,84(27)
	lis 4,.LbadCommand@ha
	addi 4,4,.LbadCommand@l
	mr 5,6
	crclr 6
	bl HleWarnMessage
	b .Ladvance
	endfn alist_process

	entry alist_overload
	cmpwi 5,0
	blelr
	mtctr 5
	add 4,3,4
	addi 4,4,94
.Loverload:
	lhau 8,2(4)
	mullw 8,8,6
	clamp 8,9
	mullw 8,8,7
	srawi 8,8,16
	sth 8,0(4)
	bdnz .Loverload
	blr
	endfn alist_overload

	/* Copy one 32-byte group. Capture its eight words before any store.
	 * The following group can consume bytes produced by this group. */
	.macro group src,dst,d
	lwz 6,\d(\src)
	lwz 7,\d+4(\src)
	lwz 8,\d+8(\src)
	lwz 9,\d+12(\src)
	lwz 10,\d+16(\src)
	lwz 11,\d+20(\src)
	lwz 12,\d+24(\src)
	lwz 0,\d+28(\src)
	stw 6,\d(\dst)
	stw 7,\d+4(\dst)
	stw 8,\d+8(\dst)
	stw 9,\d+12(\dst)
	stw 10,\d+16(\dst)
	stw 11,\d+20(\dst)
	stw 12,\d+24(\dst)
	stw 0,\d+28(\dst)
	.endm

	entry alist_copy_blocks
	/* The C do/while executes at least one group and one block. */
	cmpwi 6,0
	bne 1f
	li 6,1
1:	cmpwi 7,0
	bne 2f
	li 7,1
2:	addi 6,6,31
	srwi 6,6,5
	mullw 6,6,7
	addi 3,3,96
	add 4,4,3
	add 3,5,3
	or 5,3,4
	andi. 5,5,3
	bne .LbyteBlocks
	mtctr 6
.LwordBlock:
	group 3,4,0
	addi 3,3,32
	addi 4,4,32
	bdnz .LwordBlock
	blr
.LbyteBlocks:
	slwi 6,6,5
	mtctr 6
	addi 3,3,-1
	addi 4,4,-1
.LbyteBlock:
	lbzu 5,1(3)
	stbu 5,1(4)
	bdnz .LbyteBlock
	blr
	endfn alist_copy_blocks

	entry alist_repeat64
	cmpwi 6,0
	beqlr
	addi 3,3,96
	add 4,4,3
	add 3,5,3
	/* Snapshot 64 halfwords once, including when the destination
	 * partially overlaps the source. No loop calls or heap storage. */
	stwu 1,-144(1)
	addi 5,1,16
	or 7,3,4
	andi. 7,7,3
	bne .LbyteRepeat
	mtctr 6
	.irp d,0,32,64,96
	group 3,5,\d
	.endr
.LwordRepeat:
	.irp d,0,32,64,96
	group 5,4,\d
	.endr
	addi 4,4,128
	bdnz .LwordRepeat
	addi 1,1,144
	blr
.LbyteRepeat:
	li 7,128
	mtctr 7
	addi 3,3,-1
	addi 5,5,-1
.Lsnapshot:
	lbzu 8,1(3)
	stbu 8,1(5)
	bdnz .Lsnapshot
	addi 4,4,-1
.LbyteRow:
	addi 5,1,15
	mtctr 7
.LrepeatSample:
	lbzu 8,1(5)
	stbu 8,1(4)
	bdnz .LrepeatSample
	addic. 6,6,-1
	bne .LbyteRow
	addi 1,1,144
	blr
	endfn alist_repeat64

	/* NEAD envelope. Snapshot gain and inversion settings separately from
	 * the sample buffers. Preserve sequential writes for shared channels. */
	entry alist_envmix_nead
	addi 10,10,7
	srwi. 10,10,3
	beqlr
	lwz 11,8(1)
	lwz 12,12(1)
	stwu 1,-64(1)
	.irp r,21,22,23,24,25,26,27,28,29,30,31
	stw \r,4*\r-64(1)
	.endr
	addi 3,3,94
	.irp r,5,6,7,8,9
	add \r,\r,3
	.endr
	cmpwi 4,0
	beq .Lwet
	mr 3,7
	mr 7,8
	mr 8,3
.Lwet:
	lwz 3,80(1)
	lha 24,0(3)
	lha 25,2(3)
	lha 26,4(3)
	lha 27,6(3)
	/* Pairs of floats if the buffers are the same or whole lines of 16
	 * bytes apart, and if an inversion is one: 0, or -1, -2 or -4. The
	 * last bits may differ from the integers below. */
	xor 28,5,9
	xor 29,6,9
	or 28,28,29
	xor 30,7,9
	xor 31,8,9
	or 28,28,30
	addi 29,9,2
	or 28,28,31
	clrlwi 29,29,30
	clrlwi 28,28,28
	or 28,28,29
	.irp r,24,25,26,27
	addi 29,\r,4
	rlwinm 29,29,0,0,28
	or 28,28,29
	.endr
	cmpwi 28,0
	bne .LenvGroup
	.irp n,0,1,2,3
	srawi 28,24+\n,31
	ori 28,28,1
	sth 28,8+2*\n(1)
	.endr
	.irp r,5,6,7,8,9
	addi \r,\r,2
	.endr
	mtctr 10
	lhz 21,0(11)
	lhz 22,2(11)
	lhz 23,4(11)
	lhz 24,0(12)
	lhz 25,2(12)
	lhz 26,4(12)
	qload 10,8,1,0,7		/* signs, left and right */
	qload 11,12,1,0,7
.LenvPairs:
	qload 0,0,11,0,3
	qload 1,4,11,1,3
	add 21,21,24
	add 22,22,25
	pair_math 25,0,0,10		/* gains for dry */
	add 23,23,26
	sth 21,0(11)
	pair_math 12,2,0,1
	sth 22,2(11)
	sth 23,4(11)
	pair_math 25,2,2,11		/* and wet */
	.macro channels base,offset,gain,op
	qload 5,\offset,\base,0,7
	qload 6,\offset+4,\base,0,7
	pair_math \op,5,3,\gain,5
	pair_math \op,6,4,\gain,6
	qstore 5,\offset,\base,7
	qstore 6,\offset+4,\base,7
	.endm
	.irp o,0,8
	qload 3,\o,9,0,7
	qload 4,\o+4,9,0,7
	channels 5,\o,0,14
	channels 6,\o,0,15
	channels 7,\o,2,14
	channels 8,\o,2,15
	.endr
	.irp r,5,6,7,8,9
	addi \r,\r,16
	.endr
	bdnz .LenvPairs
	b .LenvDone
.LenvGroup:
	li 3,8
	mtctr 3
	lhz 21,0(11)
	lhz 22,2(11)
	lhz 23,4(11)
.Lenv:
	lhau 3,2(9)
	mullw 28,3,21
	mullw 29,3,22
	srawi 28,28,16
	srawi 29,29,16
	xor 28,28,24
	xor 29,29,25
	mullw 30,28,23
	mullw 31,29,23
	srawi 30,30,16
	srawi 31,31,16
	xor 30,30,26
	xor 31,31,27
	.macro channel base,value
	lhau 3,2(\base)
	add 3,3,\value
	clamp 3,4
	sth 3,0(\base)
	.endm
	channel 5,28
	channel 6,29
	channel 7,30
	channel 8,31
	bdnz .Lenv
	.irp d,0,2,4
	lhz 3,\d(12)
	lhz 4,\d(11)
	add 3,3,4
	sth 3,\d(11)
	.endr
	addic. 10,10,-1
	bne .LenvGroup
.LenvDone:
	.irp r,21,22,23,24,25,26,27,28,29,30,31
	lwz \r,4*\r-64(1)
	.endr
	addi 1,1,64
	blr
	endfn alist_envmix_nead

	/* Eight-tap NEAD filter. Keep seven history samples and all eight
	 * current inputs live before overwriting the input in place. */
	entry alist_filter
	stwu 1,-112(1)
	.irp r,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31
	stw \r,4*\r-24(1)
	.endr
	lwz 8,0(3)
	lwz 9,0(7)
	lwz 10,4(7)
	add 31,8,6
	add 9,8,9
	add 10,8,10
	addi 3,3,96
	add 3,3,4
	mr 12,5
	.irp d,0,2,4,6,8,10,12,14
	lha 4,\d(9)
	lha 5,\d(10)
	add 4,4,5
	srawi 4,4,1
	sth 4,\d(9)
	sth 4,\d(10)
	.endr
	cmpwi 12,0
	bne .Lcoeff
	/* Empty commands save the sixteen preceding bytes. */
	.irp d,0,2,4,6,8,10,12,14
	lhz 4,\d-16(3)
	sth 4,\d(31)
	.endr
	b .LfilterReturn
.Lcoeff:
	lha 14,12(9)
	lha 15,14(9)
	lha 16,8(9)
	lha 17,10(9)
	lha 18,4(9)
	lha 19,6(9)
	lha 20,0(9)
	lha 21,2(9)
	lha 4,0(31)
	lha 5,6(31)
	lha 6,4(31)
	lha 7,10(31)
	lha 8,8(31)
	lha 9,14(31)
	lha 22,12(31)
.LfilterGroup:
	lha 23,2(3)
	lha 24,0(3)
	lha 25,6(3)
	lha 26,4(3)
	lha 27,10(3)
	lha 28,8(3)
	lha 29,14(3)
	lha 30,12(3)
	cmpwi 12,16
	bge .LfilterWrite
	stw 3,8(1)
	addi 3,1,16
.LfilterWrite:
	.macro dot8 offset,a,b,c,d,e,f,g,h
	mullw 10,\a,14
	mullw 11,\b,15
	mullw 0,\c,16
	add 10,10,11
	mullw 11,\d,17
	add 10,10,0
	mullw 0,\e,18
	add 10,10,11
	mullw 11,\f,19
	add 10,10,0
	mullw 0,\g,20
	add 10,10,11
	mullw 11,\h,21
	add 10,10,0
	add 10,10,11
	addi 10,10,0x4000
	srawi 10,10,15
	sth 10,\offset(3)
	.endm
	dot8  2, 4, 5, 6, 7, 8, 9,22,23
	dot8  0, 5, 6, 7, 8, 9,22,23,24
	dot8  6, 6, 7, 8, 9,22,23,24,25
	dot8  4, 7, 8, 9,22,23,24,25,26
	dot8 10, 8, 9,22,23,24,25,26,27
	dot8  8, 9,22,23,24,25,26,27,28
	dot8 14,22,23,24,25,26,27,28,29
	dot8 12,23,24,25,26,27,28,29,30
	ble .LfilterHistory
	mr 4,24
	mr 5,25
	mr 6,26
	mr 7,27
	mr 8,28
	mr 9,29
	mr 22,30
	addi 3,3,16
	addi 12,12,-16
	b .LfilterGroup
.LfilterHistory:
	sth 24,0(31)
	sth 23,2(31)
	sth 26,4(31)
	sth 25,6(31)
	sth 28,8(31)
	sth 27,10(31)
	sth 30,12(31)
	sth 29,14(31)
	beq .LfilterReturn
	mtctr 12
	lwz 4,8(1)
	addi 3,3,-1
	addi 4,4,-1
.LfilterTail:
	lbzu 5,1(3)
	stbu 5,1(4)
	bdnz .LfilterTail
.LfilterReturn:
	.irp r,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31
	lwz \r,4*\r-24(1)
	.endr
	addi 1,1,112
	blr
	endfn alist_filter

	/* Pole filter. Preserve the eight unscaled coefficients, then
	 * snapshot each entire input group before any output is written. */
	entry alist_polef
	addi 7,7,15
	rlwinm. 7,7,28,20,31
	beqlr
	mtctr 7
	stwu 1,-80(1)
	.irp r,25,26,27,28,29,30,31
	stw \r,4*\r-48(1)
	.endr
	lwz 11,0(3)
	clrlwi 10,10,8
	add 10,11,10
	addi 3,3,96
	add 5,5,3
	cmpwi 4,0
	li 25,0
	li 26,0
	bne .LpoleScale
	lha 25,4(10)
	lha 26,6(10)
.LpoleScale:
	.irp d,0,2,4,6,8,10,12,14
	lha 11,16+\d(9)
	mullw 12,11,8
	sth 11,16+\d(1)
	srawi 12,12,14
	sth 12,16+\d(9)
	.endr
.LpoleBlock:
	.irp d,0,2,4,6,8,10,12,14
	addi 11,6,\d
	clrlwi 11,11,20
	lhzx 12,3,11
	sth 12,32+\d(1)
	.endr
	addi 6,6,16
	.macro pole i
	lha 27,32+2*\i(1)
	lha 28,2*\i(9)
	lha 29,16+2*\i(1)
	mullw 27,27,8
	mullw 28,28,25
	mullw 29,29,26
	add 27,27,28
	add 27,27,29
	.set tap,0
	.rept \i
	lha 30,16+2*tap(9)
	lha 31,32+2*(\i-1-tap)(1)
	mullw 30,30,31
	add 27,27,30
	.set tap,tap+1
	.endr
	srawi 27,27,14
	clamp 27,28
	sth 27,2*\i(5)
	.endm
	.irp i,0,1,2,3,4,5,6,7
	pole \i
	.endr
	lha 25,12(5)
	mr 26,27
	addi 5,5,16
	bdnz .LpoleBlock
	lhz 11,-8(5)
	lhz 12,-6(5)
	sth 11,0(10)
	sth 12,2(10)
	sth 25,4(10)
	sth 26,6(10)
	.irp r,25,26,27,28,29,30,31
	lwz \r,4*\r-48(1)
	.endr
	addi 1,1,80
	blr
	endfn alist_polef

	/* IIR recurrence. Every output uses two preceding inputs and two
	 * preceding outputs. Products round independently before summing. */
	entry alist_iirf
	addi 7,7,15
	rlwinm. 7,7,31,17,28
	beqlr
	mtctr 7
	stwu 1,-64(1)
	.irp r,22,23,24,25,26,27,28,29,30,31
	stw \r,4*\r-64(1)
	.endr
	lwz 10,0(3)
	clrlwi 9,9,8
	add 9,9,10
	addi 3,3,96
	add 5,3,5
	addi 5,5,-2
	cmpwi 4,0
	li 22,0
	li 23,0
	li 24,0
	li 25,0
	bne .LiirCoeffs
	lha 22,4(9)
	lha 23,6(9)
	lha 24,8(9)
	lha 25,10(9)
.LiirCoeffs:
	lha 26,0(8)
	lha 27,2(8)
	lha 28,16(8)
	lha 29,18(8)
.LiirStep:
	clrlwi 6,6,20
	lhax 30,3,6
	mullw 10,29,22
	mullw 11,28,23
	mullw 12,26,24
	mullw 7,27,25
	mullw 8,26,30
	.irp r,10,11,12,7,8
	addi \r,\r,0x4000
	srawi \r,\r,15
	.endr
	add 10,10,11
	add 12,12,7
	add 10,10,10
	add 12,12,8
	mr 22,23
	add 23,10,12
	mr 24,25
	mr 25,30
	extsh 23,23
	sthu 23,2(5)
	addi 6,6,2
	bdnz .LiirStep
	sth 22,4(9)
	sth 23,6(9)
	sth 24,8(9)
	sth 25,10(9)
	.irp r,22,23,24,25,26,27,28,29,30,31
	lwz \r,4*\r-64(1)
	.endr
	addi 1,1,64
	blr
	endfn alist_iirf

	/* Linear, GoldenEye and exponential envelopes share the mixing loop.
	 * Stack arguments follow the eight integer argument registers. */
	entry alist_envmix_lin
	mr 0,10
	mr 10,9
	mr 9,8
	mr 8,7
	mr 7,6
	mr 6,5
	li 5,1
	li 11,0
	addi 12,1,8
	b .LrampSetup
	endfn alist_envmix_lin

	entry alist_envmix_ge
	li 11,1
	b .LwithAux
	endfn alist_envmix_ge
	entry alist_envmix_exp
	li 11,2
.LwithAux:
	lwz 0,8(1)
	addi 12,1,12
.LrampSetup:
	stwu 1,-160(1)
	.irp r,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31
	stw \r,4*\r-40(1)
	.endr
	mr 31,11
	clrlwi 14,0,16
	lwz 15,0(12)
	lwz 16,4(12)
	lwz 17,8(12)
	lwz 18,12(12)
	lwz 19,16(12)
	lwz 20,20(12)
	lwz 11,0(3)
	add 20,11,20
	addi 3,3,94
	.irp r,6,7,8,9,10
	add \r,\r,3
	.endr
	cmpwi 4,0
	beq .LresumeRamp
	extsh 15,15
	extsh 16,16
	lha 21,0(17)
	lha 22,2(17)
	lhz 23,0(18)
	lhz 24,2(18)
	lwz 27,0(19)
	lwz 28,4(19)
	mullw 29,21,27
	mullw 30,22,28
	.irp r,21,22,23,24
	slwi \r,\r,16
	.endr
	/* Signed division by eight rounds toward zero. */
	srawi 25,27,3
	addze 25,25
	srawi 26,28,3
	addze 26,26
	b .LrampCount
.LresumeRamp:
	lha 16,0(20)
	lha 15,4(20)
	lwz 23,8(20)
	lwz 24,12(20)
	lwz 25,16(20)
	lwz 26,20(20)
	lwz 21,32(20)
	lwz 22,36(20)
	cmpwi 31,0
	bne .LresumeFull
	clrrwi 23,23,16
	clrrwi 24,24,16
	b .LrampCount
.LresumeFull:
	mr 27,25
	mr 28,26
	lwz 29,24(20)
	lwz 30,28(20)
.LrampCount:
	/* Blocks of eight go as pairs of floats if the buffers in use are the
	 * same or whole lines of 16 bytes apart. r17 says so, r18 whether
	 * f0 and f2 hold the gains of a volume that has settled. */
	xor 11,6,10
	xor 12,7,10
	or 11,11,12
	cmpwi 6,5,0
	beq 6,1f
	xor 12,8,10
	or 11,11,12
	xor 12,9,10
	or 11,11,12
1:	addi 12,10,2
	clrlwi 11,11,28
	clrlwi 12,12,30
	or 11,11,12
	cntlzw 17,11
	srwi 17,17,5
	li 18,0
	lis 11,0x3080			/* 2^-30 */
	sth 15,8(1)
	sth 16,10(1)
	stw 11,12(1)
	qload 9,8,1,0,7
	lfs 8,12(1)
	pair_math 12,9,9,8		/* dry and wet */
	cmpwi 31,2
	beq .Lexponential
	srwi. 14,14,1
	beq .LsaveRamp
	cmpwi 17,0
	srwi 17,14,3
	beq 1f
	cmpwi 17,0
	beq 1f
	clrlwi 14,14,29
	mflr 19
2:	bl .LrampPairs
	addic. 17,17,-1
	bne 2b
	mtlr 19
	cmpwi 14,0
	beq .LsaveRamp
1:	mtctr 14
	b .LrampSample
.Lexponential:
	addi 14,14,15
	srwi. 14,14,4
	beq .LsaveRamp
	subf 25,21,23
	subf 26,22,24

	.macro exponent value,step,rate,seq
	cmpwi \step,0
	beq 1f
	mulhw 11,\seq,\rate
	mullw \seq,\seq,\rate
	srwi \seq,\seq,16
	rlwimi \seq,11,16,0,15
	/* Subtract at double width before the arithmetic shift. */
	srawi 11,\seq,31
	srawi 12,\value,31
	subfc \step,\value,\seq
	subfe 11,12,11
	srwi \step,\step,3
	rlwimi \step,11,29,0,2
1:
	.endm
.LrampBlock:
	exponent 21,25,27,29
	exponent 22,26,28,30
	cmpwi 17,0
	beq 1f
	mflr 19
	bl .LrampPairs
	mtlr 19
	addic. 14,14,-1
	bne .LrampBlock
	b .LsaveRamp
1:	li 11,8
	mtctr 11

	/* A signed overflow crosses the target in the step direction. */
	.macro advance value,step,target
	cmpwi \step,0
	add 11,\value,\step
	bgt 1f
	cmpw 11,\value
	bgt 2f
	cmpw 11,\target
	ble 2f
	b 3f
1:	cmpw 11,\value
	blt 2f
	cmpw 11,\target
	blt 3f
2:	mr 11,\target
	li \step,0
3:	mr \value,11
	.endm

	.macro send base,vol,gain
	srawi 11,\vol,16
	mullw 11,11,\gain
	addi 11,11,16384
	srawi 11,11,15
	cmpwi 11,32767
	ble 1f
	li 11,32767
1:	mullw 11,11,3
	lhau 12,2(\base)
	srawi 11,11,15
	add 11,11,12
	clamp 11,4
	sth 11,0(\base)
	.endm
.LrampSample:
	advance 21,25,23
	advance 22,26,24
	lhau 3,2(10)
	send 6,21,15
	send 7,22,15
	cmpwi 5,0
	beq .LdryOnly
	send 8,21,16
	send 9,22,16
.LdryOnly:
	bdnz .LrampSample
	cmpwi 31,2
	bne .LsaveRamp
	addic. 14,14,-1
	bne .LrampBlock
.LsaveRamp:
	sth 16,0(20)
	sth 15,4(20)
	stw 21,32(20)
	stw 22,36(20)
	cmpwi 31,2
	bne .LsaveLinear
	stw 27,16(20)
	stw 28,20(20)
	stw 29,24(20)
	stw 30,28(20)
	b .LsaveTargets
.LsaveLinear:
	stw 25,16(20)
	stw 26,20(20)
	cmpwi 31,0
	bne .LsaveTargets
	srwi 23,23,16
	srwi 24,24,16
	sth 23,8(20)
	sth 24,12(20)
	b .LrampReturn
.LsaveTargets:
	stw 23,8(20)
	stw 24,12(20)
.LrampReturn:
	.irp r,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31
	lwz \r,4*\r-40(1)
	.endr
	addi 1,1,160
	blr

	/* Eight samples. Keeps r14 to r17 and r19. A settled volume stays. */
.LrampPairs:
	or. 11,25,26
	bne .Lramping
	cmpwi 18,0
	bne .Lsettled
	li 18,1
	mr 21,23
	mr 22,24
	srwi 11,23,16
	srwi 12,24,16
	sth 11,96(1)
	sth 12,98(1)
	qload 8,96,1,0,7
	pair_math 12,0,8,9
	pair_math 13,2,8,9		/* ps_muls1 */
.Lsettled:
	.irp o,2,10
	qload 3,\o,10,0,7
	qload 4,\o+4,10,0,7
	channels 6,\o,0,14
	channels 7,\o,0,15
	beq 6,1f
	channels 8,\o,2,14
	channels 9,\o,2,15
1:
	.endr
.LpairsNext:
	.irp r,6,7,8,9,10
	addi \r,\r,16
	.endr
	blr
.Lramping:
	li 0,8
	addi 12,1,94
	mtctr 0
4:	advance 21,25,23
	srwi 0,21,16
	advance 22,26,24
	srwi 11,22,16
	sthu 0,2(12)
	sth 11,16(12)
	bdnz 4b
	.macro ramped base,offset,gain
	qload 5,\offset,\base,0,7
	pair_math 29,5,3,\gain,5	/* ps_madd */
	qstore 5,\offset,\base,7
	.endm
	.irp n,0,1,2,3
	qload 8,96+4*\n,1,0,7
	qload 7,112+4*\n,1,0,7
	qload 3,2+4*\n,10,0,7
	pair_math 12,0,8,9
	pair_math 12,1,7,9
	ramped 6,2+4*\n,0
	ramped 7,2+4*\n,1
	beq 6,1f
	pair_math 13,2,8,9
	pair_math 13,4,7,9
	ramped 8,2+4*\n,2
	ramped 9,2+4*\n,4
1:
	.endr
	b .LpairsNext
	endfn alist_envmix_exp
#endif
