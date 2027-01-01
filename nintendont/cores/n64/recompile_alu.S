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
	clrlwi \known,\known,31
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
	assign 16,1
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
	bl isRegisterNarrow
	cmpwi 3,0
	beq .Lwide\op
	source 21,29,30,28
	assign 16,1
	clrlwi 6,31,16
	\logic 30,30,6
	record 30
	mr 7,3
	lis 3,(\opcode)
	rlwimi 3,29,21,6,10
	rlwimi 3,7,16,11,15
	rlwimi 3,31,0,16,31
	bl set_next_dst
	finish \op
.Lwide\op:
	rlwinm 3,31,11,27,31
	li 4,0
	bl ag_map64
	mr 29,3
	mr 26,4
	rlwinm. 6,31,16,22,26
	beq 1f
	add 6,6,25
	lwz 28,20(6)
	clrlwi 28,28,31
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

	.macro both_known second=24
	cmpwi 28,0
	beq 1f
	addic 6,\second,-1
	subfe 28,6,\second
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

	/* Save the mapped halves and the source descriptor. The guest zero
	 * register has a virtual constant zero even after discard writes. */
	.macro input64 shift,hi,lo,ptr,known
	rlwinm 3,31,(32-\shift),27,31
	li 4,0
	bl ag_map64
	mr \hi,3
	mr \lo,4
	rlwinm. \ptr,31,(37-\shift),22,26
	li \known,1
	beq 1f
	add \ptr,\ptr,25
	lwz \known,20(\ptr)
	clrlwi \known,\known,31
1:
	.endm

	.macro value64 ptr,hi,lo
	cmpwi \ptr,0
	beq 1f
	lwz \hi,24(\ptr)
	lwz \lo,28(\ptr)
	b 2f
1:	li \hi,0
	li \lo,0
2:
	.endm

	/* ag_map64 invalidates a destination's constant flag, leaving its
	 * value intact. Capture source flags first so rd can alias rs or rt. */
	.macro dest64 shift
	rlwinm 3,31,(32-\shift),27,31
	li 4,1
	bl ag_map64
	rlwinm 12,31,(37-\shift),22,26
	add 12,12,25
	stw 28,20(12)
	.endm

	.macro binary64 op,logic=none,func=0
	entry \op
	.ifnc \logic,none
	rlwinm 3,31,11,27,31
	bl isRegisterNarrow
	mr 30,3
	rlwinm 3,31,16,27,31
	bl isRegisterNarrow
	and. 3,3,30
	beq .Lwide\op
	source 21,29,30,28
	source 16,26,23,24
	both_known
	assign 11,1
	\logic 30,30,23
	record 30
	lis 7,0x7c00
	ori 7,7,\func
	rlwimi 7,29,21,6,10
	rlwimi 7,3,16,11,15
	rlwimi 7,26,11,16,20
	mr 3,7
	bl set_next_dst
	finish \op
.Lwide\op:
	.endif
	.ifc \op,DADDU
	/* A move is an ADDU, if that is enough. */
	rlwinm 3,31,11,27,31
	rlwinm 4,31,16,27,31
	cmpwi 3,0
	cmpwi 1,4,0
	cror 2,2,6
	or 3,3,4
	bne 1f
	bl isRegisterNarrow
	cmpwi 3,0
	beq 1f
	mr 3,31
	lwz 0,52(1)
	lmw 23,12(1)
	mtlr 0
	addi 1,1,48
	b ag_convert_ADDU
1:
	.endif
	input64 21,29,30,27,28
	input64 16,26,23,11,24
	both_known
	mr 24,11
	dest64 11
	value64 27,6,7
	value64 24,8,9
	lis 10,0x7c00
	.ifnc \logic,none
	\logic 6,6,8
	\logic 7,7,9
	ori 10,10,\func
	mr 11,10
	rlwimi 10,29,21,6,10
	rlwimi 11,30,21,6,10
	rlwimi 10,3,16,11,15
	rlwimi 11,4,16,11,15
	rlwimi 10,26,11,16,20
	rlwimi 11,23,11,16,20
	.else
	/* Addition/subtraction emits the carry producer (low half) first. */
	ori 11,10,(\func+0x100)
	ori 10,10,\func
	rlwimi 10,4,21,6,10
	rlwimi 11,3,21,6,10
	.ifc \op,DADDU
	addc 7,7,9
	adde 6,6,8
	rlwimi 10,30,16,11,15
	rlwimi 11,29,16,11,15
	rlwimi 10,23,11,16,20
	rlwimi 11,26,11,16,20
	.else
	subfc 7,9,7
	subfe 6,8,6
	rlwimi 10,23,16,11,15
	rlwimi 11,26,16,11,15
	rlwimi 10,30,11,16,20
	rlwimi 11,29,11,16,20
	.endif
	.endif
	stw 6,24(12)
	stw 7,28(12)
	mr 3,10
	mr 4,11
	bl ag_emit_pair
	finish \op
	.endm
	binary64 AND,and,0x038
	binary64 OR,or,0x378
	binary64 XOR,xor,0x278
	binary64 NOR,nor,0x0f8
	binary64 DADDU,none,0x014
	binary64 DSUBU,none,0x010

	.globl ag_convert_DADDIU
	.type ag_convert_DADDIU,@function
ag_convert_DADDIU:
	rlwinm. 0,3,11,27,31		/* loads a number? */
	beq ag_convert_ADDIU
	b .Ldaddiu
	.size ag_convert_DADDIU,.-ag_convert_DADDIU
	entry daddiu_wide
	input64 21,29,30,27,28
	dest64 16
	value64 27,6,7
	extsh 8,31
	srawi 9,8,31
	addc 7,7,8
	adde 6,6,9
	stw 6,24(12)
	stw 7,28(12)
	lis 10,0x3000
	rlwimi 10,4,21,6,10
	rlwimi 10,30,16,11,15
	rlwimi 10,31,0,16,31
	/* ADDZE or ADDME selected by the sign of the immediate. */
	lis 4,0x7c00
	ori 4,4,0x194
	rlwimi 4,9,0,25,25
	rlwimi 4,3,21,6,10
	rlwimi 4,29,16,11,15
	mr 3,10
	bl ag_emit_pair
	finish daddiu_wide
	.set .Ldaddiu,ag_convert_daddiu_wide

	/* Keep the converter's word comparisons and allocation order.
	 * SLT reserves a temporary before the sources, SLTI after the
	 * destination. Unsigned comparisons instead use the carry bit. */
	.macro compare op,imm,unsigned
	entry \op
	.if !\imm && !\unsigned
	bl mapRegisterTemp
	mr 24,3
	.endif
	source 21,29,30,28
	.if \imm
	assign 16,1
	.if \unsigned
	clrlwi 23,31,16
	.else
	extsh 23,31
	.endif
	.else
	source 16,26,23,27
	both_known 27
	assign 11,1
	.endif
	.if \unsigned
	cmplw 30,23
	.else
	cmpw 30,23
	.endif
	mfcr 6
	srwi 6,6,31
	li 7,0
	stw 6,28(27)
	stw 7,24(27)
	.if \unsigned
	/* NOT r0,rs then ADDC/ADDIC and ADDZE rd,r31. */
	lis 5,0x7c1f
	ori 5,5,0x194
	rlwimi 5,3,21,6,10
	lis 3,0x7c00
	ori 3,3,0x0f8
	rlwimi 3,29,21,6,10
	rlwimi 3,29,11,16,20
	.if \imm
	lis 4,0x3000
	rlwimi 4,31,0,16,31
	.else
	lis 4,0x7c00
	ori 4,4,0x014
	rlwimi 4,26,11,16,20
	.endif
	bl ag_emit_triple
	.else
	mr 28,3
	.if \imm
	bl mapRegisterTemp
	mr 24,3
	lis 3,0x2c00
	rlwimi 3,31,0,16,31
	.else
	lis 3,0x7c00
	rlwimi 3,26,11,16,20
	.endif
	rlwimi 3,29,16,11,15
	lis 4,0x7c00
	ori 4,4,0x026
	rlwimi 4,24,21,6,10
	lis 5,0x5400
	ori 5,5,0x0ffe
	rlwimi 5,24,21,6,10
	rlwimi 5,28,16,11,15
	bl ag_emit_triple
	mr 3,24
	bl unmapRegisterTemp
	.endif
	finish \op
	.endm
	compare SLT,0,0
	compare SLTU,0,1
	compare SLTI,1,0
	compare SLTIU,1,1

	/* Shift by 0..31 across the two halves. Keep the order of writes for
	 * rt == rd: consume the crossing bits before changing their source. */
	.macro dshift op
	entry \op
	input64 16,29,30,27,28
	dest64 11
	value64 27,6,7
	rlwinm. 9,31,26,27,31
	beq 3f
	subfic 8,9,32
	.ifc \op,DSRL
	slw 10,6,8
	srw 7,7,9
	srw 6,6,9
	or 7,7,10
	.else
	/* The legacy DSRA converter records a left shift in its constant
	 * cache, despite emitting a right shift. Match the reference here. */
	srw 10,7,8
	slw 6,6,9
	slw 7,7,9
	or 6,6,10
	.endif
	stw 6,24(12)
	stw 7,28(12)
	.ifc \op,DSLL
	lis 10,0x5400
	rlwimi 10,9,11,16,20
	addi 6,8,-1
	rlwimi 10,6,1,26,30
	mr 5,10
	rlwimi 10,29,21,6,10
	rlwimi 10,3,16,11,15
	rlwimi 5,30,21,6,10
	rlwimi 5,4,16,11,15
	lis 4,0x5000
	ori 4,4,62
	rlwimi 4,30,21,6,10
	rlwimi 4,3,16,11,15
	rlwimi 4,9,11,16,20
	rlwimi 4,8,6,21,25
	.else
	lis 10,0x5400
	ori 10,10,62
	rlwimi 10,8,11,16,20
	rlwimi 10,9,6,21,25
	.ifc \op,DSRL
	mr 5,10
	.else
	lis 5,0x7c00
	ori 5,5,0x670
	rlwimi 5,9,11,16,20
	.endif
	rlwimi 5,29,21,6,10
	rlwimi 5,3,16,11,15
	rlwimi 10,30,21,6,10
	rlwimi 10,4,16,11,15
	lis 11,0x5000
	addi 6,9,-1
	rlwimi 11,29,21,6,10
	rlwimi 11,4,16,11,15
	rlwimi 11,8,11,16,20
	rlwimi 11,6,1,26,30
	mr 4,11
	.endif
	mr 3,10
	bl ag_emit_triple
	b 4f
3:	stw 6,24(12)
	stw 7,28(12)
	lis 10,0x7c00
	ori 10,10,0x378
	mr 11,10
	rlwimi 10,29,21,6,10
	rlwimi 10,3,16,11,15
	rlwimi 10,29,11,16,20
	rlwimi 11,30,21,6,10
	rlwimi 11,4,16,11,15
	rlwimi 11,30,11,16,20
	mr 3,10
	mr 4,11
	bl ag_emit_pair
4:	finish \op
	.endm
	dshift DSLL
	dshift DSRL
	dshift DSRA

	/* Shifts by 32..63 never propagate constant metadata in Wii64. */
	.macro dshift32 op
	entry \op
	rlwinm 3,31,16,27,31
	li 4,0
	bl ag_map64
	mr 29,3
	mr 30,4
	rlwinm 3,31,21,27,31
	.ifc \op,DSRA32
	bl mapRegisterNew
	lis 4,0x7c00
	ori 4,4,0x670
	rlwinm 9,31,26,27,31
	rlwimi 4,9,11,16,20
	rlwimi 4,29,21,6,10
	rlwimi 4,3,16,11,15
	mr 3,4
	bl set_next_dst
	.else
	li 4,1
	bl ag_map64
	rlwinm 9,31,26,27,31
	.ifc \op,DSLL32
	lis 10,0x5400
	subfic 8,9,31
	rlwimi 10,30,21,6,10
	rlwimi 10,3,16,11,15
	rlwimi 10,9,11,16,20
	rlwimi 10,8,1,26,30
	lis 11,0x3800
	rlwimi 11,4,21,6,10
	.else
	lis 10,0x5400
	ori 10,10,62
	neg 8,9
	rlwimi 10,8,11,16,20
	rlwimi 10,9,6,21,25
	lis 11,0x3800
	rlwimi 11,3,21,6,10
	rlwimi 10,29,21,6,10
	rlwimi 10,4,16,11,15
	.endif
	mr 3,10
	mr 4,11
	.ifc \op,DSRL32
	cmpwi 9,0
	beq 1f
	/* Shifted further the sign is clear. */
	bl set_next_dst
	rlwinm 3,31,21,27,31
	bl mapRegisterNew
	b 2f
1:	bl ag_emit_pair
2:
	.else
	bl ag_emit_pair
	.endif
	.endif
	finish \op
	.endm
	dshift32 DSLL32
	dshift32 DSRL32
	dshift32 DSRA32

	/* MIPS HI / LO occupy register cache slots 32 / 33. */
	.macro move_acc op,slot,to
	entry \op
	.if \to
	rlwinm 3,31,11,27,31
	.else
	li 3,\slot
	.endif
	bl isRegisterNarrow
	cmpwi 3,0
	beq .Lwide\op
	.if \to
	source 21,29,30,28
	li 3,\slot
	.else
	li 3,\slot
	bl mapRegister
	mr 29,3
	lwz 28,(\slot*32+20)(25)
	lwz 30,(\slot*32+28)(25)
	clrlwi 28,28,31
	rlwinm 3,31,21,27,31
	.endif
	mr 4,28
	li 5,1
	slwi 27,3,5
	add 27,25,27
	bl mapConstantNew
	record 30
	lis 7,0x7c00			/* mr */
	ori 7,7,0x378
	rlwimi 7,29,21,6,10
	rlwimi 7,3,16,11,15
	rlwimi 7,29,11,16,20
	mr 3,7
	bl set_next_dst
	finish \op
.Lwide\op:
	.if \to
	input64 21,29,30,27,28
	li 3,\slot
	li 4,1
	bl ag_map64
	addi 12,25,(\slot*32)
	stw 28,20(12)
	value64 27,6,7
	.else
	li 3,\slot
	li 4,0
	bl ag_map64
	mr 29,3
	mr 30,4
	lwz 28,(\slot*32+20)(25)
	dest64 11
	lwz 6,(\slot*32+24)(25)
	lwz 7,(\slot*32+28)(25)
	.endif
	stw 6,24(12)
	stw 7,28(12)
	/* Emit the low half first, matching the compiler's original order. */
	lis 10,0x7c00
	ori 10,10,0x378
	mr 11,10
	rlwimi 10,30,21,6,10
	rlwimi 10,4,16,11,15
	rlwimi 10,30,11,16,20
	rlwimi 11,29,21,6,10
	rlwimi 11,3,16,11,15
	rlwimi 11,29,11,16,20
	mr 3,10
	mr 4,11
	bl ag_emit_pair
	finish \op
	.endm
	move_acc MFHI,32,0
	move_acc MTHI,32,1
	move_acc MFLO,33,0
	move_acc MTLO,33,1

	.macro acc_math op,divide,unsigned
	entry \op
	source 21,29,30,28
	source 16,26,23,24
	both_known
	li 3,33
	mr 4,28
	li 5,1
	bl mapConstantNew
	mr 27,3
	li 3,32
	mr 4,28
	li 5,1
	bl mapConstantNew
	.if \divide
	.if \unsigned
	divwu 7,30,23
	.else
	divw 7,30,23
	.endif
	cmpwi 23,0
	bne 1f
	.if \unsigned
	li 7,-1
	.else
	rlwinm 7,30,2,30,30
	addi 7,7,-1
	.endif
1:	mullw 8,7,23
	subf 8,8,30
	.else
	/* The C MULTU cache promotes signed longs to unsigned long long,
	 * yielding the same low 64 bits as a signed multiply. Generated
	 * guest code still uses MULHWU for its upper word. */
	mullw 7,30,23
	mulhw 8,30,23
	.endif
	srawi 9,7,31
	srawi 10,8,31
	stw 7,(33*32+28)(25)
	stw 9,(33*32+24)(25)
	stw 8,(32*32+28)(25)
	stw 10,(32*32+24)(25)
	.if !\divide
	rlwinm. 6,31,11,27,31
	beq 1f
	rlwinm. 6,31,16,27,31
	beq 1f
	.endif
	lis 6,0x7c00
	.if \divide
	ori 7,6,0x1d6
	ori 5,6,0x050
	ori 6,6,(0x3d6-\unsigned*0x40)
	rlwimi 5,3,21,6,10
	rlwimi 5,3,16,11,15
	rlwimi 5,29,11,16,20
	rlwimi 7,27,16,11,15
	.else
	ori 7,6,(0x096-\unsigned*0x80)
	ori 6,6,0x1d6
	rlwimi 7,29,16,11,15
	.endif
	rlwimi 6,29,16,11,15
	rlwimi 6,26,11,16,20
	rlwimi 7,26,11,16,20
	.if \divide
	rlwimi 6,27,21,6,10
	rlwimi 7,3,21,6,10
	mr 3,6
	mr 4,7
	bl ag_emit_triple
	/* Division by zero: -1, or 1 for a negative number with DIV */
	lis 3,0x2c80			/* cmpwi cr1,rt,0 */
	rlwimi 3,26,16,11,15
	.if \unsigned
	lis 4,0x4086		/* bne cr1,+2 */
	ori 4,4,0x0008
	lis 5,0x3800		/* li lo,-1 */
	ori 5,5,0xffff
	rlwimi 5,27,21,6,10
	bl ag_emit_triple
	.else
	lis 4,0x4086		/* bne cr1,+3 */
	ori 4,4,0x000c
	lis 5,0x5400		/* rlwinm lo,rs,2,30,30 */
	ori 5,5,0x17bc
	rlwimi 5,29,21,6,10
	rlwimi 5,27,16,11,15
	bl ag_emit_triple
	lis 3,0x3800		/* addi lo,lo,-1 */
	ori 3,3,0xffff
	rlwimi 3,27,21,6,10
	rlwimi 3,27,16,11,15
	bl set_next_dst
	.endif
	.else
	b 2f
1:	lis 6,0x3800
	lis 7,0x3800
2:	rlwimi 6,27,21,6,10
	rlwimi 7,3,21,6,10
	mr 3,6
	mr 4,7
	bl ag_emit_pair
	.endif
	finish \op
	.endm
	acc_math MULT,0,0
	acc_math MULTU,0,1
	acc_math DIV,1,0
	acc_math DIVU,1,1

	/* Variable 64-bit shifts generate both paths (0..31 and 32..63).
	 * The immediate branches below target words 6 and 11 respectively. */
	.macro variable64 op,right,arithmetic
	entry \op
	source 21,29,30,28
	bl mapRegisterTemp
	mr 26,3
	input64 16,23,24,27,11
	both_known 11
	dest64 11
	value64 27,6,7
	mr 31,3
	mr 27,4
	clrlwi 30,30,26
	subfic 8,30,32
	addi 9,30,-32
	.if \right
	slw 10,6,8
	srw 7,7,30
	or 7,7,10
	.if \arithmetic
	cmpwi 30,32
	blt 3f
	sraw 7,6,9
3:	sraw 6,6,30
	.else
	srw 10,6,9
	srw 6,6,30
	or 7,7,10
	.endif
	.else
	srw 10,7,8
	slw 6,6,30
	or 6,6,10
	slw 10,7,9
	slw 7,7,30
	or 6,6,10
	.endif
	stw 6,24(12)
	stw 7,28(12)
	bl ag_reserve_dshift
	/* CLRLWI temp,rs,26 ; ADDIC. r0,temp,-32 ; BLT +16 */
	lis 4,0x5400
	ori 4,4,0x6be
	rlwimi 4,29,21,6,10
	rlwimi 4,26,16,11,15
	lis 5,0x3400
	ori 5,5,0xffe0
	rlwimi 5,26,16,11,15
	lis 6,0x4180
	ori 6,6,16
	stw 4,0(3)
	stw 5,4(3)
	stw 6,8(3)
	/* Assign r28,r29 to the first and second destination halves.
	 * r30,r31 hold source halves in the same order. */
	.if \right
	mr 28,27
	mr 29,31
	mr 30,24
	mr 31,23
	.else
	mr 28,31
	mr 29,27
	mr 30,23
	mr 31,24
	.endif
	lis 4,0x7c00
	ori 4,4,(0x030+0x400*\right+0x200*\arithmetic)
	rlwimi 4,31,21,6,10
	rlwimi 4,28,16,11,15
	.if \arithmetic
	lis 5,0x7c00
	ori 5,5,0xfe70
	rlwimi 5,31,21,6,10
	rlwimi 5,29,16,11,15
	.else
	lis 5,0x3800
	rlwimi 5,29,21,6,10
	.endif
	lis 6,0x4800
	ori 6,6,24
	stw 4,12(3)
	stw 5,16(3)
	stw 6,20(3)
	lis 5,0x2000
	ori 5,5,32
	rlwimi 5,26,16,11,15
	lis 6,0x7c00
	ori 6,6,(0x030+0x400*\right)
	rlwimi 6,30,21,6,10
	rlwimi 6,28,16,11,15
	rlwimi 6,26,11,16,20
	lis 7,0x7c00
	ori 7,7,(0x430-0x400*\right)
	rlwimi 7,31,21,6,10
	rlwimi 4,29,16,11,15
	rlwimi 4,26,11,16,20
	lis 8,0x7c00
	ori 8,8,0x378
	rlwimi 8,28,21,6,10
	rlwimi 8,28,16,11,15
	stw 5,24(3)
	stw 6,28(3)
	stw 7,32(3)
	stw 4,36(3)
	stw 8,40(3)
	mr 3,26
	bl unmapRegisterTemp
	finish \op
	.endm
	variable64 DSLLV,0,0
	variable64 DSRLV,1,0
	variable64 DSRAV,1,1

	/* COP1 S/D conversion. fs and ft must be mapped before fd, which may
	 * overwrite either source. MUL's second source occupies the C field. */
	.macro fp_op op,func,binary
	.globl ag_convert_\op
	.type ag_convert_\op,@function
ag_convert_\op:
	stwu 1,-32(1)
	mflr 0
	stw 0,36(1)
	stmw 28,16(1)
	mr 31,3
	mr 30,4
	bl ag_genCheckFP
	rlwinm 3,31,21,27,31
	mr 4,30
	bl mapFPR
	mr 29,3
	.if \binary
	rlwinm 3,31,16,27,31
	mr 4,30
	bl mapFPR
	mr 28,3
	.endif
	rlwinm 3,31,26,27,31
	mr 4,30
	bl mapFPRNew
	.if \binary
	lis 4,0xec00
	rlwimi 4,30,28,3,3
	rlwimi 4,29,16,11,15
	.ifc \op,MUL_FP
	rlwimi 4,28,6,21,25
	.else
	rlwimi 4,28,11,16,20
	.endif
	.else
	lis 4,0xfc00
	rlwimi 4,29,11,16,20
	.endif
	rlwimi 4,3,21,6,10
	ori 3,4,(\func*2)
	bl set_next_dst
	lwz 0,36(1)
	lmw 28,16(1)
	mtlr 0
	addi 1,1,32
	li 3,0
	blr
	.size ag_convert_\op,.-ag_convert_\op
	.endm
	fp_op ADD_FP,21,1
	fp_op SUB_FP,20,1
	fp_op MUL_FP,25,1
	fp_op DIV_FP,18,1
	fp_op ABS_FP,264,0
	fp_op MOV_FP,72,0
	fp_op NEG_FP,40,0
#endif
