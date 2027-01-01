/* Wii64 register allocator and block boundaries, after Register-Cache.c
 * Copyright (C) 2009, 2010 Mike Slegeir. GPL-2.0-or-later.
 * Store emission follows the original compiler for both Status.FR modes.
 * FPR mappings and individual spill callbacks are in register_fp.S. */
#ifndef AFTERGLOW_PORTABLE
#include "pins.inc"
	.text
	.globl ag_take_register
	.type ag_take_register,@function
ag_take_register:
	/* The first set bit identifies the first nonzero byte on Broadway.
	 * Registers from FIRST_PIN on are never given out. */
	.irp offset,0,4,8,12
	lwz 4,\offset(3)
	cmpwi 4,0
	bne .Ltake\offset
	.endr
	li 3,-1
	blr
	.irp offset,0,4,8,12
.Ltake\offset:
	cntlzw 5,4
	li 0,0
	srwi 5,5,3
	addi 5,5,\offset
	stbx 0,3,5
	mr 3,5
	blr
	.endr
	.size ag_take_register,.-ag_take_register

	/* Keep the earliest index on a tie. Compare only mapped registers.
	 * GPR zero is reserved, but remains the fallback for an empty pool. */
	.macro candidate stride,mapped,age,i
	lwz 7,(\i*\stride+\mapped)(4)
	cmpwi 7,0
	blt 1f
	.if \stride==32
	cmpwi 7,FIRST_PIN
	blt 4f
	lwz 7,(\i*\stride)(4)		/* only the upper half can go */
	cmpwi 7,0
	blt 1f
4:
	.endif
	lwz 8,(\i*\stride+\age)(4)
	cmpw 8,6
	bge 1f
	mr 6,8
	addi 3,5,\i
1:
	.endm
	.macro lru name,stride,mapped,age,first
	.globl \name
	.type \name,@function
\name:
	addi 4,3,(\first*\stride)
	li 3,0
	lis 6,0x7fff
	ori 6,6,0xffff
	li 5,\first
	li 7,4
	mtctr 7
2:	.irp i,0,1,2,3,4,5,6,7
	candidate \stride,\mapped,\age,\i
	.endr
	addi 4,4,(\stride*8)
	addi 5,5,8
	bdnz 2b
	.if \first
	candidate \stride,\mapped,\age,0
	.endif
	blr
	.size \name,.-\name
	.endm
	lru ag_gpr_lru,32,4,16,1
	lru ag_fpr_lru,16,0,12,0

	.globl ag_clear_constants
	.type ag_clear_constants,@function
ag_clear_constants:
	li 0,0
	.set off,20
	.rept 34
	stw 0,off(3)
	.set off,off+32
	.endr
	blr
	.size ag_clear_constants,.-ag_clear_constants

	.globl ag_reset_registers
	.type ag_reset_registers,@function
ag_reset_registers:
	stwu 1,-32(1)
	mflr 0
	stw 0,36(1)
	stmw 28,16(1)
	mr 31,3
	mr 30,4
	li 28,-1
	cmpwi 5,0
	beq .Linvalidate
	/* Process 33 GPRs in threes and 32 FPRs in fours. Only stop
	 * for the code emitter on a mapped, dirty entry. The base pointer
	 * and first register number survive each emitter callback. */
	addi 31,31,32
	li 29,1
.Lflush_gpr:
	.irp i,0,1,2
	lwz 6,(\i*32+4)(31)
	cmpwi 6,0
	blt 1f
	lwz 7,(\i*32+12)(31)
	cmpwi 7,0
	beq 1f
	addi 3,29,\i
	bl ag_store_gpr
1:	stw 28,(\i*32)(31)
	stw 28,(\i*32+4)(31)
	.endr
	addi 29,29,3
	addi 31,31,96
	cmpwi 29,34
	blt .Lflush_gpr
	li 29,0
.Lflush_fpr:
	.irp i,0,1,2,3
	lwz 6,(\i*16)(30)
	cmpwi 6,0
	blt 2f
	lwz 7,(\i*16+8)(30)
	cmpwi 7,0
	beq 2f
	addi 3,29,\i
	bl ag_store_fpr
2:	stw 28,(\i*16)(30)
	.endr
	addi 29,29,4
	addi 30,30,64
	cmpwi 29,32
	blt .Lflush_fpr
	b .Ldone

.Linvalidate:
	/* Availability bytes are reset together by the caller. */
	li 0,0
	li 6,17
	mtctr 6
3:	stw 28,0(31)
	stw 28,4(31)
	stw 0,20(31)
	stw 28,32(31)
	stw 28,36(31)
	stw 0,52(31)
	addi 31,31,64
	bdnz 3b
	/* invalidateFPR(even) flushes an odd partner of different precision.
	 * When invalidating odd, its even partner is already unmapped. */
	li 29,1
.Lpairs:
	stw 28,0(30)
	lwz 6,16(30)
	cmpwi 6,0
	blt 4f
	lwz 7,24(30)
	cmpwi 7,0
	beq 4f
	lwz 6,4(30)
	lwz 7,20(30)
	cmpw 6,7
	beq 4f
	mr 3,29
	bl ag_store_fpr
4:	stw 28,16(30)
	addi 29,29,2
	addi 30,30,32
	cmpwi 29,32
	blt .Lpairs
.Ldone:
	lwz 0,36(1)
	lmw 28,16(1)
	mtlr 0
	addi 1,1,32
	blr
	.size ag_reset_registers,.-ag_reset_registers

	/* RegCacheState is a metadata snapshot, not hardware register values.
	 * Move aligned GPR records as raw doublewords. FPR records begin at
	 * 1124 in the snapshot, so use word loads there and for the flags. */
	.macro move32 src,dst
	lwz 0,0(\src)
	lwz 8,4(\src)
	lwz 9,8(\src)
	lwz 10,12(\src)
	stw 0,0(\dst)
	stw 8,4(\dst)
	stw 9,8(\dst)
	stw 10,12(\dst)
	lwz 0,16(\src)
	lwz 8,20(\src)
	lwz 9,24(\src)
	lwz 10,28(\src)
	stw 0,16(\dst)
	stw 8,20(\dst)
	stw 9,24(\dst)
	stw 10,28(\dst)
	.endm
	.macro snapshot name,from,to,reverse
	.globl \name
	.type \name,@function
\name:
	li 8,17
	mtctr 8
1:	.irp i,0,1,2,3,4,5,6,7
	lfd \i,(\i*8)(\from)
	.endr
	.irp i,0,1,2,3,4,5,6,7
	stfd \i,(\i*8)(\to)
	.endr
	addi 3,3,64
	addi 4,4,64
	bdnz 1b
	addi 3,3,4
	.if \reverse
	move32 3,6
	.else
	move32 6,3
	.endif
	addi 3,3,32
	li 8,16
	mtctr 8
2:	.if \reverse
	move32 3,5
	.else
	move32 5,3
	.endif
	addi 3,3,32
	addi 5,5,32
	bdnz 2b
	addi 3,3,4
	.if \reverse
	move32 3,7
	.else
	move32 7,3
	.endif
	blr
	.size \name,.-\name
	.endm
	snapshot ag_save_reg_state,4,3,0
	snapshot ag_restore_reg_state,3,4,1

	/* Emit ordinary PPC instruction words for a slow-path helper call.
	 * r3 snapshot cursor, r4 next output word, r5 base opcode+displacement.
	 * Never modify the saved mappings, even after emitting a store. */
	.macro gpr_slot n,store
	lwz 6,(\n*32+4)(3)
	cmpwi 6,0
	blt 3f
	.if \store
	lwz 7,(\n*32+12)(3)
	cmpwi 7,0
	beq 3f
	.endif
	lwz 7,(\n*32)(3)
	addi 8,5,(\n*8+4)
	cmpwi 1,6,FIRST_PIN
	rlwimi 8,6,21,6,10
	cmpwi 7,0
	bge 1,5f
	stw 8,0(4)
	addi 4,4,4
5:
	/* r10 has the bits of ag_wide_regs for this and the next ones. */
	.if \store
	lwz 9,(\n*32+8)(3)
	andi. 0,10,(1<<\n)
	bne 4f
	cmpwi 9,0
	bne 3f
	clrlwi 8,5,16
	srwi 8,8,3
	addi 8,8,(\n-1)
	srwi 0,8,5
	neg 0,0
	andc 8,8,0
	li 0,1
	slw 8,0,8
	lis 9,ag_wide_wanted@ha
	lwz 0,ag_wide_wanted@l(9)
	or 0,0,8
	stw 0,ag_wide_wanted@l(9)
	li 9,0
4:	cmpwi 7,0
	bge 2f
	li 7,31
	cmpwi 9,0
	beq 2f
	/* SRAWI r0,lo,31 and use r0 for the high word. */
	lis 8,0x7c00
	ori 8,8,0xfe70
	rlwimi 8,6,21,6,10
	li 7,0
	stw 8,0(4)
	addi 4,4,4
	.else
	blt 3f
	lwz 9,(\n*32+12)(3)
	lwz 0,(\n*32+8)(3)
	cmpwi 9,0
	bne 4f
	andi. 0,10,(1<<\n)
	xori 0,0,(1<<\n)
4:	cmpwi 0,0
	beq 2f
	lis 8,0x7c00			/* srawi hi,lo,31 */
	ori 8,8,0xfe70
	rlwimi 8,6,21,6,10
	rlwimi 8,7,16,11,15
	stw 8,0(4)
	addi 4,4,4
	b 3f
	.endif
2:	addi 8,5,(\n*8)
	rlwimi 8,7,21,6,10
	stw 8,0(4)
	addi 4,4,4
3:
	.endm

	.macro fp_slot n,store
	lwz 6,(\n*16)(3)
	cmpwi 6,0
	blt 3f
	.if \store
	lwz 7,(\n*16+8)(3)
	cmpwi 7,0
	beq 3f
	.endif
	lwz 7,(\n*16+4)(3)
	cmpwi 7,0
	.if (\n & 1)
	addi 8,10,((\n-1)*8)
	beq 2f
	/* Odd doubles always follow the runtime fpr_double pointer. */
	addi 8,11,((\n-1)*4)
	stw 8,0(4)
	addi 4,4,4
	mr 8,12
	.else
	addi 8,5,(\n*8+4)
	beq 2f
	addi 8,9,(\n*8)
	.endif
2:	rlwimi 8,6,21,6,10
	stw 8,0(4)
	addi 4,4,4
3:
	.endm

	.macro emit name,store
	.globl \name
	.type \name,@function
\name:
	li 8,11
	mtctr 8
	lis 5,(0x801c+\store*0x1000)
	ori 5,5,8
	lis 10,ag_wide_regs@ha
	lwz 10,ag_wide_regs@l(10)
	clrlwi 11,10,31
	mulli 11,11,3			/* HI and LO follow */
1:	gpr_slot 1,\store
	gpr_slot 2,\store
	gpr_slot 3,\store
	srwi 10,10,3
	rlwimi 10,11,29,0,2
	addi 3,3,96
	addi 5,5,24
	bdnz 1b
	addi 3,3,68
	li 8,8
	mtctr 8
	/* Even single/double use r28+fpr_data. Odd singles use r27. */
	lis 5,(0xc01c+\store*0x1000)
	ori 5,5,424
	addis 9,5,0x0800
	lis 10,(0xc01b+\store*0x1000)
	ori 10,10,12
	lis 11,0x801c
	ori 11,11,684
	lis 12,0x7c00
	ori 12,12,(0x04ae+\store*0x100)
1:	fp_slot 0,\store
	fp_slot 1,\store
	fp_slot 2,\store
	fp_slot 3,\store
	addi 3,3,64
	addi 5,5,32
	addi 9,9,32
	addi 10,10,32
	addi 11,11,16
	bdnz 1b
	mr 3,4
	blr
	.size \name,.-\name
	.endm
	emit ag_reg_flush,1
	emit ag_reg_reload,0
#endif
