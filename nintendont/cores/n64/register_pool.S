/* Wii64 register allocator and block boundaries, after Register-Cache.c
 * Copyright (C) 2009, 2010 Mike Slegeir. GPL-2.0-or-later.
 * Assembly updates compiler metadata only. Store emission stays with the
 * original compiler so both Status.FR modes use identical FPR addresses. */
#ifndef AFTERGLOW_PORTABLE
	.text
	.globl ag_take_register
	.type ag_take_register,@function
ag_take_register:
	/* The first set bit identifies the first nonzero byte on Broadway.
	 * Keep all 32 positions, including restored temporary reservations. */
	.irp offset,0,4,8,12,16,20,24,28
	lwz 4,\offset(3)
	cmpwi 4,0
	bne .Ltake\offset
	.endr
	li 3,-1
	blr
	.irp offset,0,4,8,12,16,20,24,28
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
#endif
