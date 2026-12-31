/* Wii64 integer opcode conversion after MIPS-to-PPC.c
 * Copyright (C) 2007-2010 Mike Slegeir. GPL-2.0-or-later.
 * Compile MIPS instructions into PPC words. Preserve the mapping order,
 * constant metadata and explicit r0 discard writes of each C handler. */
#ifndef AFTERGLOW_PORTABLE
	.text
	.macro entry op
	.globl ag_convert_\op
	.type ag_convert_\op,@function
ag_convert_\op:
	stwu 1,-48(1)
	mflr 0
	stw 0,52(1)
	stmw 23,12(1)
	mr 31,3
	lis 25,ag_gpr_cache@ha
	addi 25,25,ag_gpr_cache@l
	.endm
	.macro finish op
	lwz 0,52(1)
	lmw 23,12(1)
	mtlr 0
	addi 1,1,48
	li 3,0
	blr
	.size ag_convert_\op,.-ag_convert_\op
	.endm
	/* Register descriptors are 32 bytes each (Register-Cache.c).
	 * Read the compiler's cached value even if the known bit is clear. */
	.macro source shift,hw,value,known
	rlwinm 3,31,(32-\shift),27,31
	bl mapRegister
	mr \hw,3
	rlwinm. 6,31,(37-\shift),22,26
	beq 1f
	add 6,6,25
	lwz \value,28(6)
	lwz \known,20(6)
	b 2f
1:	li \value,0
	li \known,1
2:
	.endm
	.macro assign shift,signed
	rlwinm 3,31,(32-\shift),27,31
	mr 4,28
	li 5,\signed
	slwi 27,3,5
	add 27,25,27
	bl mapConstantNew
	.endm
	.macro record value
	srawi 6,\value,31
	stw 6,24(27)
	stw \value,28(27)
	.endm

	entry LUI
	li 28,1
	assign 16,1
	slwi 30,31,16
	record 30
	lis 7,0x3c00
	rlwimi 7,3,21,6,10
	rlwimi 7,31,0,16,31
	mr 3,7
	bl set_next_dst
	finish LUI

	entry ADDIU
	source 21,29,30,28
	assign 16,1
	extsh 6,31
	add 30,30,6
	record 30
	lis 7,0x3800
	rlwimi 7,3,21,6,10
	rlwimi 7,29,16,11,15
	rlwimi 7,31,0,16,31
	mr 3,7
	bl set_next_dst
	finish ADDIU

	entry ANDI
	source 21,29,30,28
	assign 16,0
	clrlwi 6,31,16
	and 30,30,6
	record 30
	lis 7,0x7000
	rlwimi 7,29,21,6,10
	rlwimi 7,3,16,11,15
	rlwimi 7,31,0,16,31
	mr 3,7
	bl set_next_dst
	finish ANDI

	.macro logical64 op,logic,opcode
	entry \op
	rlwinm 3,31,11,27,31
	li 4,0
	bl ag_map64
	mr 29,3
	mr 26,4
	rlwinm. 6,31,16,22,26
	beq 1f
	add 6,6,25
	lwz 28,20(6)
	lwz 30,24(6)
	lwz 23,28(6)
	b 2f
1:	li 28,1
	li 30,0
	li 23,0
2:	rlwinm 3,31,16,27,31
	li 4,1
	slwi 27,3,5
	add 27,27,25
	bl ag_map64
	clrlwi 6,31,16
	\logic 23,23,6
	stw 28,20(27)
	stw 30,24(27)
	stw 23,28(27)
	/* MR high followed by ORI/XORI low. */
	lis 7,0x7c00
	ori 7,7,0x378
	rlwimi 7,29,21,6,10
	rlwimi 7,3,16,11,15
	rlwimi 7,29,11,16,20
	lis 8,\opcode
	rlwimi 8,26,21,6,10
	rlwimi 8,4,16,11,15
	or 4,8,6
	mr 3,7
	bl ag_emit_pair
	finish \op
	.endm
	logical64 ORI,or,0x6000
	logical64 XORI,xor,0x6800

	.macro shift op,logic
	entry \op
	source 16,29,30,28
	assign 11,1
	rlwinm 9,31,26,27,31
	\logic 30,30,9
	record 30
	.ifc \op,SLL
	lis 7,0x5400
	subfic 8,9,31
	rlwimi 7,9,11,16,20
	rlwimi 7,8,1,26,30
	.endif
	.ifc \op,SRL
	lis 7,0x5400
	ori 7,7,62
	neg 8,9
	rlwimi 7,8,11,16,20
	rlwimi 7,9,6,21,25
	.endif
	.ifc \op,SRA
	lis 7,0x7c00
	ori 7,7,0x670
	rlwimi 7,9,11,16,20
	.endif
	rlwimi 7,29,21,6,10
	rlwimi 7,3,16,11,15
	mr 3,7
	bl set_next_dst
	finish \op
	.endm
	shift SLL,slw
	shift SRL,srw
	shift SRA,sraw

	.macro both_known
	cmpwi 28,0
	beq 1f
	addic 6,24,-1
	subfe 28,6,24
1:
	.endm

	.macro variable op,logic,func
	entry \op
	source 16,29,30,28
	source 21,26,23,24
	both_known
	assign 11,1
	clrlwi 23,23,27
	\logic 30,30,23
	record 30
	/* CLRLWI r0,rs,27 then a variable shift by r0. */
	lis 4,0x7c00
	ori 4,4,\func
	rlwimi 4,29,21,6,10
	rlwimi 4,3,16,11,15
	lis 3,0x5400
	ori 3,3,0x6fe
	rlwimi 3,26,21,6,10
	bl ag_emit_pair
	finish \op
	.endm
	variable SLLV,slw,0x030
	variable SRLV,srw,0x430
	variable SRAV,sraw,0x630

	.macro arithmetic op
	entry \op
	source 21,29,30,28
	source 16,26,23,24
	both_known
	assign 11,1
	lis 7,0x7c00
	rlwimi 7,3,21,6,10
	.ifc \op,ADDU
	add 30,30,23
	ori 7,7,0x214
	rlwimi 7,29,16,11,15
	rlwimi 7,26,11,16,20
	.else
	subf 30,23,30
	ori 7,7,0x050
	rlwimi 7,26,16,11,15
	rlwimi 7,29,11,16,20
	.endif
	record 30
	mr 3,7
	bl set_next_dst
	finish \op
	.endm
	arithmetic ADDU
	arithmetic SUBU
#endif
