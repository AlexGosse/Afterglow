/* Wii64 opcode dispatch, branches, jumps and COP0 after MIPS-to-PPC.c
 * Copyright (C) 2007-2010 Mike Slegeir. GPL-2.0-or-later.
 * Delay slots are converted ahead of their branch and again in place if
 * something else branches to them. Emitted words match the C converter. */
#ifndef AFTERGLOW_PORTABLE
#include "recompile.inc"

	.macro row a,b,c,d,e,f,g,h
	.irp x,\a,\b,\c,\d,\e,\f,\g,\h
	.long ag_convert_\x
	.endr
	.endm
	.section .rodata
	.balign 4
.Lprimary:
	row SPECIAL,REGIMM,J,JAL,BEQ,BNE,BLEZ,BGTZ
	row ADDIU,ADDIU,SLTI,SLTIU,ANDI,ORI,XORI,LUI
	row COP0,COP1,NI,NI,BEQL,BNEL,BLEZL,BGTZL
	row DADDIU,DADDIU,LDL,LDR,NI,NI,NI,NI
	row LB,LH,LWL,LW,LBU,LHU,LWR,LWU
	row SB,SH,SWL,SW,SDL,SDR,SWR,NI
	row LL,LWC1,NI,NI,NI,LDC1,NI,LD
	row SC,SWC1,NI,NI,NI,SDC1,NI,SD
.Lspecial:
	row SLL,NI,SRL,SRA,SLLV,NI,SRLV,SRAV
	row JR,JALR,NI,NI,interp,interp,NI,SYNC
	row MFHI,MTHI,MFLO,MTLO,DSLLV,NI,DSRLV,DSRAV
	row MULT,MULTU,DIV,DIVU,interp,interp,DDIV,DDIVU
	row ADDU,ADDU,SUBU,SUBU,AND,OR,XOR,NOR
	row NI,NI,SLT,SLTU,DADDU,DADDU,DSUBU,DSUBU
	row NI,NI,NI,NI,interp,NI,NI,NI
	row DSLL,NI,DSRL,DSRA,DSLL32,NI,DSRL32,DSRA32
.Lcop1:
	row MFC1,DMFC1,CFC1,NI,MTC1,DMTC1,CTC1,NI
	row BC,NI,NI,NI,NI,NI,NI,NI
	row S,D,NI,NI,W,L,NI,NI
	row NI,NI,NI,NI,NI,NI,NI,NI
.Lfloat:
	row ADD_FP,SUB_FP,MUL_FP,DIV_FP,SQRT_FP,ABS_FP,MOV_FP,NEG_FP
	row ROUND_L_FP,TRUNC_L_FP,CEIL_L_FP,FLOOR_L_FP,ROUND_W_FP,TRUNC_W_FP,CEIL_W_FP,FLOOR_W_FP
	row NI,NI,NI,NI,NI,NI,NI,NI
	row NI,NI,NI,NI,NI,NI,NI,NI
	row CVT_S_FP,CVT_D_FP,NI,NI,CVT_W_FP,CVT_L_FP,NI,NI
	row NI,NI,NI,NI,NI,NI,NI,NI
	.rept 2
	row compare_FP,compare_FP,compare_FP,compare_FP,compare_FP,compare_FP,compare_FP,compare_FP
	.endr

	/* BC words that skip the taken path: NONE is not used. */
	.set EQ,0
	.set NE,4
	.set LT,8
	.set GT,12
	.set LE,16
	.set GE,20
.Lunless:
	.long 0x40920000,0x41920000	/* bne, beq cr4 */
	.long 0x40900000,0x40910000	/* bge, ble */
	.long 0x41910000,0x41900000	/* bgt, blt */
	.text

	.macro select table,shift,bits
	rlwinm 5,3,\shift,\bits,29
	addis 5,5,\table@ha
	lwz 5,\table@l(5)
	mtctr 5
	bctr
	.endm
	begin ag_convert_SPECIAL
	select .Lspecial,2,24
	finish ag_convert_SPECIAL
	begin ag_convert_COP1
	select .Lcop1,13,25
	finish ag_convert_COP1
	begin ag_convert_S
	li 4,0
	select .Lfloat,2,24
	finish ag_convert_S
	begin ag_convert_D
	li 4,1
	select .Lfloat,2,24
	finish ag_convert_D
	/* Only CVT.S and CVT.D exist for the integer formats. */
	.macro integer op,body
	begin ag_convert_\op
	clrlwi 5,3,26
	cmplwi 5,33
	clrlwi 4,3,31
	bgt ag_convert_NI
	cmplwi 5,32
	blt ag_convert_NI
	b ag_convert_\body
	finish ag_convert_\op
	.endm
	integer W,CVT_FP_W
	integer L,CVT_FP_L
	begin ag_convert_NI
	li 3,-1
	blr
	finish ag_convert_NI

	/* Read and convert one guest instruction. */
	begin convert
	lis 6,ag_delay_next@ha
	lis 7,ag_src@ha
	lwz 8,ag_delay_next@l(6)
	lwz 9,ag_src@l(7)
	li 0,0
	lwz 3,0(9)
	addi 9,9,4
	stw 0,ag_delay_next@l(6)
	clrlwi 10,8,31
	stw 9,ag_src@l(7)
	rlwinm 5,3,8,24,29
	lis 7,ag_delay_slot@ha
	stw 10,ag_delay_slot@l(7)
	addis 5,5,.Lprimary@ha
	lwz 5,.Lprimary@l(5)
	cmpwi 8,0
	cmpwi 1,8,3			/* keep the registers */
	cmpwi 5,3,0
	mtctr 5
	cror 2,2,6
	bne 5,2f
	li 3,0				/* SLL r0 is nothing */
	beqlr
2:	beqctr
	stwu 1,-16(1)
	mflr 0
	stw 0,20(1)
	beq 5,1f
	bctrl
1:	stw 3,8(1)
	bl flushRegisters
	lis 5,ag_slot_from@ha
	lwz 4,ag_slot_from@l(5)
	li 0,0
	cmpwi 4,0
	beq 1f
	/* A branch steps over this slot, and then what was found out here is
	 * not known. */
	stw 0,ag_slot_from@l(5)
	get 5,ag_ppc_dst
	get 3,ag_slot_skip
	subf 4,4,5
	srawi 4,4,2
	bl set_jump_special
	bl clearRegisterConstants
	li 3,1
	lis 4,ag_fp_check@ha
	stw 3,ag_fp_check@l(4)
1:	lwz 0,20(1)
	lwz 3,8(1)
	mtlr 0
	addi 1,1,16
	blr
	finish convert

	/* r3 becomes 1 for an instruction with a delay slot. */
	begin ag_is_jump
	srwi 4,3,26
	cmplwi 4,23
	bgt 1f
	lis 5,0x00f0			/* opcodes 1 to 7 and 20 to 23 */
	ori 5,5,0x00fe
	srw 5,5,4
	andi. 0,5,1
	bne 2f
	cmpwi 4,0
	beq 3f
	cmpwi 4,17
	bne 1f
	rlwinm 4,3,11,27,31		/* BC1 */
	cmpwi 4,8
	beq 2f
1:	li 3,0
	blr
3:	rlwinm 4,3,0,26,30		/* JR and JALR */
	cmpwi 4,8
	bne 1b
2:	li 3,1
	blr
	finish ag_is_jump

	begin start_new_block
	stwu 1,-16(1)
	mflr 0
	stw 0,20(1)
	bl invalidateRegisters
	get 3,ag_src
	lwz 3,-4(3)
	bl ag_is_jump
	/* The first word belongs to a branch on the page before. */
	slwi 3,3,1
	lis 4,ag_delay_next@ha
	stw 3,ag_delay_next@l(4)
	lwz 0,20(1)
	mtlr 0
	addi 1,1,16
	blr
	finish start_new_block

	begin start_new_mapping
	stwu 1,-16(1)
	mflr 0
	stw 0,20(1)
	bl flushRegisters
	li 3,1
	lis 4,ag_fp_check@ha
	stw 3,ag_fp_check@l(4)
	lwz 0,20(1)
	mtlr 0
	addi 1,1,16
	b reset_code_addr
	finish start_new_mapping

	/* r3 a C function. Pass two fills in the distance. */
	begin ag_emit_call
	stwu 1,-16(1)
	mflr 0
	stw 0,20(1)
	li 4,1
	li 5,1
	bl add_jump
	lis 4,0x4800
	ori 4,4,1
	rlwimi 4,3,2,6,29
	lwz 0,20(1)
	mr 3,4
	mtlr 0
	addi 1,1,16
	b set_next_dst
	finish ag_emit_call

	/* r3 distance or target, r4 whether it is absolute. */
.Lemit_jump:
	stwu 1,-16(1)
	mflr 0
	stw 0,20(1)
	li 5,0
	bl add_jump
	lis 4,0x4800
	rlwimi 4,3,2,6,29
	lwz 0,20(1)
	mr 3,4
	mtlr 0
	addi 1,1,16
	b set_next_dst

	/* Convert the delay slot ahead of the branch. Returns the number of
	 * words it took. MIPS uses zero as its NOP. r3 is 1 to flush the
	 * registers after it or 3 to keep them. */
.Ldelay:
	stwu 1,-16(1)
	mflr 0
	get 5,ag_ppc_dst
	stw 0,20(1)
	stw 5,8(1)
	stw 3,12(1)
	lis 4,ag_src@ha
	lwz 5,ag_src@l(4)
	lwz 3,0(5)
	cmpwi 3,0
	bne 1f
	addi 5,5,4
	stw 5,ag_src@l(4)
	b 2f
1:	bl ag_is_jump
	cmpwi 3,0
	bne 2f
	lwz 3,12(1)
	lis 4,ag_delay_next@ha
	stw 3,ag_delay_next@l(4)
	bl convert
2:	get 5,ag_ppc_dst
	lwz 3,8(1)
	lwz 0,20(1)
	subf 3,3,5
	mtlr 0
	srawi 3,3,2
	addi 1,1,16
	blr

	/* Whether the instruction read last is branched to. */
	.macro is_target reg,t1,t2
	srcpc \reg,\t1,\t2
	rlwinm \reg,\reg,30,22,31
	addis \reg,\reg,ag_jump_dst@ha
	lbz \reg,ag_jump_dst@l(\reg)
	.endm
	.macro reread_delay
	lis 4,ag_src@ha
	lwz 5,ag_src@l(4)
	li 6,2
	addi 5,5,-4
	stw 5,ag_src@l(4)
	lis 4,ag_delay_next@ha
	stw 6,ag_delay_next@l(4)
	.endm
	/* After an unconditional jump: r26 is the size of its delay slot. */
	.macro delay_in_place result
	cmpwi 26,0
	bne 1f
	bl nop_ignored
	b 2f
1:	is_target 3,4,5
	cmpwi 3,0
	beq 2f
	reread_delay
2:	done \result
	.endm

	/* The delay slot is on the next page, which may be mapped anywhere. */
	.macro interp_if_split
	srcpc 5,6,7
	clrlwi 6,5,20
	cmpwi 6,0xffc
	bne 1f
	srwi 6,5,30
	cmpwi 6,2
	bne ag_convert_interp
1:
	.endm

	/* What the clock has to gain when the address of an instruction goes
	 * to other code: nothing, or a page when it was counted on into the
	 * next one. r3 is how many instructions it is before the one after
	 * the one read last. */
	begin ag_clock_carry
	lis 4,ag_src@ha
	lis 5,ag_src_first@ha
	lwz 4,ag_src@l(4)
	lwz 5,ag_src_first@l(5)
	get 6,ag_addr_first
	slwi 3,3,2
	subf 4,5,4
	clrlwi 6,6,20
	add 4,4,6
	subf 4,3,4
	get 7,count_per_op
	rlwinm 3,4,0,19,19
	srwi 3,3,2
	mullw 3,3,7
	blr
	finish ag_clock_carry

	/* Add r3 to the clock, if it is anything. */
	begin ag_emit_clock
	cmpwi 3,0
	beqlr
	clrlwi 3,3,16
	oris 3,3,(0x3800+CLOCK*33)
	b set_next_dst
	finish ag_emit_clock
	begin genClockCarry
	stwu 1,-16(1)
	mflr 0
	stw 0,20(1)
	bl ag_clock_carry
	lwz 0,20(1)
	mtlr 0
	addi 1,1,16
	b ag_emit_clock
	finish genClockCarry

	/* Compare Count after the instruction read last with the next
	 * interrupt, in cr0. */
.Lcheck_count:
	ticks_here 6,7,8
	oris 3,6,(0x3400+CLOCK)		/* addic. r0,clock,ticks */
	b set_next_dst

	/* COP1 may be off. Check once per mapping, and always in a delay
	 * slot, where the check is skipped by branches to what follows.
	 * Live registers are only written back when it is off. r3 is how many
	 * instructions were read as one, the exception belongs to the first. */
	begin ag_genCheckFP
	li 3,1
	finish ag_genCheckFP
	begin ag_check_fp_run
	get 4,ag_delay_slot
	lis 5,ag_fp_check@ha
	lwz 6,ag_fp_check@l(5)
	or. 0,4,6
	stw 4,ag_fp_check@l(5)
	beqlr
	stwu 1,-1712(1)
	mflr 0
	stw 0,1716(1)
	stw 31,1708(1)
	stw 3,8(1)
	addi 3,1,16
	bl snapshotRegisters
	li 3,0
	bl add_jump_far
	mr 31,3
	lis 4,0x419e			/* beq cr7,the call */
	rlwimi 4,3,2,16,29
	mr 3,4
	bl set_next_dst
	mr 3,31
	bl begin_rare
	addi 3,1,16
	bl emitFlushOf
	lwz 3,8(1)
	bl genClockCarry
	srcpc 6,7,8
	lwz 9,8(1)
	addi 9,9,-1
	slwi 9,9,2
	subf 6,9,6
	get 12,ag_delay_slot
	address 7,8,6,3
	oris 12,12,0x3880		/* li r4,delay slot */
	open 3
	put 3,7
	put 3,12
	put 3,8
	close 3,4,5
	addr 3,ag_clock_cop1
	bl ag_emit_call
	const32 3,(0x80010000+LR_SLOT)
	const32 4,0x7c0803a6
	const32 5,0x4e800020
	bl ag_emit_triple
	bl end_rare
	lwz 0,1716(1)
	lwz 31,1708(1)
	mtlr 0
	addi 1,1,1712
	blr
	finish ag_check_fp_run

	/* Leave the function for guest address r3. RecompCache_Link fills in
	 * the room for two words that mark the destination as used and for the
	 * branch to it. Until then the trampoline gets this function in r30. */
.Lleave:
	address 7,8,3,3
	ticks_here 9,10,11
	mr 10,3
	ticks_at 10,11
	subf 9,10,9
	clrlwi 9,9,16
	oris 9,9,(0x3800+CLOCK*33)	/* addi clock,clock,ticks */
	get 10,ag_current_func
	lis 11,(0x3c00+CODE_FUNC*32)	/* lis r30,function */
	rlwimi 11,10,16,16,31
	clrlwi 12,10,16
	oris 12,12,(0x6000+CODE_FUNC*33)
	open 3
	lis 4,0x6000
	const32 5,0x40800008		/* bge cr0,+2 */
	put 3,9
	put 3,4
	put 3,4
	put 3,5
	put 3,4
	put 3,11
	put 3,12
	put 3,7
	put 3,8
	const32 4,0x4c800020		/* bgelr cr0 */
	const32 5,0x4e800021		/* blrl */
	put 3,4
	put 3,5
	close 3,5,6
	blr

	/* Leave for the address in register r30, or for the saved one if that
	 * is negative. */
.Lleave_register:
	stwu 1,-16(1)
	mflr 0
	stw 0,20(1)
	cmpwi 30,0
	blt 2f
	mr 3,30
	bl getRegisterMapping
	cmpwi 3,0
	beq 1f
	mr 3,30
	bl mapRegister
	mr 29,3
	bl flushRegisters
	cmpwi 29,3
	beq 3f
	lis 3,0x7c03			/* mr r3,rs */
	ori 3,3,0x378
	rlwimi 3,29,21,6,10
	rlwimi 3,29,11,16,20
	bl set_next_dst
	b 3f
1:	bl flushRegisters
	mr 3,30
	li 4,3
	bl ag_load_low
3:	ticks_here 4,5,6
	oris 3,4,(0x3880+CLOCK)
	bl set_next_dst
	b 4f
2:	bl flushRegisters
	ticks_here 4,5,6
	const32 3,(0x807c0000+LOCAL_RS)
	oris 4,4,(0x3880+CLOCK)		/* addi r4,clock,ticks */
	bl ag_emit_pair
4:	addr 3,ag_return
	li 4,1
	li 5,1
	bl add_jump
	lis 4,0x4800			/* b ag_return */
	rlwimi 4,3,2,6,29
	mr 3,4
	lwz 0,20(1)
	mtlr 0
	addi 1,1,16
	b set_next_dst

	/* Jump to guest address r3 in this function: r4 and r5 are what
	 * add_jump takes. On an interrupt, return with the target instead. */
.Ljump_near:
	stwu 1,-16(1)
	mflr 0
	stw 0,20(1)
	stw 3,8(1)
	ticks_here 6,7,8
	ticks_at 3,7
	subf 6,3,6
	clrlwi 6,6,16
	oris 6,6,(0x3800+CLOCK*33)	/* addi clock,clock,ticks */
	const32 7,0x40800008		/* bge cr0,+2 */
	open 8
	put 8,6
	put 8,7
	close 8,6,7
	mr 3,4
	mr 4,5
	bl .Lemit_jump
	lwz 6,8(1)
	address 3,4,6,3
	const32 5,0x4e800020
	lwz 0,20(1)
	mtlr 0
	addi 1,1,16
	b ag_emit_triple

	/* Return to the trampoline if .Lcheck_count found an interrupt, for
	 * the instruction after the one read last. r3 is a snapshot of the
	 * registers. */
.Linterrupt_exit:
	stwu 1,-16(1)
	mflr 0
	stw 0,20(1)
	stw 3,8(1)
	li 3,0
	li 4,0
	bl add_jump_far
	stw 3,12(1)
	lis 4,0x4080			/* bge cr0,the way out */
	rlwimi 4,3,2,16,29
	mr 3,4
	bl set_next_dst
	lwz 3,12(1)
	get 5,ag_ppc_dst
	stw 5,12(1)
	bl begin_rare
	lwz 3,8(1)
	bl emitFlushOf
	li 3,0
	bl ag_clock_carry
	bl ag_emit_clock
	srcpc 6,4,5
	addi 6,6,4
	address 3,4,6,3
	const32 5,0x4e800020
	bl ag_emit_triple
	/* An interrupt comes back here, and then everything is as it was.
	 * Load the registers again. */
	bl add_resume_point
	cmpwi 3,0
	beq 3f
	lwz 3,8(1)
	bl emitReloadOf
	openv 5
	lwz 8,8(1)
	addr 9,ag_pointer_owner
	li 7,1
1:	lbzx 6,9,7
	slwi 3,6,5
	add 3,3,8
	lwz 3,20(3)
	slwi 0,7,1
	cmpw 3,0
	bne 2f
	addi 10,7,HOST_PTR
	pin 6,11,12
	slwi 6,6,3
	addis 6,6,0x801c
	addi 6,6,GPR+4			/* lwz ptr,the register */
	rlwimi 6,10,21,6,10
	beq 6f
	const32 6,0x7c000378		/* mr ptr,the register */
	rlwimi 6,11,21,6,10
	rlwimi 6,10,16,11,15
	rlwimi 6,11,11,16,20
6:	stwu 6,4(5)
	cmpwi 7,3
	const32 6,0x5400023e		/* rlwinm ptr,ptr,0,8,31 */
	beq 4f
	const32 6,0x6c008000		/* xoris ptr,ptr,0x8000 */
4:	rlwimi 6,10,21,6,10
	rlwimi 6,10,16,11,15
	stwu 6,4(5)
	beq 5f
	const32 6,(0x7c000040+(RAM_SIZE<<11))	/* cmplw cr1+k,ptr,r14 */
	addi 0,7,1
	rlwimi 6,0,23,6,8
	rlwimi 6,10,16,11,15
	stwu 6,4(5)
5:	const32 6,(0x7c000214+(29<<11))	/* add ptr,ptr,r29 */
	rlwimi 6,10,21,6,10
	rlwimi 6,10,16,11,15
	stwu 6,4(5)
2:	addi 7,7,1
	cmpwi 7,4
	blt 1b
	closev 5,6,7,8
	li 3,1
	lwz 4,12(1)
	bl add_jump_far
	lis 4,0x4800
	rlwimi 4,3,2,6,29
	mr 3,4
	bl set_next_dst
3:	lwz 0,20(1)
	mtlr 0
	addi 1,1,16
	b end_rare

	/* r3 host register for the guest's, holding the PC plus r4. */
.Lset_link:
	srcpc 5,6,7
	add 5,5,4
	address 7,8,5,0
	rlwimi 7,3,21,6,10
	rlwimi 8,3,21,6,10
	rlwimi 8,3,16,11,15
	mr 3,7
	mr 4,8
	b ag_emit_pair

	/* r3 distance in instructions, r4 condition, r5 link, r6 likely.
	 * The registers stay mapped where the branch is not taken. Only the
	 * way to the destination writes them back, and the way out for an
	 * interrupt. */
	.set LIVE,16
	.set FP_CHECK,1692
	.set SKIP,1696
	.set BRANCH_FRAME,1712
	/* Past the jump unless the condition holds. */
	.macro unless
	li 3,0
	bl add_jump_special
	stw 3,SKIP(1)
	get 27,ag_ppc_dst
	rlwimi 30,3,2,16,29
	mr 3,30
	bl set_next_dst
	.endm
.Lbranch:
	frame
	stwu 1,-BRANCH_FRAME(1)
	mr 31,3
	addis 4,4,.Lunless@ha
	lwz 30,.Lunless@l(4)
	mr 28,6
	cmpwi 5,0
	beq 1f
	li 3,31
	bl mapRegisterNew
	li 4,8
	bl .Lset_link
1:	get 4,ag_fp_check
	stw 4,FP_CHECK(1)
	/* r26 is 0 for an empty delay slot, 2 if it holds a jump or else 1. */
	get 4,ag_src
	lwz 26,0(4)
	mr 3,26
	bl ag_is_jump
	cmpwi 26,0
	beq 1f
	addi 26,3,1
1:	cmpwi 28,0
	addi 3,1,LIVE
	beq 2f
	/* Likely: past the delay slot too, where things are as they are here. */
	bl snapshotRegisters
	lis 4,ag_pointer_owner@ha
	lwz 5,ag_pointer_owner@l(4)
	get 6,ag_pointer_used
	stw 5,8(1)
	stw 6,12(1)
	unless
	li 3,3
	bl .Ldelay
	bl .Lcheck_count
	bl flushRegisters
	b 3f
2:	li 3,3
	bl .Ldelay
	bl .Lcheck_count
	addi 3,1,LIVE
	bl snapshotRegisters
	unless
	addi 3,1,LIVE
	bl emitFlushOf
3:	mr 3,31
	li 4,0
	bl is_j_out
	cmpwi 3,0
	srcpc 3,4,5
	slwi 6,31,2
	add 3,3,6
	beq .Lnear
	bl .Lleave
	b 6f
.Lnear:
	mr 4,31
	li 5,0
	bl .Ljump_near
6:	get 4,ag_ppc_dst
	lwz 3,SKIP(1)
	subf 4,27,4
	srawi 4,4,2
	bl set_jump_special
	cmpwi 28,0
	beq 7f
	addi 3,1,LIVE
	bl restoreRegisters
	lwz 5,8(1)
	lwz 6,12(1)
	lis 4,ag_pointer_owner@ha
	stw 5,ag_pointer_owner@l(4)
	lis 4,ag_pointer_used@ha
	stw 6,ag_pointer_used@l(4)
	bl .Lcheck_count
7:	lwz 3,FP_CHECK(1)
	lis 4,ag_fp_check@ha
	stw 3,ag_fp_check@l(4)
	addi 3,1,LIVE
	bl .Linterrupt_exit
	is_target 3,4,5
	cmpwi 3,0
	beq 9f
	cmpwi 26,1
	bgt 9f
	blt 8f
	li 3,0
	li 4,0
	bl is_j_out
	cmpwi 3,0
	bne 9f
	/* The slot has run already if the branch was not taken. It may take
	 * another number of words this time, so convert fills this in. */
	bl flushRegisters
	li 3,1
	bl add_jump_special
	lis 4,ag_slot_skip@ha
	stw 3,ag_slot_skip@l(4)
	get 5,ag_ppc_dst
	lis 4,ag_slot_from@ha
	stw 5,ag_slot_from@l(4)
	lis 4,0x4800
	rlwimi 4,3,2,6,29
	mr 3,4
	bl set_next_dst
	reread_delay
	b 9f
8:	bl flushRegisters
	bl nop_ignored
	li 3,1
	lis 4,ag_fp_check@ha
	stw 3,ag_fp_check@l(4)
9:	addi 1,1,BRANCH_FRAME
	done

	/* Compare in cr4. 32 bits are enough for narrow registers, see
	 * ag_wide_regs. r31 is the MIPS word. */
.Lcompare:
	frame
	mr 31,3
	rlwinm 3,31,11,27,31
	bl isRegisterNarrow
	mr 30,3
	rlwinm 3,31,16,27,31
	bl isRegisterNarrow
	and. 3,3,30
	beq 1f
	rlwinm 3,31,11,27,31
	bl mapRegister
	mr 30,3
	rlwinm 3,31,16,27,31
	bl mapRegister
	lis 4,0x7e00			/* cmpw cr4,ra,rb */
	rlwimi 4,30,16,11,15
	rlwimi 4,3,11,16,20
	mr 3,4
	bl set_next_dst
	b 2f
1:	rlwinm 3,31,11,27,31
	li 4,0
	bl ag_map64
	mr 30,3
	mr 29,4
	rlwinm 3,31,16,27,31
	li 4,0
	bl ag_map64
	mr 6,4
	lis 7,0x7e00
	rlwimi 7,30,16,11,15
	rlwimi 7,3,11,16,20
	const32 4,0x40920008		/* bne cr4,+2 */
	const32 5,0x7e000040		/* cmplw cr4 */
	rlwimi 5,29,16,11,15
	rlwimi 5,6,11,16,20
	mr 3,7
	bl ag_emit_triple
2:	mr 3,31
	unframe
	blr
.Lcompare_zero:
	frame
	mr 31,3
	rlwinm 3,31,11,27,31
	bl isRegisterNarrow
	cmpwi 3,0
	beq 1f
	rlwinm 3,31,11,27,31
	bl mapRegister
	lis 4,0x2e00			/* cmpwi cr4,ra,0 */
	rlwimi 4,3,16,11,15
	mr 3,4
	bl set_next_dst
	b 2f
1:	rlwinm 3,31,11,27,31
	li 4,0
	bl ag_map64
	lis 7,0x2e00
	rlwimi 7,3,16,11,15
	lis 5,0x2a00			/* cmplwi cr4,ra.lo,0 */
	rlwimi 5,4,16,11,15
	const32 4,0x40920008
	mr 3,7
	bl ag_emit_triple
2:	mr 3,31
	unframe
	blr

	.macro conditional op,compare,cond,likely
	begin ag_convert_\op
	.ifc \op,BEQ
	/* A branch to itself on equal registers waits for an interrupt. */
	clrlwi 4,3,16
	cmplwi 4,0xffff
	rlwinm 5,3,11,27,31
	rlwinm 6,3,16,27,31
	bne 2f
	cmpw 5,6
	beq ag_convert_interp
2:
	.endif
	interp_if_split
	stwu 1,-16(1)
	mflr 0
	stw 0,20(1)
	bl \compare
	extsh 3,3
	li 4,\cond
	li 5,0
	li 6,\likely
	lwz 0,20(1)
	mtlr 0
	addi 1,1,16
	b .Lbranch
	finish ag_convert_\op
	.endm
	conditional BEQ,.Lcompare,EQ,0
	conditional BNE,.Lcompare,NE,0
	conditional BLEZ,.Lcompare_zero,LE,0
	conditional BGTZ,.Lcompare_zero,GT,0
	conditional BEQL,.Lcompare,EQ,1
	conditional BNEL,.Lcompare,NE,1
	conditional BLEZL,.Lcompare_zero,LE,1
	conditional BGTZL,.Lcompare_zero,GT,1

	/* BLTZ, BGEZ and their linking and likely forms. */
	begin ag_convert_REGIMM
	clrlwi 4,3,16
	cmplwi 4,0xffff
	beq ag_convert_interp
	interp_if_split
	stwu 1,-16(1)
	mflr 0
	stw 0,20(1)
	bl .Lcompare_zero
	andis. 7,3,1
	li 4,LT
	beq 1f
	li 4,GE
1:	rlwinm 5,3,0,11,11
	rlwinm 6,3,0,14,14
	extsh 3,3
	lwz 0,20(1)
	mtlr 0
	addi 1,1,16
	b .Lbranch
	finish ag_convert_REGIMM

	begin ag_convert_BC
	interp_if_split
	stwu 1,-16(1)
	mflr 0
	stw 0,20(1)
	stw 3,8(1)
	bl ag_genCheckFP
	bl known_compare
	cmpwi 3,0
	bne 1f
	const32 3,(0x801c0000+FCR31)
	const32 4,0x54004ffe		/* rlwinm r0,r0,9,31,31 */
	lis 5,0x2e00			/* cmpwi cr4,r0,0 */
	bl ag_emit_triple
	lwz 3,8(1)
	rlwinm 4,3,18,29,29		/* true: NE */
	b 2f
1:	cmpwi 3,1
	lwz 3,8(1)
	rlwinm 4,3,18,29,29
	xori 4,4,4			/* eq says true: EQ */
	beq 2f
	mulli 4,4,3			/* lt says true: LT, else GE */
	addi 4,4,LT
2:	rlwinm 6,3,0,14,14
	extsh 3,3
	li 5,0
	lwz 0,20(1)
	mtlr 0
	addi 1,1,16
	b .Lbranch
	finish ag_convert_BC

	/* r31 the MIPS word and r30 the target. */
	.macro jump op,link
	begin ag_convert_\op
	interp_if_split
	addi 6,5,4
	rlwinm 4,3,2,4,29
	rlwimi 4,6,0,0,3
	.if !\link
	cmpw 4,5
	beq ag_convert_interp
	.endif
	frame
	mr 31,3
	mr 30,4
	li 3,3				/* registers stay mapped for the slot */
	bl .Ldelay
	mr 26,3
	bl .Lcheck_count
	.if \link
	li 3,31
	bl mapRegisterNew
	li 4,4
	bl .Lset_link
	.endif
	bl flushRegisters
	clrlwi 3,31,6
	li 4,1
	bl is_j_out
	cmpwi 3,0
	beq 3f
	/* The upper bits come from the PC after the delay slot. */
	srcpc 4,5,6
	rlwinm 3,31,2,4,29
	rlwimi 3,4,0,0,3
	bl .Lleave
	b 4f
3:	mr 3,30
	clrlwi 4,31,6
	li 5,1
	bl .Ljump_near
4:	delay_in_place 0
	finish ag_convert_\op
	.endm
	jump J,0
	jump JAL,1

	/* The target stays in its register if the delay slot cannot write
	 * that. Otherwise it is saved before the slot. r30 is the register,
	 * or 0 for a target that was saved. */
	.macro jump_register op,link
	begin ag_convert_\op
	interp_if_split
	frame
	mr 31,3
	rlwinm 30,31,11,27,31
	get 4,ag_src
	lwz 29,0(4)
	.if \link
	rlwinm 5,31,21,27,31
	cmpw 5,30
	beq 1f
	.endif
	cmpwi 29,0
	beq 3f
	cmpwi 30,0
	beq 1f
	mr 3,29
	bl ag_is_jump
	rlwinm 4,29,16,27,31
	rlwinm 5,29,21,27,31
	cmpwi 3,0
	cmpw 1,4,30
	cmpw 6,5,30
	bne 1f
	beq 1,1f
	bne 6,3f
1:	bl flushRegisters
	bl reset_code_addr
	mr 3,30
	bl mapRegister
	const32 4,(0x901c0000+LOCAL_RS)
	rlwimi 4,3,21,6,10
	mr 3,4
	bl set_next_dst
	li 30,-1
3:	li 3,3
	bl .Ldelay
	mr 26,3
	.if \link
	rlwinm 3,31,21,27,31
	bl mapRegisterNew
	li 4,4
	bl .Lset_link
	.endif
	bl .Lleave_register
	delay_in_place 2
	finish ag_convert_\op
	.endm
	jump_register JR,0
	jump_register JALR,1

	/* Hand one instruction to the interpreter. */
	begin ag_convert_interp
	frame
	mr 31,3
	bl ag_want_interpreted
	bl flushRegisters
	bl reset_code_addr
	srcpc 6,7,8
	address 7,8,31,3
	address 9,10,6,4
	get 11,ag_delay_slot
	oris 11,11,0x38a0		/* li r5,delay slot */
	open 3
	put 3,11
	put 3,7
	put 3,9
	put 3,8
	put 3,10
	close 3,4,5
	addr 3,ag_clock_interpret
	bl .Lcall_back
	/* Writes to Status, which can move the odd FPRs, go to .Lstatus. */
	mr 3,31
	bl ag_is_jump
	cmpwi 3,0
	beq 2f
	li 3,2
	lis 4,ag_delay_next@ha
	stw 3,ag_delay_next@l(4)
2:	done 2
	finish ag_convert_interp

	/* Call r3 for the instruction read last, with the clock for its page. */
.Lcall_back:
	stwu 1,-16(1)
	mflr 0
	stw 0,20(1)
	stw 3,8(1)
	li 3,1
	bl ag_clock_carry
	stw 3,12(1)
	bl ag_emit_clock
	lwz 3,8(1)
	bl ag_emit_call
	bl .Lcheck_result
	lwz 3,12(1)
	lwz 0,20(1)
	neg 3,3
	mtlr 0
	addi 1,1,16
	b ag_emit_clock

	/* Return to the trampoline if a call left a new PC in r3. */
.Lcheck_result:
	open 3
	const32 4,(0x80010000+LR_SLOT)
	const32 5,0x2e830000
	const32 6,0x7c0803a6
	const32 7,0x4c960020
	put 3,4
	put 3,5
	put 3,6
	put 3,7
	close 3,8,9
	blr
.Lreload_odd:
	lis 3,0x3f60			/* lis r27 and lwz r27,fpr_odd_base */
	ori 3,3,fpr_odd_base@ha
	lis 4,0x837b
	ori 4,4,fpr_odd_base@l
	b ag_emit_pair

	begin ag_convert_SYNC
	li 3,0
	blr
	finish ag_convert_SYNC

	begin ag_convert_COP0
	rlwinm. 4,3,11,27,31
	beq .Lmfc0
	cmpwi 4,4
	beq .Lmtc0
	cmpwi 4,16
	bne ag_convert_NI
	clrlwi 4,3,26
	cmplwi 4,24
	bgt ag_convert_NI
	beq .Leret
	li 5,0x0146			/* TLBR, TLBWI, TLBWR and TLBP */
	srw 5,5,4
	andi. 5,5,1
	bne ag_convert_interp
	b ag_convert_NI

.Lmfc0:
	stwu 1,-16(1)
	mflr 0
	stw 0,20(1)
	stw 3,8(1)
	rlwinm 3,3,16,27,31
	bl mapRegisterNew
	lwz 5,8(1)
	lis 4,0x801c
	rlwinm 5,5,23,25,29
	cmpwi 5,(COUNT-COP0)
	beq 1f
	addi 5,5,COP0
	rlwimi 4,3,21,6,10
	or 3,4,5
	bl set_next_dst
	b .Lreturn

	/* Count = next_interrupt + clock + the ticks up to here. */
1:	ticks_here 7,8,9
	get 8,count_per_op
	subf 7,8,7
	oris 7,7,(0x3800+CLOCK)		/* addi rt,clock,ticks */
	rlwimi 7,3,21,6,10
	const32 9,(0x801c0000+NEXT_INTERRUPT)
	const32 10,0x7c000214		/* add rt,rt,r0 */
	rlwimi 10,3,21,6,10
	rlwimi 10,3,16,11,15
	open 5
	put 5,9
	put 5,7
	put 5,10
	close 5,6,7
	b .Lreturn

.Leret:
	stwu 1,-16(1)
	mflr 0
	stw 0,20(1)
	bl flushRegisters
	li 3,0
	bl genClockCarry
	srcpc 6,7,8
	addi 6,6,4
	address 3,4,6,3
	bl ag_emit_pair
	addr 3,ag_clock_eret
	bl ag_emit_call
	const32 3,(0x80010000+LR_SLOT)
	const32 4,0x7c0803a6
	const32 5,0x4e800020
	bl ag_emit_triple
.Lreturn:
	lwz 0,20(1)
	li 3,0
	mtlr 0
	addi 1,1,16
	blr

	/* How a write to each register is masked: an RLWINM without its
	 * source, or one of these codes. */
	.section .rodata
	.balign 4
	.set AS_IS,1
	.set IGNORED,2
	.set CALL,3
	.macro mask first,last
	.long 0x54000000+\first*64+\last*2
	.endm
.Lwrites:
	mask 26,0			/* Index */
	.long IGNORED			/* Random */
	mask 2,31			/* EntryLo0 */
	mask 2,31			/* EntryLo1 */
	.long 4				/* Context */
	mask 7,18			/* PageMask */
	.long 5				/* Wired */
	.long CALL
	.long IGNORED			/* BadVAddr */
	.long CALL			/* Count */
	mask 24,18			/* EntryHi */
	.long CALL			/* Compare */
	.long 6				/* Status */
	.long AS_IS			/* Cause */
	.long AS_IS			/* EPC */
	.long IGNORED			/* PRevID */
	.long AS_IS			/* Config */
	.long CALL
	.long AS_IS			/* WatchLo */
	.long AS_IS			/* WatchHi */
	.long CALL,CALL,CALL,CALL,CALL,CALL,CALL
	.long IGNORED			/* CacheErr */
	mask 4,25			/* TagLo */
	.long 7				/* TagHi */
	.long CALL,CALL
	.text
.Lmtc0:
	rlwinm 5,3,23,25,29
	addis 6,5,.Lwrites@ha
	lwz 6,.Lwrites@l(6)
	cmpwi 6,CALL
	beq ag_convert_interp
	cmpwi 6,6
	beq .Lstatus
	frame
	addi 30,5,COP0
	oris 30,30,0x901c		/* stw r0,reg(r28) */
	mr 29,6
	cmpwi 6,IGNORED
	beq 8f
	cmpwi 6,7
	beq 7f
	rlwinm 3,3,16,27,31
	bl mapRegister
	cmpwi 29,AS_IS
	beq 1f
	cmpwi 29,4
	beq 4f
	cmpwi 29,5
	beq 5f
	rlwimi 29,3,21,6,10
	mr 3,29
	mr 4,30
	bl ag_emit_pair
	b 8f
1:	rlwimi 30,3,21,6,10
6:	mr 3,30
	bl set_next_dst
	b 8f
4:	const32 4,0x50000010		/* rlwimi r0,rt,0,0,8 */
	rlwimi 4,3,21,6,10
	mr 5,30
	xoris 3,30,0x1000
	bl ag_emit_triple
	b 8f
5:	mr 4,30				/* Random restarts at 31 */
	rlwimi 4,3,21,6,10
	const32 3,0x3800001f
	const32 5,(0x901c0000+COP0+4)
	bl ag_emit_triple
	b 8f
7:	oris 30,30,0x03e0		/* stw r31: writes zero */
	b 6b
8:	done

	/* The call takes the new Status from the guest register, so store
	 * live registers first and reload them if it returns here. */
.Lstatus:
	stwu 1,-1712(1)
	mflr 0
	stw 0,1716(1)
	stw 31,1708(1)
	mr 31,3
	addi 3,1,16
	bl snapshotRegisters
	addi 3,1,16
	bl emitFlushOf
	rlwinm 5,31,16,27,31
	pin 5,4,6
	cmpwi 6,4,0
	srcpc 6,7,8
	get 12,ag_delay_slot
	address 7,8,6,3
	rlwinm 9,31,19,24,28
	addi 9,9,(GPR+4)
	oris 9,9,0x80bc			/* lwz r5,rt */
	beq 6,1f
	const32 9,0x7c050378		/* mr r5,rt */
	rlwimi 9,4,21,6,10
	rlwimi 9,4,11,16,20
1:
	oris 12,12,0x38c0		/* li r6,delay slot */
	const32 10,(0x809c0000+STATUS)	/* lwz r4 */
	const32 11,(0x90bc0000+STATUS)	/* stw r5 */
	open 3
	put 3,7
	put 3,9
	put 3,10
	put 3,8
	put 3,11
	put 3,12
	close 3,4,5
	addr 3,ag_clock_status
	bl .Lcall_back
	/* It may have switched the floating-point unit off. */
	li 3,1
	lis 4,ag_fp_check@ha
	stw 3,ag_fp_check@l(4)
	bl .Lreload_odd
	addi 3,1,16
	bl emitReloadOf
	lwz 0,1716(1)
	lwz 31,1708(1)
	li 3,0
	mtlr 0
	addi 1,1,1712
	blr
	finish ag_convert_COP0

	/* rs is in r3:r4 and rt in r5:r6 after the flush, as the library
	 * expects. It returns the quotient in r3:r4, which LO is mapped to,
	 * and stores the remainder in the guest's HI through r7. */
	.macro operands
	rlwinm 5,3,11,27,31		/* one register for both, or r0: no such pair */
	rlwinm 6,3,16,27,31
	cmpwi 5,0
	cmpwi 1,6,0
	cmpw 6,5,6
	cror 2,2,6
	cror 2,2,26
	beq 2f
	pin 5,7,8
	pin 6,9,8
	or. 7,7,9
	beq 1f
2:	b ag_convert_interp
1:
	frame
	mr 31,3
	bl flushRegisters
	lis 6,ag_wide_wanted@ha		/* HI */
	lwz 5,ag_wide_wanted@l(6)
	ori 5,5,1
	stw 5,ag_wide_wanted@l(6)
	rlwinm 3,31,11,27,31
	li 4,0
	bl ag_map64
	mr 30,3
	mr 29,4
	rlwinm 3,31,16,27,31
	li 4,0
	bl ag_map64
	mr 28,3
	mr 27,4
	bl invalidateRegisters
	.endm
	.macro negate hi,lo
	lis 7,0x2000			/* subfic lo,lo,0 */
	rlwimi 7,\lo,21,6,10
	rlwimi 7,\lo,16,11,15
	stwu 7,4(5)
	const32 7,0x7c000190		/* subfze hi,hi */
	rlwimi 7,\hi,21,6,10
	rlwimi 7,\hi,16,11,15
	stwu 7,4(5)
	.endm
	.macro divide
	const32 3,(0x38fc0000+264)	/* addi r7,r28,hi */
	bl set_next_dst
	addr 3,__udivmoddi4
	bl ag_emit_call
	const32 3,(0x801c0000+STATUS)
	const32 4,0x54000084		/* rlwinm r0,r0,0,2,2 */
	lis 5,0x2f80			/* cmpwi cr7,r0,0 */
	bl ag_emit_triple
	li 3,33
	li 4,1
	bl ag_map64
	.endm
	begin ag_convert_DDIVU
	operands
	divide
	const32 3,(0x80010000+LR_SLOT)
	const32 4,0x7c0803a6
	bl ag_emit_pair
	done
	finish ag_convert_DDIVU

	begin ag_convert_DDIV
	operands
	openv 5
	lis 7,0x2d00			/* cmpwi cr2,rs.hi,0 */
	rlwimi 7,30,16,11,15
	stwu 7,4(5)
	lis 7,0x2c80			/* cmpwi cr1,rt.hi,0 */
	rlwimi 7,28,16,11,15
	stwu 7,4(5)
	const32 7,0x4088000c		/* bge cr2,+3 */
	stwu 7,4(5)
	negate 30,29
	const32 7,0x4084000c		/* bge cr1,+3 */
	stwu 7,4(5)
	negate 28,27
	const32 7,0x4d444182		/* crxor 10,4,8 */
	stwu 7,4(5)
	closev 5,6,7,8
	divide
	mr 30,3
	mr 29,4
	li 3,32
	li 4,0
	bl ag_map64
	/* The sign is fixed in the register, so store it again later. */
	li 3,32
	li 4,1
	bl ag_map64
	openv 5
	const32 7,0x408a000c		/* bne cr2,+3 */
	stwu 7,4(5)
	negate 30,29
	const32 7,0x4088000c		/* bge cr2,+3 */
	stwu 7,4(5)
	negate 3,4
	const32 7,(0x80010000+LR_SLOT)
	stwu 7,4(5)
	const32 7,0x7c0803a6
	stwu 7,4(5)
	closev 5,6,7,8
	done
	finish ag_convert_DDIV
#endif
