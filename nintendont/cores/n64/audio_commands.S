/* Mupen64Plus RSP HLE alist_audio.c, Copyright Bobby Smiles (2014),
 * Richard Goedeken (2009) and Hacktarux (2002). GPL-2.0-or-later.
 * Broadway EABI. alist_audio.c checks the offsets and flag values.
 */
#ifndef AFTERGLOW_PORTABLE
	.set DMEM_BASE,0x5c0
	.set SEGMENTS,4192
	.set INPUT,4256
	.set OUTPUT,4258
	.set COUNT,4260
	.set DRY_R,4262
	.set WET_L,4264
	.set WET_R,4266
	.set DRY,4268
	.set WET,4270
	.set VOL,4272
	.set TARGET,4276
	.set RATE,4280
	.set LOOP_ADDR,4288
	.set TABLE,4292

	.macro callbacks env
	.long .Lnoop,.Ladpcm,.Lclear,\env,.Lload,.Lresample,.Lsave,.Lsegment
	.long .Lsetbuf,.Lsetvol,.Lmove,.Lbook,.Lmix,.Linterleave,.Lpole,.Lloop
	.endm
	.section .rodata
	.balign 4
.Lstandard:
	callbacks .Lenv_exp
.Lgoldeneye:
	callbacks .Lenv_ge

	.text
	.globl alist_process_audio
	.type alist_process_audio,@function
alist_process_audio:
	lis 4,.Lstandard@ha
	addi 4,4,.Lstandard@l
	b .Lstart
	.size alist_process_audio,.-alist_process_audio
	.globl alist_process_audio_ge,alist_process_audio_bc
	.type alist_process_audio_ge,@function
	.type alist_process_audio_bc,@function
alist_process_audio_ge:
alist_process_audio_bc:
	lis 4,.Lgoldeneye@ha
	addi 4,4,.Lgoldeneye@l
.Lstart:
	mflr 0
	stwu 1,-32(1)
	stw 0,36(1)
	stw 3,24(1)
	li 5,16
	li 6,0
	.irp i,0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15
	stw 6,SEGMENTS+4*\i(3)
	.endr
	bl alist_process
	lwz 0,36(1)
	lwz 3,24(1)
	li 4,0x200
	addi 1,1,32
	mtlr 0
	b rsp_break
	.size alist_process_audio_bc,.-alist_process_audio_bc
	.size alist_process_audio_ge,.-alist_process_audio_ge

	/* Command callbacks receive r3 = hle, r4 = w1, r5 = w2. Resolve the
	 * segmented address in r11, retaining r3 and r4 even across warnings. */
	.macro resolve
	rlwinm 12,5,10,24,29
	cmplwi 12,64
	bge 1f
	add 12,3,12
	clrlwi 11,5,8
	lwz 12,SEGMENTS(12)
	add 11,11,12
	b 2f
1:	mflr 0
	bl .Lbad_address
	mtlr 0
2:
	.endm
.Lbad_address:
	stwu 1,-48(1)
	stw 0,32(1)
	mflr 0
	stw 0,52(1)
	stw 3,36(1)
	stw 4,40(1)
	mr 4,5
	addi 5,3,SEGMENTS
	li 6,16
	bl alist_get_address
	lwz 0,52(1)
	mr 11,3
	lwz 3,36(1)
	lwz 4,40(1)
	mtlr 0
	lwz 0,32(1)
	addi 1,1,48
	blr

	/* Convert aligned lengths back to the unsigned 16-bit API. */
	.macro aligned reg,bits
	addi \reg,\reg,(1<<\bits)-1
	rlwinm \reg,\reg,0,16,31-\bits
	.endm
	.macro dmem reg,source
	addi \reg,\source,DMEM_BASE
	clrlwi \reg,\reg,16
	.endm

.Lnoop:
	blr
.Lclear:
	andi. 5,5,4095
	beqlr
	dmem 4,4
	aligned 5,4
	b alist_clear
.Lsegment:
	mr 4,5
	addi 5,3,SEGMENTS
	li 6,16
	b alist_set_address
.Lloop:
	resolve
	stw 11,LOOP_ADDR(3)
	blr

	.macro transfer offset,handler
	resolve
	lhz 6,COUNT(3)
	cmpwi 6,0
	beqlr
	lhz 4,\offset(3)
	mr 5,11
	b \handler
	.endm
.Lload:
	transfer INPUT,alist_load
.Lsave:
	transfer OUTPUT,alist_save
.Lbook:
	resolve
	clrlwi 6,4,16
	addi 6,6,7
	rlwinm 6,6,31,16,29     /* align(count,8) / 2 may reach 32768 */
	lwz 4,0(3)
	addi 3,3,TABLE
	clrlwi 5,11,8
	b load_u16
.Lmove:
	clrlwi. 6,5,16
	beqlr
	srwi 7,5,16
	dmem 5,4
	dmem 4,7
	aligned 6,4
	b alist_move
.Lmix:
	lhz 6,COUNT(3)
	cmpwi 6,0
	beqlr
	extsh 7,4
	dmem 4,5
	srwi 5,5,16
	dmem 5,5
	aligned 6,5
	b alist_mix
.Linterleave:
	lhz 7,COUNT(3)
	cmpwi 7,0
	beqlr
	lhz 4,OUTPUT(3)
	dmem 6,5
	srwi 5,5,16
	dmem 5,5
	aligned 7,4
	b alist_interleave

.Lsetbuf:
	andis. 6,4,8
	srwi 7,5,16
	addi 4,4,DMEM_BASE
	addi 7,7,DMEM_BASE
	bne .Lsetaux
	sth 4,INPUT(3)
	sth 7,OUTPUT(3)
	sth 5,COUNT(3)
	blr
.Lsetaux:
	addi 5,5,DMEM_BASE
	sth 4,DRY_R(3)
	sth 7,WET_L(3)
	sth 5,WET_R(3)
	blr

.Lsetvol:
	andis. 6,4,8
	bne .Lsetgain
	rlwinm 7,4,16,30,30
	xori 7,7,2
	add 8,3,7
	andis. 6,4,4
	beq .Lsetrate
	sth 4,VOL(8)
	blr
.Lsetrate:
	sth 4,TARGET(8)
	add 8,8,7
	stw 5,RATE(8)
	blr
.Lsetgain:
	sth 4,DRY(3)
	sth 5,WET(3)
	blr

.Lresample:
	resolve
	lhz 6,OUTPUT(3)
	lhz 7,INPUT(3)
	lhz 8,COUNT(3)
	rlwinm 9,4,1,15,30
	rlwinm 5,4,15,31,31
	rlwinm 4,4,16,31,31
	aligned 8,4
	mr 10,11
	b alist_resample
.Lpole:
	resolve
	lhz 7,COUNT(3)
	cmpwi 7,0
	beqlr
	clrlwi 8,4,16
	rlwinm 4,4,16,31,31
	lhz 5,OUTPUT(3)
	lhz 6,INPUT(3)
	aligned 7,4
	addi 9,3,TABLE
	mr 10,11
	b alist_polef

.Ladpcm:
	resolve
	mflr 0
	stwu 1,-32(1)
	stw 0,36(1)
	lwz 12,LOOP_ADDR(3)
	lhz 7,OUTPUT(3)
	lhz 8,INPUT(3)
	lhz 9,COUNT(3)
	addi 10,3,TABLE
	rlwinm 5,4,15,31,31
	rlwinm 4,4,16,31,31
	li 6,0
	aligned 9,5
	stw 12,8(1)
	stw 11,12(1)
	bl alist_adpcm
	lwz 0,36(1)
	addi 1,1,32
	mtlr 0
	blr

	.macro env handler
	resolve
	mflr 0
	stwu 1,-48(1)
	stw 0,52(1)
	rlwinm 5,4,13,31,31
	rlwinm 4,4,16,31,31
	lhz 6,OUTPUT(3)
	lhz 7,DRY_R(3)
	lhz 8,WET_L(3)
	lhz 9,WET_R(3)
	lhz 10,INPUT(3)
	lhz 12,COUNT(3)
	stw 11,32(1)
	lha 11,DRY(3)
	stw 12,8(1)
	lha 12,WET(3)
	stw 11,12(1)
	stw 12,16(1)
	addi 11,3,VOL
	addi 12,3,TARGET
	addi 0,3,RATE
	stw 11,20(1)
	stw 12,24(1)
	stw 0,28(1)
	bl \handler
	lwz 0,52(1)
	addi 1,1,48
	mtlr 0
	blr
	.endm
.Lenv_exp:
	env alist_envmix_exp
.Lenv_ge:
	env alist_envmix_ge
#endif
