/* Based on Mupen64Plus RSP HLE alist_naudio.c (GPL-2.0-or-later).
 * Copyright Bobby Smiles (2014), Richard Goedeken (2009), Hacktarux (2002).
 * Broadway EABI. alist_naudio.c validates offsets, flags and sample counts.
 */
#ifndef AFTERGLOW_PORTABLE
	.set BUF,0x4f0
	.set BUF2,0x660
	.set BYTES,0x170
	.set LEFT_D,0x9d0
	.set RIGHT_D,0xb40
	.set LEFT_W,0xcb0
	.set RIGHT_W,0xe20
	.set DRY,4548
	.set WET,4550
	.set VOL,4552
	.set TARGET,4556
	.set RATE,4560
	.set LOOP,4568
	.set BOOK,4572

	.section .rodata
	.macro table op0,op7,op8,op14
	.long \op0,.Ladpcm,.Lclear,.Lenv,.Lload,.Lresample,.Lsave,\op7
	.long \op8,.Lvol,.Lmove,.Lbook,.Lmix,.Linterleave,\op14,.Lloop
	.endm
	.balign 4
.Lstandard:
	table .Lnoop,.Lunknown,.Lunknown,.Lrate
.Ldk:
	table .Lnoop,.Lmix,.Lmix,.Lrate
.Lmp3:
	table .Loverload,.Ldecode,.Lnoop,.Lfilter
.Lmsg:
	.asciz "Unknown audio command %d: %08x %08x"

	.text
	.macro entry name,abi
	.globl \name
	.type \name,@function
\name:
	lis 4,\abi@ha
	addi 4,4,\abi@l
	b .Lstart
	.size \name,.-\name
	.endm
	entry alist_process_naudio,.Lstandard
	entry alist_process_naudio_bk,.Lstandard
	entry alist_process_naudio_dk,.Ldk
	entry alist_process_naudio_mp3,.Lmp3
	entry alist_process_naudio_cbfd,.Lmp3

.Lstart:
	mflr 0
	stwu 1,-16(1)
	stw 0,20(1)
	stw 3,8(1)
	li 5,16
	bl alist_process
	lwz 0,20(1)
	lwz 3,8(1)
	li 4,0x200
	addi 1,1,16
	mtlr 0
	b rsp_break

	/* Callbacks are passed hle, w1 and w2 in r3, r4 and r5. */
.Lnoop:
	blr
.Lunknown:
	lwz 3,84(3)
	mr 7,5
	srwi 5,4,24
	mr 6,4
	lis 4,.Lmsg@ha
	addi 4,4,.Lmsg@l
	crclr 6
	b HleWarnMessage
.Lrate:
	sth 5,RATE+6(3)
	blr
.Lloop:
	clrlwi 5,5,8
	stw 5,LOOP(3)
	blr
.Lvol:
	andis. 6,4,4
	beq .Lleft_rate
	andis. 6,4,2
	beq .Lright_rate
	srwi 6,5,16
	sth 4,VOL(3)
	sth 6,DRY(3)
	sth 5,WET(3)
	blr
.Lleft_rate:
	sth 4,TARGET(3)
	stw 5,RATE(3)
	blr
.Lright_rate:
	sth 4,TARGET+2(3)
	stw 5,RATE+4(3)
	blr

.Lclear:
	addi 4,4,BUF
	clrlwi 4,4,16
	clrlwi 5,5,20
	b alist_clear
.Lmove:
	srwi 7,5,16
	addi 6,5,3
	addi 5,4,BUF
	addi 4,7,BUF
	rlwinm 6,6,0,16,29
	clrlwi 5,5,16
	clrlwi 4,4,16
	b alist_move
.Lmix:
	extsh 7,4
	addi 4,5,BUF
	srwi 5,5,16
	addi 5,5,BUF
	clrlwi 4,4,16
	clrlwi 5,5,16
	li 6,BYTES
	b alist_mix
.Linterleave:
	li 4,BUF
	li 5,LEFT_D
	li 6,RIGHT_D
	li 7,BYTES
	b alist_interleave
.Loverload:
	clrlwi 4,4,20
	extsh 6,5
	srwi 7,5,16
	addi 4,4,BUF
	li 5,BYTES
	b alist_overload
.Ldecode:
	andi. 4,4,30
	clrlwi 5,5,8
	b mp3_task
	.macro transfer fn
	rlwinm 6,4,20,20,31
	clrlwi 4,4,20
	clrlwi 5,5,8
	addi 4,4,BUF
	b \fn
	.endm
.Lload:
	transfer alist_load
.Lsave:
	transfer alist_save
.Lbook:
	rlwinm 6,4,31,17,31
	lwz 4,0(3)
	addi 3,3,BOOK
	clrlwi 5,5,8
	b load_u16

.Lfilter:
	/* Both filters process in place. A zero coefficient pair selects POLEF. */
	lwz 11,BOOK(3)
	andis. 12,5,0xff00
	clrlwi 10,5,8
	clrlwi 8,4,16
	rlwinm 4,4,16,31,31
	li 5,BUF
	beq 1f
	li 5,BUF2
1:	cmpwi 11,0
	mr 6,5
	li 7,BYTES
	addi 9,3,BOOK
	bne 2f
	b alist_polef
2:	mr 8,9
	mr 9,10
	b alist_iirf

.Lresample:
	clrlwi 10,4,8
	andi. 12,5,3
	rlwinm 4,5,2,31,31
	rlwinm 7,5,30,20,31
	rlwinm 9,5,19,15,30
	li 5,0
	addi 7,7,BUF
	li 8,BYTES
	li 6,BUF
	beq 1f
	li 6,BUF2
1:	b alist_resample

.Ladpcm:
	mflr 0
	stwu 1,-16(1)
	stw 0,20(1)
	lwz 12,LOOP(3)
	clrlwi 11,4,8
	clrlwi 7,5,20
	rlwinm 8,5,20,28,31
	rlwinm 9,5,16,20,31
	rlwinm 4,5,4,31,31
	rlwinm 5,5,3,31,31
	addi 9,9,31
	addi 10,3,BOOK
	li 6,0
	addi 7,7,BUF
	addi 8,8,BUF
	clrrwi 9,9,5
	stw 12,8(1)
	stw 11,12(1)
	bl alist_adpcm
	lwz 0,20(1)
	addi 1,1,16
	mtlr 0
	blr

.Lenv:
	mflr 0
	stwu 1,-32(1)
	stw 0,36(1)
	sth 4,VOL+2(3)
	clrlwi 5,5,8
	lha 11,DRY(3)
	lha 12,WET(3)
	stw 5,28(1)
	rlwinm 4,4,16,31,31
	stw 11,8(1)
	stw 12,12(1)
	addi 11,3,VOL
	addi 12,3,TARGET
	addi 0,3,RATE
	li 5,LEFT_D
	li 6,RIGHT_D
	li 7,LEFT_W
	li 8,RIGHT_W
	li 9,BUF
	li 10,BYTES
	stw 11,16(1)
	stw 12,20(1)
	stw 0,24(1)
	bl alist_envmix_lin
	lwz 0,36(1)
	addi 1,1,32
	mtlr 0
	blr
#endif
