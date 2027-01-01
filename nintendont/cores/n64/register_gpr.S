/* Wii64 GPR mapping and instruction emission after Register-Cache.c
 * Copyright (C) 2009, 2010 Mike Slegeir. GPL-2.0-or-later. */
#ifndef AFTERGLOW_PORTABLE
#include "pins.inc"
	.text
	.set next_age,1088
	.set free_regs,1092
	.macro begin name
	.globl \name
	.type \name,@function
\name:
	.endm
	.macro finish name
	.size \name,.-\name
	.endm
	.macro pool reg
	lis \reg,ag_gpr_cache@ha
	addi \reg,\reg,ag_gpr_cache@l
	.endm
	.macro slot
	pool 7
	slwi 8,3,5
	add 8,7,8
	.endm
	.macro save
	stwu 1,-32(1)
	mflr 0
	stw 0,36(1)
	stmw 28,16(1)
	.endm
	.macro resume
	lwz 0,36(1)
	lmw 28,16(1)
	mtlr 0
	addi 1,1,32
	blr
	.endm
	.macro const_srawi reg		/* srawi 0,0,31 */
	lis \reg,0x7c00
	ori \reg,\reg,0xfe70
	.endm
	.macro const_mr reg		/* mr 0,0 */
	lis \reg,0x7c00
	ori \reg,\reg,0x0378
	.endm
	.macro touch
	lwz 9,next_age(7)
	stw 9,16(8)
	addi 9,9,1
	stw 9,next_age(7)
	.endm

	/* Not equal if register \reg needs more than its lower half, see
	 * ag_wide_regs in Register-Cache.h. \bit becomes the bit's number. */
	.macro test_wide reg,bit,tmp
	srwi \bit,\reg,5
	lis \tmp,ag_wide_regs@ha
	neg \bit,\bit
	lwz \tmp,ag_wide_regs@l(\tmp)
	andc \bit,\reg,\bit
	srw \tmp,\tmp,\bit
	andi. \tmp,\tmp,1
	.endm

	begin isRegisterNarrow
	cmpwi 3,0
	beq 2f
	slot
	lwz 4,4(8)
	lwz 5,12(8)
	cmpwi 4,0
	cmpwi 1,5,0
	blt 1f
	beq 1,1f
	lwz 3,8(8)
	blr
1:	test_wide 3,5,6
	li 3,0
	bnelr
2:	li 3,1
	blr
	finish isRegisterNarrow

	begin getVolatileAvailableRegs
	pool 3
	addi 3,3,free_regs+3
	blr
	finish getVolatileAvailableRegs

	begin unmapRegisterTemp
	pool 5
	li 6,1
	add 5,5,3
	stb 6,free_regs(5)
	blr
	finish unmapRegisterTemp

	begin isRegisterConstant
	cmpwi 3,0
	beq 1f
	slot
	lwz 3,20(8)
	blr
1:	li 3,1
	blr
	finish isRegisterConstant

	begin getRegisterConstant
	cmpwi 3,0
	beqlr
	slot
	lwz 3,28(8)
	blr
	finish getRegisterConstant

	begin getRegisterConstant64
	cmpwi 3,0
	beq 1f
	slot
	lwz 3,24(8)
	lwz 4,28(8)
	blr
1:	li 4,0
	blr
	finish getRegisterConstant64

	begin setRegisterConstant
	slot
	srawi 5,4,31
	stw 4,28(8)
	stw 5,24(8)
	blr
	finish setRegisterConstant

	begin setRegisterConstant64
	/* EABI aligns the 64-bit argument to an odd GPR pair. */
	slot
	stw 5,24(8)
	stw 6,28(8)
	blr
	finish setRegisterConstant64

	begin getRegisterMapping
	slot
	lwz 5,0(8)
	lwz 4,4(8)
	cmpwi 5,0
	li 3,2
	bgelr
	srwi 4,4,31
	xori 3,4,1
	blr
	finish getRegisterMapping

	begin invalidateRegister
	slot
	lwz 4,0(8)
	lwz 5,4(8)
	li 6,-1
	li 9,1
	li 0,0
	cmpwi 4,0
	addi 7,7,free_regs
	stw 6,0(8)
	stw 6,4(8)
	stw 0,20(8)
	blt 1f
	stbx 9,7,4
1:	cmpwi 5,0
	bltlr
	stbx 9,7,5
	blr
	finish invalidateRegister

	begin flushRegister
	slot
	lwz 4,0(8)
	lwz 5,4(8)
	li 6,-1
	cmpwi 5,0
	stw 6,0(8)
	stw 6,4(8)
	bltlr
	li 9,1
	addi 7,7,free_regs
	cmpwi 4,0
	stbx 9,7,5
	blt 1f
	stbx 9,7,4
1:	lwz 6,12(8)
	cmpwi 6,0
	beqlr
	b .Lstore
	finish flushRegister

	begin ag_store_gpr
	slot
	lwz 4,0(8)
	lwz 5,4(8)
.Lstore:
	lwz 7,8(8)
	test_wide 3,10,9
	bne 2f
	cmpwi 7,0
	beq 3f
	cmpwi 5,FIRST_PIN
	bgelr
	slwi 3,3,3
	addis 3,3,0x901c
	addi 3,3,12
	rlwimi 3,5,21,6,10
	b set_next_dst
3:	lis 9,ag_wide_wanted@ha
	li 0,1
	lwz 11,ag_wide_wanted@l(9)
	slw 0,0,10
	or 0,0,11
	stw 0,ag_wide_wanted@l(9)
2:	/* Store low first, then either the upper mapping, the global zero
	 * register, or a sign extension produced in r0. */
	slwi 6,3,3
	addis 6,6,0x901c
	addi 3,6,12
	addi 6,6,8
	rlwimi 3,5,21,6,10
	cmpwi 5,FIRST_PIN
	bge 5f
	cmpwi 4,0
	bge 1f
	li 4,31
	cmpwi 7,0
	beq 1f
	lis 4,0x7c00
	ori 4,4,0xfe70
	rlwimi 4,5,21,6,10
	mr 5,6
	b ag_emit_triple
1:	rlwimi 6,4,21,6,10
	mr 4,6
	b ag_emit_pair
	/* All code will be translated again without this pin. */
5:	cmpwi 4,0
	bge 6f
	li 4,31
6:	rlwimi 6,4,21,6,10
	mr 3,6
	b set_next_dst
	finish ag_store_gpr

	/* Load the lower half of guest register r3, which is not mapped, into
	 * r4. Everything was written back before. */
	begin ag_load_low
	pin 3,5,6
	bne 1f
	slwi 3,3,3
	addis 3,3,0x801c
	addi 3,3,12
	rlwimi 3,4,21,6,10
	b set_next_dst
1:	const_mr 3
	rlwimi 3,5,21,6,10
	rlwimi 3,4,16,11,15
	rlwimi 3,5,11,16,20
	b set_next_dst
	finish ag_load_low

	/* Eviction leaves a known constant valid. Recycle the low half
	 * immediately and make the high half available to later mappings. */
.Lspill:
	stwu 1,-16(1)
	mflr 0
	stw 0,20(1)
	pool 3
	bl ag_gpr_lru
	slot
	lwz 4,0(8)
	lwz 5,4(8)
	lwz 6,12(8)
	li 9,-1
	cmpwi 5,FIRST_PIN
	stw 9,0(8)
	bge 3f
	cmpwi 4,0
	stw 9,4(8)
	stw 5,8(1)
	blt 1f
	addi 7,7,free_regs
	li 9,1
	stbx 9,7,4
1:	cmpwi 6,0
	beq 2f
	bl .Lstore
2:	lwz 0,20(1)
	lwz 3,8(1)
	mtlr 0
	addi 1,1,16
	blr
3:	stw 4,8(1)			/* a pin gives its upper half */
	li 0,0
	stw 0,12(8)
	b 1b

	begin mapRegisterTemp
	stwu 1,-16(1)
	mflr 0
	stw 0,20(1)
	pool 3
	addi 3,3,free_regs
	bl ag_take_register
	lwz 0,20(1)
	cmpwi 3,0
	mtlr 0
	addi 1,1,16
	bgelr
	b .Lspill
	finish mapRegisterTemp

	begin mapConstantNew
	/* mapRegisterNew_Impl discards r0 writes, but the constant flag
	 * is still updated on that slot by mapConstantNew. */
	mr 6,4
	mr 4,5
	b .Lwrite
	finish mapConstantNew
	begin mapRegisterNew
	li 4,1
	b mapRegisterNew_Impl
	finish mapRegisterNew
	begin mapRegisterNewUnsigned
	li 4,0
	finish mapRegisterNewUnsigned
	begin mapRegisterNew_Impl
	cmpwi 3,0
	beqlr
	li 6,0
.Lwrite:
	slot
	cmpwi 3,0
	stw 6,20(8)
	beqlr
	touch
	li 5,1
	lwz 3,4(8)
	stw 4,8(8)
	stw 5,12(8)
	cmpwi 3,0
	blt 1f
	lwz 6,0(8)
	cmpwi 6,0
	bltlr
	addi 7,7,free_regs
	stbx 5,7,6
	li 6,-1
	stw 6,0(8)
	blr
1:	subf 9,7,8
	srwi 9,9,5
	pin 9,3,10
	beq 3f
	stw 3,4(8)
	blr
3:	save
	mr 31,8
	addi 3,7,free_regs
	bl ag_take_register
	cmpwi 3,0
	bge 2f
	bl .Lspill
2:	stw 3,4(31)
	resume
	finish mapRegisterNew_Impl

	begin mapRegister
	cmpwi 3,0
	bne 1f
	li 3,31
	blr
1:	slot
	touch
	lwz 4,4(8)
	cmpwi 4,0
	blt 2f
	mr 3,4
	blr
2:	li 0,0
	stw 0,12(8)
	pin 3,9,10
	beq 4f
	stw 9,4(8)
	mr 3,9
	blr
4:	save
	mr 31,8
	slwi 30,3,3
	addi 3,7,free_regs
	bl ag_take_register
	cmpwi 3,0
	bge 3f
	bl .Lspill
3:	stw 3,4(31)
	addis 30,30,0x801c
	addi 30,30,12
	rlwimi 30,3,21,6,10
	mr 3,30
	bl set_next_dst
	lwz 3,4(31)
	resume
	finish mapRegister

	begin ag_map64
	cmpwi 3,0
	bne 1f
	cmpwi 4,0
	bne 2f
	li 3,31
	li 4,31
	blr
2:	li 4,0
	blr
1:	slot
	touch
	cmpwi 4,0
	beq 3f
	li 5,1
	li 0,0
	stw 0,8(8)
	stw 5,12(8)
	stw 0,20(8)
3:	lwz 5,4(8)
	cmpwi 5,0
	bge 2f
	pin 3,5,9
	beq .Lnew
	stw 5,4(8)
	cmpwi 4,0
	bne 2f
	stw 4,12(8)
2:
	lwz 6,0(8)
	cmpwi 6,0
	blt .Lexpand
	mr 3,6
	mr 4,5
	blr
.Lexpand:
	save
	mr 31,8
	mr 30,4
	slwi 29,3,3
	addi 3,7,free_regs
	bl ag_take_register
	cmpwi 3,0
	bge 4f
	bl .Lspill
4:	stw 3,0(31)
	cmpwi 30,0
	bne .Lpair
	lwz 6,12(31)
	lwz 7,8(31)
	cmpwi 6,0
	beq 7f
	cmpwi 7,0
	beq 5f
0:	/* Expand a signed 32-bit mapping from the low register. */
	lwz 8,4(31)
	lis 7,0x7c00
	ori 7,7,0xfe70
	rlwimi 7,8,21,6,10
	rlwimi 7,3,16,11,15
	mr 3,7
	b 6f
	/* A clean register may come from anywhere. Memory has the rest. */
7:	srwi 6,29,3
	test_wide 6,7,8
	beq 0b
	addis 7,29,0x801c
	addi 7,7,8
	rlwimi 7,3,21,6,10
	mr 3,7
	b 6f
5:	lis 7,0x3800
	rlwimi 7,3,21,6,10
	mr 3,7
6:	bl set_next_dst
	b .Lpair
.Lnew:
	save
	mr 31,8
	mr 30,4
	slwi 29,3,3
	addi 28,7,free_regs
	cmpwi 4,0
	bne 7f
	stw 4,12(31)
7:	mr 3,28
	bl ag_take_register
	stw 3,0(31)
	cmpwi 3,0
	blt 8f
	mr 3,28
	bl ag_take_register
	cmpwi 3,0
	bge 9f
8:	bl .Lspill
9:	stw 3,4(31)
	lwz 6,0(31)
	cmpwi 6,0
	bge 1f
	/* With no free registers at entry, the original allocator spills
	 * twice even if the first victim released an upper half. */
	bl .Lspill
	stw 3,0(31)
1:	cmpwi 30,0
	bne .Lpair
	srwi 6,29,3
	test_wide 6,7,8
	addis 29,29,0x801c
	lwz 6,0(31)
	lwz 7,4(31)
	bne 2f
	addi 3,29,12
	const_srawi 4
	rlwimi 3,7,21,6,10
	rlwimi 4,7,21,6,10
	rlwimi 4,6,16,11,15
	bl ag_emit_pair
	b .Lpair
2:
	addi 3,29,8
	addi 4,29,12
	rlwimi 3,6,21,6,10
	rlwimi 4,7,21,6,10
	bl ag_emit_pair
.Lpair:
	lwz 3,0(31)
	lwz 4,4(31)
	resume
	finish ag_map64
#endif
