/* Wii64 floating-point register mappings, after Register-Cache.c
 * Copyright (C) 2009, 2010 Mike Slegeir. GPL-2.0-or-later.
 * The compiler works with integer metadata. It emits FP instructions for
 * the guest block, without touching the guest's floating-point data. */
#ifndef AFTERGLOW_PORTABLE
	.text
	.set next_age,512
	.set available,516
	.macro begin name
	.globl \name
	.type \name,@function
\name:
	.endm
	.macro finish name
	.size \name,.-\name
	.endm
	.macro pool reg
	lis \reg,ag_fpr_cache@ha
	addi \reg,\reg,ag_fpr_cache@l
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
	.endm

	begin fprOffset
	andi. 6,3,1
	slwi 3,3,3
	bne 1f
	li 7,28
	cmpwi 4,0
	stw 7,0(5)
	addi 3,3,424
	bnelr
	addi 3,3,4
	blr
1:	cmpwi 4,0
	bne 2f
	li 7,27
	addi 3,3,4
	stw 7,0(5)
	blr
2:	li 3,-1
	blr
	finish fprOffset

	begin genFprAddress
	andi. 6,4,1
	slwi 7,4,3
	bne 1f
	lis 8,0x381c
	cmpwi 5,0
	addi 7,7,424
	bne 3f
	addi 7,7,4
	b 3f
1:	cmpwi 5,0
	bne 2f
	lis 8,0x381b
	addi 7,7,4
	b 3f
2:	lis 8,0x801c
	slwi 7,4,2
	addi 7,7,680
3:	rlwimi 8,3,21,6,10
	or 3,8,7
	b set_next_dst
	finish genFprAddress

	/* r3 guest index, r4 mapped FPR, r5 precision. Odd double
	 * addresses are resolved at run time through fpr_double[]. */
	.macro emit_fp store
	andi. 6,3,1
	slwi 7,3,3
	bne 1f
	cmpwi 5,0
	bne 2f
	lis 8,(0xc01c+\store*0x1000)
	addi 7,7,428
	b 3f
2:	lis 8,(0xc81c+\store*0x1000)
	addi 7,7,424
	b 3f
1:	cmpwi 5,0
	bne 4f
	lis 8,(0xc01b+\store*0x1000)
	addi 7,7,4
3:	rlwimi 8,4,21,6,10
	or 3,8,7
	b set_next_dst
4:	slwi 3,3,2
	addis 3,3,0x801c
	addi 3,3,680
	lis 7,0x7c00
	ori 7,7,(0x04ae+\store*0x100)
	rlwimi 7,4,21,6,10
	mr 4,7
	b ag_emit_pair
	.endm
	begin ag_store_fpr
	pool 6
	slwi 7,3,4
	add 6,6,7
	lwz 4,0(6)
	lwz 5,4(6)
.Lstore:
	emit_fp 1
	finish ag_store_fpr
.Lload:
	emit_fp 0

	begin unmapFPRTemp
	pool 5
	li 6,1
	add 5,5,3
	stb 6,available(5)
	blr
	finish unmapFPRTemp

	begin invalidateFPR
	pool 5
	slwi 6,3,4
	add 7,5,6
	xori 6,6,16
	lwz 8,0(7)
	li 9,-1
	cmpwi 8,0
	stw 9,0(7)
	blt 1f
	addi 10,5,available
	li 11,1
	stbx 11,10,8
1:	add 6,5,6
	lwz 8,4(7)
	lwz 9,4(6)
	cmpw 8,9
	beqlr
	xori 3,3,1
	b .Lflush
	finish invalidateFPR

	begin flushFPR
	pool 5
	slwi 6,3,4
	add 6,5,6
.Lflush:
	lwz 4,0(6)
	li 7,-1
	cmpwi 4,0
	stw 7,0(6)
	bltlr
	lwz 8,8(6)
	addi 5,5,available
	li 7,1
	cmpwi 8,0
	stbx 7,5,4
	beqlr
	lwz 5,4(6)
	b .Lstore
	finish flushFPR

	begin mapFPRTemp
	pool 5
	b .Ltake
	finish mapFPRTemp

	/* r5 holds the pool. Use a local frame only when spilling. */
.Ltake:
	.irp i,0,4,8,12,16,20,24,28
	lwz 4,(available+\i)(5)
	cmpwi 4,0
	bne .Ltake\i
	.endr
	stwu 1,-16(1)
	mflr 0
	stw 0,20(1)
	stw 5,12(1)
	mr 3,5
	bl ag_fpr_lru
	lwz 5,12(1)
	slwi 6,3,4
	add 6,5,6
	lwz 4,0(6)
	lwz 7,8(6)
	li 8,-1
	stw 4,8(1)
	cmpwi 7,0
	stw 8,0(6)
	beq 1f
	lwz 5,4(6)
	bl .Lstore
1:	lwz 0,20(1)
	lwz 3,8(1)
	mtlr 0
	addi 1,1,16
	blr
	.irp i,0,4,8,12,16,20,24,28
.Ltake\i:
	cntlzw 3,4
	li 0,0
	srwi 3,3,3
	addi 3,3,\i
	add 4,5,3
	stb 0,available(4)
	blr
	.endr

	begin mapFPRNew
	pool 5
	slwi 6,3,4
	lwz 7,next_age(5)
	add 6,5,6
	li 8,1
	stw 7,12(6)
	addi 7,7,1
	lwz 3,0(6)
	stw 4,4(6)
	cmpwi 3,0
	stw 8,8(6)
	stw 7,next_age(5)
	bgelr
	save
	mr 30,6
	bl .Ltake
	stw 3,0(30)
	resume
	blr
	finish mapFPRNew

	begin mapFPR
	pool 5
	slwi 6,3,4
	xori 7,6,16
	add 6,5,6
	add 7,5,7
	lwz 8,4(6)
	lwz 9,4(7)
	cmpw 8,4
	bne .Lslow
	cmpw 9,4
	beq 1f
	/* A differently typed partner can only need a flush if mapped. */
	lwz 10,0(7)
	cmpwi 10,-1
	bne .Lslow
1:	lwz 10,0(6)
	cmpwi 10,0
	blt .Lslow
	lwz 7,next_age(5)
	mr 3,10
	stw 7,12(6)
	addi 7,7,1
	stw 7,next_age(5)
	blr
.Lslow:
	save
	mr 31,5
	mr 30,6
	mr 29,3
	mr 28,4
	cmpw 8,4
	beq 1f
	bl .Lflush
	/* Restore the paired index via the XOR of the relative offset. */
	xori 7,29,1
	slwi 7,7,4
	add 7,31,7
	lwz 9,4(7)
1:	cmpw 9,28
	beq 2f
	xori 3,29,1
	mr 6,7
	mr 5,31
	bl .Lflush
2:	lwz 7,next_age(31)
	lwz 3,0(30)
	stw 28,4(30)
	stw 7,12(30)
	addi 7,7,1
	cmpwi 3,0
	stw 7,next_age(31)
	bge 3f
	li 7,0
	stw 7,8(30)
	mr 5,31
	bl .Ltake
	stw 3,0(30)
	mr 4,3
	mr 3,29
	mr 5,28
	bl .Lload
	lwz 3,0(30)
3:	resume
	blr
	finish mapFPR
#endif
