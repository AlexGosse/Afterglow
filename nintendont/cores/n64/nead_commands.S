/* Mupen64Plus RSP HLE alist_nead.c, GPL-2.0-or-later.
 * Copyright Bobby Smiles (2014), Richard Goedeken (2009), Hacktarux (2002).
 * NEAD decoder for Broadway. One frame holds the list state, outgoing
 * mixer arguments and the four halfword XORs for the envelope mixer.
 */
#ifndef AFTERGLOW_PORTABLE
	.set INPUT,4828
	.set OUTPUT,4830
	.set COUNT,4832
	.set VALUES,4834
	.set STEPS,4840
	.set LOOP,4848
	.set BOOK,4852
	.set FILTER_SIZE,5108
	.set LUT,5112

	.section .rodata
	.balign 4
.Labi_mk:
	.long .LSPNOOP,.LADPCM,.LCLEARBUFF,.LSPNOOP
	.long .LSPNOOP,.LRESAMPLE,.LSPNOOP,.LSEGMENT
	.long .LSETBUFF,.LSPNOOP,.LDMEMMOVE,.LLOADADPCM
	.long .LMIXER,.LINTERLEAVE_MK,.LPOLEF,.LSETLOOP
	.long .LNEAD_16,.LINTERL,.LENVSETUP1_MK,.LENVMIXER_MK
	.long .LLOADBUFF,.LSAVEBUFF,.LENVSETUP2,.LSPNOOP
	.long .LSPNOOP,.LSPNOOP,.LSPNOOP,.LSPNOOP
	.long .LSPNOOP,.LSPNOOP,.LSPNOOP,.LSPNOOP
.Labi_sf:
	.long .LSPNOOP,.LADPCM,.LCLEARBUFF,.LSPNOOP
	.long .LADDMIXER,.LRESAMPLE,.LRESAMPLE_ZOH,.LSPNOOP
	.long .LSETBUFF,.LSPNOOP,.LDMEMMOVE,.LLOADADPCM
	.long .LMIXER,.LINTERLEAVE_MK,.LPOLEF,.LSETLOOP
	.long .LNEAD_16,.LINTERL,.LENVSETUP1,.LENVMIXER
	.long .LLOADBUFF,.LSAVEBUFF,.LENVSETUP2,.LSPNOOP
	.long .LHILOGAIN,.LUNKNOWN,.LDUPLICATE,.LSPNOOP
	.long .LSPNOOP,.LSPNOOP,.LSPNOOP,.LSPNOOP
.Labi_sfj:
	.long .LSPNOOP,.LADPCM,.LCLEARBUFF,.LSPNOOP
	.long .LADDMIXER,.LRESAMPLE,.LRESAMPLE_ZOH,.LSPNOOP
	.long .LSETBUFF,.LSPNOOP,.LDMEMMOVE,.LLOADADPCM
	.long .LMIXER,.LINTERLEAVE_MK,.LPOLEF,.LSETLOOP
	.long .LNEAD_16,.LINTERL,.LENVSETUP1,.LENVMIXER
	.long .LLOADBUFF,.LSAVEBUFF,.LENVSETUP2,.LUNKNOWN
	.long .LHILOGAIN,.LUNKNOWN,.LDUPLICATE,.LSPNOOP
	.long .LSPNOOP,.LSPNOOP,.LSPNOOP,.LSPNOOP
.Labi_fz:
	.long .LUNKNOWN,.LADPCM,.LCLEARBUFF,.LSPNOOP
	.long .LADDMIXER,.LRESAMPLE,.LSPNOOP,.LSPNOOP
	.long .LSETBUFF,.LSPNOOP,.LDMEMMOVE,.LLOADADPCM
	.long .LMIXER,.LINTERLEAVE,.LSPNOOP,.LSETLOOP
	.long .LNEAD_16,.LINTERL,.LENVSETUP1,.LENVMIXER
	.long .LLOADBUFF,.LSAVEBUFF,.LENVSETUP2,.LUNKNOWN
	.long .LSPNOOP,.LUNKNOWN,.LDUPLICATE,.LSPNOOP
	.long .LSPNOOP,.LSPNOOP,.LSPNOOP,.LSPNOOP
.Labi_wrjb:
	.long .LSPNOOP,.LADPCM,.LCLEARBUFF,.LUNKNOWN
	.long .LADDMIXER,.LRESAMPLE,.LRESAMPLE_ZOH,.LSPNOOP
	.long .LSETBUFF,.LSPNOOP,.LDMEMMOVE,.LLOADADPCM
	.long .LMIXER,.LINTERLEAVE,.LSPNOOP,.LSETLOOP
	.long .LNEAD_16,.LINTERL,.LENVSETUP1,.LENVMIXER
	.long .LLOADBUFF,.LSAVEBUFF,.LENVSETUP2,.LUNKNOWN
	.long .LHILOGAIN,.LUNKNOWN,.LDUPLICATE,.LFILTER
	.long .LSPNOOP,.LSPNOOP,.LSPNOOP,.LSPNOOP
.Labi_ys:
	.long .LUNKNOWN,.LADPCM,.LCLEARBUFF,.LUNKNOWN
	.long .LADDMIXER,.LRESAMPLE,.LRESAMPLE_ZOH,.LFILTER
	.long .LSETBUFF,.LDUPLICATE,.LDMEMMOVE,.LLOADADPCM
	.long .LMIXER,.LINTERLEAVE,.LHILOGAIN,.LSETLOOP
	.long .LNEAD_16,.LINTERL,.LENVSETUP1,.LENVMIXER
	.long .LLOADBUFF,.LSAVEBUFF,.LENVSETUP2,.LUNKNOWN
.Labi_mm:
	.long .LUNKNOWN,.LADPCM,.LCLEARBUFF,.LSPNOOP
	.long .LADDMIXER,.LRESAMPLE,.LRESAMPLE_ZOH,.LFILTER
	.long .LSETBUFF,.LDUPLICATE,.LDMEMMOVE,.LLOADADPCM
	.long .LMIXER,.LINTERLEAVE,.LHILOGAIN,.LSETLOOP
	.long .LNEAD_16,.LINTERL,.LENVSETUP1,.LENVMIXER
	.long .LLOADBUFF,.LSAVEBUFF,.LENVSETUP2,.LUNKNOWN
.Labi_mmb:
	.long .LSPNOOP,.LADPCM,.LCLEARBUFF,.LSPNOOP
	.long .LADDMIXER,.LRESAMPLE,.LRESAMPLE_ZOH,.LFILTER
	.long .LSETBUFF,.LDUPLICATE,.LDMEMMOVE,.LLOADADPCM
	.long .LMIXER,.LINTERLEAVE,.LHILOGAIN,.LSETLOOP
	.long .LNEAD_16,.LINTERL,.LENVSETUP1,.LENVMIXER
	.long .LLOADBUFF,.LSAVEBUFF,.LENVSETUP2,.LUNKNOWN
.Lunknown_msg:
	.asciz "Unknown audio command %d: %08x %08x"
.Linvalid_msg:
	.asciz "Invalid ABI command %u"

	.text
	.macro entry suffix,table,limit
	.globl alist_process_nead_\suffix
	.type alist_process_nead_\suffix,@function
alist_process_nead_\suffix:
	lis 4,\table@ha
	addi 4,4,\table@l
	li 5,\limit
	b .Lstart
	.size alist_process_nead_\suffix,.-alist_process_nead_\suffix
	.endm
	entry mk,.Labi_mk,128
	entry sf,.Labi_sf,128
	entry sfj,.Labi_sfj,128
	entry fz,.Labi_fz,128
	entry wrjb,.Labi_wrjb,128
	entry ys,.Labi_ys,96
	entry 1080,.Labi_ys,96
	entry oot,.Labi_ys,96
	entry mm,.Labi_mm,96
	entry mmb,.Labi_mmb,96
	entry ac,.Labi_mm,96

	/* Preserve the host-forwarding boundary for incomplete microcodes.
	 * Fallbacks match the reference when the host declines the task. */
	.macro forward suffix,fallback
	.globl alist_process_nead_\suffix
	.type alist_process_nead_\suffix,@function
alist_process_nead_\suffix:
	mflr 0
	stwu 1,-16(1)
	stw 0,20(1)
	stw 3,8(1)
	lwz 3,84(3)
	bl HleForwardTask
	lwz 0,20(1)
	cmpwi 3,0
	lwz 3,8(1)
	mtlr 0
	addi 1,1,16
	beqlr
	li 4,0x200
	b \fallback
	.size alist_process_nead_\suffix,.-alist_process_nead_\suffix
	.endm
	forward mats,rsp_break
	forward efz,alist_process_nead_fz

.Lstart:
	mflr 0
	stwu 1,-64(1)
	stw 0,68(1)
	stmw 27,44(1)
	lwz 6,4(3)
	lwz 7,0(3)
	mr 27,3
	mr 28,4
	mr 29,5
	lwz 8,0xff0(6)
	lwz 9,0xff4(6)
	clrlwi 8,8,8
	add 30,7,8
	srwi. 31,9,3
	addi 30,30,-8
	beq .Ldone
.Ldispatch:
	lwzu 4,8(30)
	lwz 5,4(30)
	mr 3,27
	rlwinm 6,4,10,23,29
	cmplw 6,29
	bge .Linvalid
	lwzx 12,28,6
	mtctr 12
	bctr

.LSEGMENT:
.LSPNOOP:
.Lnext:
	addic. 31,31,-1
	bne .Ldispatch
.Ldone:
	mr 3,27
	lwz 0,68(1)
	lmw 27,44(1)
	li 4,0x200
	addi 1,1,64
	mtlr 0
	b rsp_break

.Linvalid:
	srwi 5,6,2
	lis 4,.Linvalid_msg@ha
	addi 4,4,.Linvalid_msg@l
	b .Lwarn
.LUNKNOWN:
	mr 7,5
	mr 6,4
	srwi 5,4,24
	lis 4,.Lunknown_msg@ha
	addi 4,4,.Lunknown_msg@l
.Lwarn:
	lwz 3,84(27)
	crclr 6
	bl HleWarnMessage
	b .Lnext

.LSETBUFF:
	srwi 6,5,16
	sth 4,INPUT(3)
	sth 6,OUTPUT(3)
	sth 5,COUNT(3)
	b .Lnext
.LSETLOOP:
	clrlwi 5,5,8
	stw 5,LOOP(3)
	b .Lnext
.LLOADADPCM:
	rlwinm 6,4,31,17,31
	lwz 4,0(3)
	clrlwi 5,5,8
	addi 3,3,BOOK
	bl load_u16
	b .Lnext

.LADPCM:
	lwz 11,LOOP(3)
	clrlwi 12,5,8
	lhz 9,COUNT(3)
	rlwinm 5,4,15,31,31
	rlwinm 6,4,14,31,31
	rlwinm 4,4,16,31,31
	lhz 7,OUTPUT(3)
	lhz 8,INPUT(3)
	addi 9,9,31
	addi 10,3,BOOK
	stw 11,8(1)
	stw 12,12(1)
	rlwinm 9,9,0,16,26
	bl alist_adpcm
	b .Lnext
.LCLEARBUFF:
	clrlwi. 5,5,20
	clrlwi 4,4,16
	beq .Lnext
	bl alist_clear
	b .Lnext
	.macro transfer fn
	rlwinm 6,4,20,20,31
	clrlwi 4,4,20
	clrlwi 5,5,8
	bl \fn
	b .Lnext
	.endm
.LLOADBUFF:
	transfer alist_load
.LSAVEBUFF:
	transfer alist_save
.LMIXER:
	extsh 7,4
	rlwinm 6,4,20,20,27
	clrlwi 4,5,16
	srwi 5,5,16
	bl alist_mix
	b .Lnext
.LADDMIXER:
	rlwinm 6,4,20,20,27
	clrlwi 4,5,16
	srwi 5,5,16
	bl alist_add
	b .Lnext

.LRESAMPLE:
	lhz 8,COUNT(3)
	clrlwi 10,5,8
	rlwinm 9,4,1,15,30
	rlwinm 4,4,16,31,31
	li 5,0
	lhz 6,OUTPUT(3)
	lhz 7,INPUT(3)
	addi 8,8,15
	rlwinm 8,8,0,16,27
	bl alist_resample
	b .Lnext
.LRESAMPLE_ZOH:
	clrlwi 8,5,16
	rlwinm 7,4,1,15,30
	lhz 4,OUTPUT(3)
	lhz 5,INPUT(3)
	lhz 6,COUNT(3)
	bl alist_resample_zoh
	b .Lnext
.LDMEMMOVE:
	clrlwi. 6,5,16
	srwi 7,5,16
	beq .Lnext
	addi 6,6,3
	clrlwi 5,4,16
	mr 4,7
	rlwinm 6,6,0,16,29
	bl alist_move
	b .Lnext

.LENVSETUP1_MK:
	li 6,0
	b .Lenvsetup
.LENVSETUP1:
	mr 6,4
.Lenvsetup:
	rlwinm 7,4,24,16,23
	sth 6,STEPS+4(3)
	sth 7,VALUES+4(3)
	stw 5,STEPS(3)
	b .Lnext
.LENVSETUP2:
	srwi 6,5,16
	sth 6,VALUES(3)
	sth 5,VALUES+2(3)
	b .Lnext

.LENVMIXER_MK:
	/* MK ignores the wet channel swap and both wet XOR bits. */
	rlwinm 4,4,0,30,26
.LENVMIXER:
	rlwinm 6,4,31,31,31
	clrlwi 7,4,31
	rlwinm 8,4,31,29,29
	rlwinm 9,4,31,30,30
	neg 6,6
	neg 7,7
	neg 8,8
	neg 9,9
	sth 6,24(1)
	sth 7,26(1)
	sth 8,28(1)
	sth 9,30(1)
	addi 6,3,VALUES
	addi 7,3,STEPS
	addi 8,1,24
	stw 6,8(1)
	stw 7,12(1)
	stw 8,16(1)
	rlwinm 9,4,20,20,27
	rlwinm 10,4,24,24,31
	rlwinm 4,4,28,31,31
	rlwinm 6,5,20,20,27
	rlwinm 7,5,28,20,27
	rlwinm 8,5,4,20,27
	rlwinm 5,5,12,20,27
	bl alist_envmix_nead
	b .Lnext

.LDUPLICATE:
	rlwinm 6,4,16,24,31
	clrlwi 7,4,16
	srwi 4,5,16
	mr 5,7
	bl alist_repeat64
	b .Lnext
.LINTERL:
	clrlwi 6,4,16
	clrlwi 4,5,16
	srwi 5,5,16
	bl alist_copy_every_other_sample
	b .Lnext
.LINTERLEAVE_MK:
	lhz 7,COUNT(3)
	lhz 4,OUTPUT(3)
	cmpwi 7,0
	beq .Lnext
	b .Linterleave
.LINTERLEAVE:
	rlwinm 7,4,20,20,27
	clrlwi 4,4,16
.Linterleave:
	clrlwi 6,5,16
	srwi 5,5,16
	bl alist_interleave
	b .Lnext
.LHILOGAIN:
	srwi 6,4,16
	clrlwi 7,4,20
	srwi 4,5,16
	extsb 6,6
	mr 5,7
	bl alist_multQ44
	b .Lnext
.LFILTER:
	rlwinm 6,4,16,24,31
	clrlwi 5,5,8
	cmplwi 6,1
	ble .Lrun_filter
	sth 4,FILTER_SIZE(3)
	stw 5,LUT(3)
	b .Lnext
.Lrun_filter:
	mr 6,5
	addi 8,5,16
	clrlwi 4,4,16
	lhz 5,FILTER_SIZE(3)
	addi 7,3,LUT
	stw 8,LUT+4(3)
	bl alist_filter
	b .Lnext
.LNEAD_16:
	rlwinm 7,4,16,24,31
	clrlwi 6,5,16
	clrlwi 8,4,16
	srwi 4,5,16
	mr 5,8
	bl alist_copy_blocks
	b .Lnext
.LPOLEF:
	lhz 7,COUNT(3)
	clrlwi 10,5,8
	cmpwi 7,0
	beq .Lnext
	clrlwi 8,4,16
	rlwinm 4,4,16,31,31
	lhz 5,OUTPUT(3)
	lhz 6,INPUT(3)
	addi 9,3,BOOK
	bl alist_polef
	b .Lnext
#endif
