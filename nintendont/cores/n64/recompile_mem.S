/* Wii64 guest loads and stores after genCallDynaMem in MIPS-to-PPC.c
 * Copyright (C) 2007-2010 Mike Slegeir. GPL-2.0-or-later.
 * Each access becomes a range check with an inline RDRAM path and a call to
 * dyna_mem for everything else. Runs of accesses to adjacent registers and
 * addresses share one check. Emitted words match the C converter exactly. */
#ifndef AFTERGLOW_PORTABLE
#include "recompile.inc"

	/* Snapshots of the register cache, 1672 bytes each, 8-byte aligned. */
	.set SPLIT,16
	.set AFTER,1688
	.set SAVED,3368
	.set FRAME,3440

	/* r25 */
	.set PHYSICAL,1
	.set VIRTUAL,2
	.set UNSAFE,4
	.set HOT,8
	.set TIER,16
	.set POINTER,32
	.set FRESH,64

	/* Table flags, by memType. */
	.set BURST,1
	.set FPR,2			/* register pairs of two, no base hazard */
	.set LOAD,4
	.set PAIR,8			/* two words each */
	.set LOW,16			/* may use a displacement off RDRAM */
	.set EXTEND,32			/* LBZ then EXTSB */
	.set KEEP,64			/* mappings stay live in the fast path */
	.set WATCH,128			/* can overwrite compiled code */

	.section .rodata
	.balign 4
	/* mapper and its second argument, element size, last mask bit,
	 * displacement and update-indexed opcodes */
	.macro access mapper,arg,size,me,op,xo,flags
	.long \mapper,(\op<<26),(0x7c00e800+\xo*2)
	.byte \arg,\size,\me,\flags
	.endm
	.macro special body,flags
	.long \body,0,0
	.byte 0,4,0,\flags
	.endm
.Ltypes:
	access mapRegisterNew_Impl,1,4,29,32,55,BURST+LOAD+LOW+KEEP	/* LW */
	access mapRegisterNew_Impl,1,2,30,42,375,BURST+LOAD+LOW+KEEP	/* LH */
	access mapRegisterNew_Impl,1,1,31,34,119,BURST+LOAD+LOW+KEEP+EXTEND	/* LB */
	access ag_map64,1,8,28,32,55,LOAD+LOW+KEEP+PAIR	/* LD */
	access mapRegisterNew_Impl,0,4,29,32,55,LOAD+LOW+KEEP	/* LWU */
	access mapRegisterNew_Impl,1,2,30,40,311,BURST+LOAD+LOW+KEEP	/* LHU */
	access mapRegisterNew_Impl,1,1,31,34,119,BURST+LOAD+LOW+KEEP	/* LBU */
	access mapFPRNew,0,4,29,48,567,BURST+FPR+KEEP	/* LWC1 */
	access mapFPRNew,1,8,28,50,631,BURST+FPR+KEEP	/* LDC1 */
	special .Lll,KEEP
	special .Llwl,0
	special .Llwr,0
	special .Lunaligned64,0
	special .Lunaligned64,0
	access mapRegister,0,4,29,36,183,BURST+LOW+KEEP+WATCH	/* SW */
	access mapRegister,0,2,30,44,439,BURST+LOW+KEEP+WATCH	/* SH */
	access mapRegister,0,1,31,38,247,BURST+LOW+KEEP+WATCH	/* SB */
	access ag_map64,0,8,28,36,183,BURST+KEEP+WATCH+PAIR	/* SD */
	access mapFPR,0,4,29,52,695,BURST+FPR+KEEP	/* SWC1 */
	access mapFPR,1,8,28,54,759,BURST+FPR+KEEP	/* SDC1 */
	special .Lsc,0
	special .Lswl,0
	special .Lswr,0
	special .Lunaligned64,0
	special .Lunaligned64,0

	.text
	.macro op name,type
	begin ag_convert_\name
	li 4,\type
	b .Lmem
	finish ag_convert_\name
	.endm
	op LW,0
	op LH,1
	op LB,2
	op LD,3
	op LWU,4
	op LHU,5
	op LBU,6
	op LWC1,7
	op LDC1,8
	op LL,9
	op LWL,10
	op LWR,11
	op LDL,12
	op LDR,13
	op SW,14
	op SH,15
	op SB,16
	op SD,17
	op SWC1,18
	op SDC1,19
	op SC,20
	op SWL,21
	op SWR,22
	op SDL,23
	op SDR,24

	/* r14 index, r15 table entry, r16 reverse, r17 displacement,
	 * r18 end of the fast path, r19 and r21 jump ids, r20 its start,
	 * r22 base register, r23 and r24 host temporaries for the RDRAM and
	 * guest address, r25 flags, r26 constant kind, r27 constant address,
	 * r28 rs, r29 rt, r30 count, r31 type. */
.Lmem:
	stwu 1,-FRAME(1)
	mflr 0
	stw 0,(FRAME+4)(1)
	stmw 14,SAVED(1)
	mr 31,4
	slwi 15,4,4
	addis 15,15,.Ltypes@ha
	addi 15,15,.Ltypes@l
	li 30,1
	li 16,0
	rlwinm 28,3,11,27,31
	rlwinm 29,3,16,27,31
	extsh 17,3
	lbz 0,15(15)
	get 5,ag_delay_slot
	andi. 4,0,BURST
	beq .Lsingle
	cmpwi 5,0
	bne .Lsingle

	/* Look for a run upwards, then downwards. r5 flags, r6 cursor,
	 * r7 end, r8 branch target flags, r9 and r10 steps, r11 and r12
	 * register and displacement of the last access taken. */
	mr 5,0
	get 6,ag_src
	get 7,ag_src_last
	cmplw 6,7
	bge .Lsingle
	get 8,ag_src_first
	get 9,ag_addr_first
	subf 8,8,6
	add 8,8,9
	rlwinm 8,8,30,22,31
	addis 8,8,ag_jump_dst@ha
	addi 8,8,ag_jump_dst@l
	lbz 9,13(15)
	rlwinm 10,5,31,31,31		/* FPR */
	addi 10,10,1
.Lrun:
	mr 11,29
	mr 12,17
	rlwinm 3,3,0,0,10
.Lnext:
	lbz 0,0(8)
	cmpwi 0,0
	bne .Lstop
	andi. 0,5,LOAD
	beq 1f
	/* A load that replaces the base ends the run. */
	cmpw 28,11
	beq .Lstop
1:	add 4,11,10
	add 0,12,9
	cmplwi 4,31
	extsh 18,0
	bgt .Lstop
	cmpw 18,0
	bne .Lstop
	rlwimi 3,4,16,11,15
	rlwimi 3,0,0,16,31
	lwz 0,0(6)
	cmplw 0,3
	bne .Lstop
	mr 11,4
	mr 12,18
	addi 6,6,4
	addi 8,8,1
	addi 30,30,1
	cmplw 6,7
	blt .Lnext
.Lstop:
	cmpwi 30,1
	bne .Ltaken
	cmpwi 9,0
	blt .Lsingle
	neg 9,9
	neg 10,10
	b .Lrun
.Ltaken:
	lis 4,ag_src@ha
	stw 6,ag_src@l(4)
	cmpwi 9,0
	bgt .Lsingle
	li 16,1
	mr 29,11
	mr 17,12

.Lsingle:
	/* Decide which paths the access needs. Only plain stores can hit
	 * compiled code, and k0/k1 are left to exception handlers. */
	lbz 0,15(15)
	li 25,PHYSICAL+VIRTUAL
	rlwimi 25,0,27,29,29		/* WATCH to UNSAFE */
	li 26,1
	li 27,0
	slwi. 6,28,5
	beq 1f
	addis 6,6,ag_gpr_cache@ha
	addi 6,6,ag_gpr_cache@l
	lwz 26,20(6)
	clrlwi 26,26,31
	lwz 27,28(6)
1:	cmpwi 28,26
	add 27,27,17
	blt 2f
	cmpwi 28,30			/* compilers use s8 like any other */
	beq 2f
	rlwinm 25,25,0,30,28		/* not UNSAFE */
	cmpwi 26,0
	bne 2f
	/* Guess from what the register holds now. */
	li 26,2
	slwi 6,28,3
	addis 6,6,(r4300+GPR+4)@ha
	lwz 27,(r4300+GPR+4)@l(6)
2:	cmpwi 26,0
	beq .Lknown
	srwi 6,27,30
	clrlwi 7,27,3
	cmpwi 6,2
	bne 3f
	get 8,ram_size
	cmplw 7,8
	bge 3f
	rlwinm 25,25,0,31,29		/* not VIRTUAL */
	b 4f
3:	rlwinm 25,25,0,0,30		/* not PHYSICAL */
4:	/* Never code at the RDRAM, RSP and RDP registers. */
	lis 8,0x03f0
	subf 8,8,7
	lis 9,0x00a0
	cmplw 8,9
	bgt 5f
	rlwinm 25,25,0,30,28
5:	cmpwi 26,2
	bne .Lknown
	ori 25,25,PHYSICAL
.Lknown:
	/* Games that live in mapped memory look the page up inline. */
	get 6,dynarec_tlb_tier
	cmpwi 6,0
	beq 6f
	li 7,0x00e1			/* LW, LHU, LBU, LWC1 */
	srw 7,7,31
	andi. 7,7,1
	beq 6f
	ori 25,25,TIER
	andi. 0,25,PHYSICAL
	bne 6f
	cmpwi 26,1
	srwi 7,27,30
	bne 6f
	cmpwi 7,2
	beq 6f
	ori 25,25,PHYSICAL
	li 26,0
6:	lbz 0,15(15)
	lwz 7,0(15)
	lis 8,.Lunaligned64@ha
	addi 8,8,.Lunaligned64@l
	cmpw 7,8
	bne 7f
	li 25,VIRTUAL
7:	andi. 0,0,FPR
	beq 8f
	mr 3,30
	bl ag_check_fp_run
8:
	/* Can it use a host pointer? r22 becomes its number, or 0 for a
	 * temporary one. FRESH says that it is made here. */
	lwz 6,4(15)
	cmpwi 6,0
	beq .Lplain
	cmpwi 26,1
	beq .Lplain
	andi. 0,25,PHYSICAL
	beq .Lplain
	andi. 0,25,VIRTUAL
	bne 1f
	cmpwi 26,2
	bne .Lplain
1:	lbz 6,13(15)
	mullw 6,6,30
	add 6,6,17
	cmpwi 6,32767
	bgt .Lplain
	cmpwi 17,-32768
	beq .Lplain
	slwi 6,28,5
	addis 6,6,(ag_gpr_cache+20)@ha
	lwz 22,(ag_gpr_cache+20)@l(6)
	srwi. 22,22,1
	bne 2f
	mr 3,28
	bl .Lused_again
	cmpwi 3,0
	li 22,0
	beq .Lhost
	ori 25,25,FRESH
	li 22,3
	andi. 0,25,VIRTUAL
	beq .Lhost
	bl .Lpick
	mr 22,3
	b .Lhost
2:	cmpwi 22,3
	bne .Lhost
	andi. 0,25,VIRTUAL
	beq .Lhost
	li 22,0
	b .Lhost

.Lplain:
	rlwinm 6,25,0,30,31
	lbz 0,15(15)
	cmpwi 6,PHYSICAL+VIRTUAL
	bne 9f
	andi. 0,0,KEEP
	beq 9f
	ori 25,25,HOT
	b 1f
9:	andi. 0,25,VIRTUAL
	beq 1f
	bl flushRegisters
	mr 3,30
	bl reset_code_addr_burst
1:
	bl mapRegisterTemp
	mr 24,3
	bl mapRegisterTemp
	mr 23,3
	mr 3,28
	bl mapRegister
	mr 22,3
	const32 3,0x38000000		/* addi rd,rs,immed */
	rlwimi 3,24,21,6,10
	rlwimi 3,22,16,11,15
	rlwimi 3,17,0,16,31
	bl set_next_dst
	andi. 0,25,HOT
	beq 1f
	addi 3,1,SPLIT
	bl snapshotRegisters
1:	rlwinm 6,25,0,30,31
	cmpwi 6,PHYSICAL+VIRTUAL
	bne .Lbody
	/* Any address outside KSEG0 and KSEG1 RDRAM leaves the fast path. */
	get 6,ram_mask
	const32 3,0x6c008000		/* xoris r0,rs,0x8000 */
	rlwimi 3,22,21,6,10
	srwi 6,6,16
	const32 4,0x7400dfff		/* andis. r0,r0,... */
	andc 4,4,6
	bl ag_emit_pair
	li 3,0
	bl add_jump_special
	mr 21,3
	lis 4,0x4082			/* bne cr0,slow */
	rlwimi 4,3,2,16,29
	mr 3,4
	bl set_next_dst
	get 20,ag_ppc_dst

.Lbody:
	andi. 0,25,PHYSICAL
	beq .Lslow
	lwz 6,4(15)
	lwz 7,0(15)
	cmpwi 6,0
	bne 1f
	mtctr 7
	bctr
1:	/* r18 base register and r19 displacement. A low constant address
	 * needs neither, as RDRAM's own register reaches it. */
	li 18,0
	lbz 5,13(15)
	lbz 0,15(15)
	cmpwi 26,1
	bne 2f
	andi. 0,0,LOW
	beq 2f
	neg 6,5
	clrlwi 19,27,9
	and 19,19,6
	mullw 7,30,5
	add 7,7,19
	cmpwi 7,32767
	blt 3f
2:	mr 18,23
	li 19,0
	b 4f
3:	li 18,29
4:
.Lwords:
	li 14,0
.Lword:
	lbz 0,15(15)
	lwz 6,0(15)
	lbz 4,12(15)
	rlwinm 7,0,31,31,31		/* FPR */
	slw 3,14,7
	mtctr 6
	add 3,3,29
	bctrl
	openv 5
	cmpwi 14,0
	bne 1f
	cmpw 18,23
	bne 1f
	/* Drop the segment and the low bits, then add RDRAM's address. */
	const32 7,0x54000200		/* rlwinm tmp,rd,0,8,me */
	lbz 8,14(15)
	rlwimi 7,24,21,6,10
	rlwimi 7,23,16,11,15
	rlwimi 7,8,1,26,30
	stwu 7,4(5)
	lwz 7,8(15)
	rlwimi 7,23,16,11,15
	b 2f
1:	lwz 7,4(15)
	rlwimi 7,18,16,11,15
	rlwimi 7,19,0,16,31
2:	rlwimi 7,3,21,6,10
	stwu 7,4(5)
	lbz 0,15(15)
	andi. 6,0,PAIR+EXTEND
	beq 4f
	andi. 6,0,PAIR
	beq 3f
	lwz 7,4(15)
	rlwimi 7,18,16,11,15
	addi 8,19,4
	rlwimi 7,8,0,16,31
	rlwimi 7,4,21,6,10
	stwu 7,4(5)
	b 4f
3:	const32 7,0x7c000774		/* extsb rt,rt */
	rlwimi 7,3,21,6,10
	rlwimi 7,3,16,11,15
	stwu 7,4(5)
4:	closev 5,6,7,8
	lbz 6,13(15)
	addi 14,14,1
	add 19,19,6
	cmpw 14,30
	blt .Lword
	andi. 0,25,UNSAFE
	beq .Ljoin

	/* After a store to RDRAM: pages that hold compiled code go to
	 * ag_store_watch, which keeps all registers and takes the address in
	 * CTR and the size in r0. */
	mr 3,24
	andi. 0,25,POINTER
	beq 1f
	/* A run of registers may have taken the one of the base. */
	cmpwi 30,1
	bne 1f
	cmpwi 17,0
	bne 1f
	mr 3,26
1:	lbz 4,13(15)
	mullw 4,4,30
	bl .Lwatch
	b .Ljoin

	/* After a store of r4 bytes at the guest address in host register r3,
	 * with r23 free. */
.Lwatch:
	stwu 1,-32(1)
	mflr 0
	stw 0,36(1)
	stw 3,8(1)
	stw 4,12(1)
	addr 8,code_pages
	open 5
	const32 6,0x5400a57e		/* rlwinm tmp,rd,20,21,31 */
	rlwimi 6,3,21,6,10
	rlwimi 6,23,16,11,15
	put 5,6
	addis 7,8,1
	addi 7,7,-0x8000
	srwi 7,7,16
	oris 7,7,0x3c00			/* addis tmp,tmp,code_pages@ha */
	rlwimi 7,23,21,6,10
	rlwimi 7,23,16,11,15
	put 5,7
	clrlwi 7,8,16
	oris 7,7,0x8800			/* lbz r0,code_pages@l(tmp) */
	rlwimi 7,23,16,11,15
	put 5,7
	lis 6,0x2f00			/* cmpwi cr6,r0,0 */
	put 5,6
	close 5,6,7
	li 3,0
	li 4,0
	bl add_jump_far
	stw 3,16(1)
	lis 4,0x409a			/* bne cr6,the call */
	rlwimi 4,3,2,16,29
	mr 3,4
	bl set_next_dst
	get 5,ag_ppc_dst
	lwz 3,16(1)
	stw 5,20(1)
	bl begin_rare
	lwz 3,8(1)
	lwz 4,12(1)
	slwi 3,3,21
	oris 3,3,0x7c09
	ori 3,3,0x03a6			/* mtctr rd */
	oris 4,4,0x3800			/* li r0,size */
	bl ag_emit_pair
	addr 3,ag_store_watch
	bl ag_emit_call
	lwz 4,20(1)
	bl .Lback
	bl end_rare
	lwz 0,36(1)
	addi 1,1,32
	mtlr 0
	blr

	/* B out of rare code, to host address r4. */
.Lback:
	stwu 1,-16(1)
	mflr 0
	stw 0,20(1)
	li 3,1
	bl add_jump_far
	lis 4,0x4800
	rlwimi 4,3,2,6,29
	mr 3,4
	lwz 0,20(1)
	addi 1,1,16
	mtlr 0
	b set_next_dst

	/* LL and SC keep their flag in the guest state. */
.Lll:
	mr 3,29
	bl mapRegisterNew
	open 5
	const32 6,0x5400023a		/* rlwinm tmp,rd,0,8,29 */
	rlwimi 6,24,21,6,10
	rlwimi 6,23,16,11,15
	const32 7,0x38000001		/* li r0,1 */
	const32 8,(0x7c00e800+55*2)	/* lwzux rt,tmp,r29 */
	rlwimi 8,3,21,6,10
	rlwimi 8,23,16,11,15
	const32 9,(0x901c0000+LLBIT)
	put 5,6
	put 5,7
	put 5,8
	put 5,9
	close 5,6,7
	b .Ljoin
.Lsc:
	mr 3,29
	bl mapRegister
	open 5
	const32 6,(0x801c0000+LLBIT)
	const32 7,0x28800000		/* cmplwi cr1,r0,0 */
	const32 8,0x4186000c		/* beq cr1,+3 to the mfcr */
	const32 9,0x5400023a
	rlwimi 9,24,21,6,10
	rlwimi 9,23,16,11,15
	const32 10,(0x7c00e800+183*2)	/* stwux rt,tmp,r29 */
	rlwimi 10,3,21,6,10
	rlwimi 10,23,16,11,15
	const32 11,0x7c000026		/* mfcr tmp */
	rlwimi 11,23,21,6,10
	put 5,6
	put 5,7
	put 5,8
	put 5,9
	put 5,10
	put 5,11
	close 5,6,7
	mr 3,29
	bl mapRegisterNew
	const32 4,0x5400fffe		/* rlwinm rt,tmp,31,31,31 */
	rlwimi 4,23,21,6,10
	rlwimi 4,3,16,11,15
	mr 3,4
	const32 4,(0x93fc0000+LLBIT)	/* stw r31,llbit(r28) */
	bl ag_emit_pair
	b .Ljoin

	/* Merge part of a word. r14 rt, r22 word and r18 mask. */
	.macro merge name,right,store
\name:
	mr 3,29
	bl mapRegister
	mr 14,3
	bl mapRegisterTemp
	mr 22,3
	bl mapRegisterTemp
	mr 18,3
	open 5
	.if \right
	const32 6,0x7c0000f8		/* not r0,rd */
	rlwimi 6,24,21,6,10
	rlwimi 6,24,11,16,20
	put 5,6
	.endif
	const32 6,0x5400023a		/* rlwinm tmp,rd,0,8,29 */
	rlwimi 6,24,21,6,10
	rlwimi 6,23,16,11,15
	put 5,6
	const32 6,0x54001ef8		/* rlwinm r0,rd,3,27,28 */
	.if !\right
	rlwimi 6,24,21,6,10
	.endif
	put 5,6
	const32 6,(0x7c00e800+55*2)	/* lwzux word,tmp,r29 */
	rlwimi 6,22,21,6,10
	rlwimi 6,23,16,11,15
	put 5,6
	const32 6,0x3800ffff		/* li mask,-1 */
	rlwimi 6,18,21,6,10
	put 5,6
	.if \right ^ \store
	const32 7,0x7c000430		/* srw */
	.else
	const32 7,0x7c000030		/* slw */
	.endif
	mr 6,7
	rlwimi 6,18,21,6,10
	rlwimi 6,18,16,11,15
	put 5,6
	const32 6,0x7c000078		/* andc */
	rlwimi 6,18,11,16,20
	.if \store
	rlwimi 6,22,21,6,10
	rlwimi 6,22,16,11,15
	put 5,6
	rlwimi 7,14,21,6,10		/* shift rt into r0 */
	put 5,7
	const32 6,0x7c000378		/* or r0,word,r0 */
	rlwimi 6,22,21,6,10
	put 5,6
	const32 6,0x90000000		/* stw r0,0(tmp) */
	rlwimi 6,23,16,11,15
	put 5,6
	.else
	rlwimi 6,14,21,6,10
	rlwimi 6,14,16,11,15
	put 5,6
	rlwimi 7,22,21,6,10
	rlwimi 7,22,16,11,15
	put 5,7
	const32 6,0x7c000378		/* or rt,word,rt */
	rlwimi 6,22,21,6,10
	rlwimi 6,14,16,11,15
	rlwimi 6,14,11,16,20
	put 5,6
	.endif
	close 5,6,7
	.if !\store
	mr 3,29
	bl mapRegisterNew
	.endif
	mr 3,22
	bl unmapRegisterTemp
	mr 3,18
	bl unmapRegisterTemp
	b .Ljoin
	.endm
	merge .Llwl,0,0
	merge .Llwr,1,0
	merge .Lswl,0,1
	merge .Lswr,1,1
.Lunaligned64:				/* has no fast path */

.Ljoin:
	andi. 0,25,POINTER
	bne .Lhost_done
	rlwinm 6,25,0,30,31
	cmpwi 6,PHYSICAL+VIRTUAL
	bne .Lslow
	andi. 0,25,HOT
	beq 1f
	addi 3,1,AFTER
	bl snapshotRegisters
	b 2f
1:	bl flushRegisters
2:	li 3,1
	bl add_jump_special
	mr 19,3
	lis 4,0x4800
	rlwimi 4,3,2,6,29
	mr 3,4
	bl set_next_dst
	get 18,ag_ppc_dst
	mr 3,21
	subf 4,20,18
	srawi 4,4,2
	addi 4,4,1
	bl set_jump_special
	andi. 0,25,TIER
	beq .Lslow

	/* A page mapped into RDRAM turns the address into its KSEG0 alias and
	 * takes the fast path after all. Only tmp, r0 and cr0 change, and rd
	 * on a hit, so the call still gets the original address. */
	openv 5
	cmpwi 30,1
	beq 1f
	const32 6,0x5400053e		/* rlwinm r0,rd,0,20,31 */
	rlwimi 6,24,21,6,10
	lbz 7,13(15)
	mullw 7,7,30
	subfic 7,7,0x1000
	oris 7,7,0x2800			/* cmplwi r0,... */
	const32 8,0x4181002c		/* bgt +11 */
	stwu 6,4(5)
	stwu 7,4(5)
	stwu 8,4(5)
1:	lis 9,tlb_r@ha
	addi 9,9,tlb_r@l
	const32 6,0x5400653a		/* rlwinm tmp,rd,12,20,29 */
	rlwimi 6,24,21,6,10
	rlwimi 6,23,16,11,15
	stwu 6,4(5)
	addis 7,9,1
	addi 7,7,-0x8000
	srwi 7,7,16
	oris 7,7,0x3c00			/* addis tmp,tmp,tlb_r@ha */
	rlwimi 7,23,21,6,10
	rlwimi 7,23,16,11,15
	stwu 7,4(5)
	lis 7,0x8000			/* lwz tmp,tlb_r@l(tmp) */
	rlwimi 7,23,21,6,10
	rlwimi 7,23,16,11,15
	rlwimi 7,9,0,16,31
	stwu 7,4(5)
	const32 6,0x5400b53a		/* rlwinm r0,rd,22,20,29 */
	rlwimi 6,24,21,6,10
	stwu 6,4(5)
	const32 6,0x7c00002e		/* lwzx tmp,tmp,r0 */
	rlwimi 6,23,21,6,10
	rlwimi 6,23,16,11,15
	stwu 6,4(5)
	const32 6,0x6c008000		/* xoris r0,tmp,0x8000 */
	rlwimi 6,23,21,6,10
	stwu 6,4(5)
	get 7,ram_mask
	const32 6,0x7400ffff		/* andis. r0,r0,... */
	srwi 7,7,16
	andc 6,6,7
	stwu 6,4(5)
	const32 6,0x4082000c		/* bne +3 */
	stwu 6,4(5)
	const32 6,0x50000026		/* rlwimi rd,tmp,0,0,19 */
	rlwimi 6,23,21,6,10
	rlwimi 6,24,16,11,15
	stwu 6,4(5)
	addi 5,5,4
	subf 7,5,20
	lis 6,0x4800
	rlwimi 6,7,0,6,29
	stw 6,0(5)
	closev 5,6,7,8

.Lslow:
	andi. 0,25,VIRTUAL
	beq .Lend
	andi. 0,25,HOT
	beq 1f
	/* Write back what was live at the check. Its base may not be r3. */
	addi 3,1,SPLIT
	bl emitFlushOf
	const32 3,0x7c030378		/* mr r3,rd */
	rlwimi 3,24,21,6,10
	rlwimi 3,24,11,16,20
	bl set_next_dst
	b 2f
1:	bl invalidateRegisters
2:	bl .Lcall
	andi. 0,25,HOT
	beq .Lend
	addi 3,1,AFTER
	bl emitReloadOf
.Lend:
	rlwinm 6,25,0,30,31
	cmpwi 6,PHYSICAL+VIRTUAL
	bne 1f
	get 4,ag_ppc_dst
	mr 3,19
	subf 4,18,4
	srawi 4,4,2
	addi 4,4,1
	bl set_jump_special
1:	mr 3,24
	bl unmapRegisterTemp
	mr 3,23
	bl unmapRegisterTemp
.Ldone:
	li 5,0x3018			/* LD, LWU, LDL and LDR */
	srw 5,5,31
	andi. 5,5,1
	beq 1f
	mr 3,31
	mr 4,29
	bl genNarrowCheck
1:	lwz 0,(FRAME+4)(1)
	lmw 14,SAVED(1)
	mtlr 0
	addi 1,1,FRAME
	li 3,0
	blr

	/* The access goes through a host address in r18. A base that is used
	 * more than once keeps it in r22+k. For k = 1 and 2, cr1+k says "less"
	 * if the base really is in RDRAM. r26 is its host register, r21 the
	 * compare that checks it, and r20 and 8(1) are the jump to the rare
	 * code and where that can come back to. */
.Lhost:
	ori 25,25,POINTER
	andi. 0,25,VIRTUAL
	bne 1f
	rlwinm 25,25,0,28,26		/* not TIER */
1:	li 23,-1
	addi 18,22,HOST_PTR
	cmpwi 22,0
	addi 21,22,1
	bne 1f
	bl mapRegisterTemp
	mr 18,3
	ori 25,25,FRESH
	li 21,0
1:	andi. 0,25,UNSAFE+TIER
	beq 1f
	bl mapRegisterTemp
	mr 23,3
	bl mapRegisterTemp
	mr 24,3
	b 2f
1:	andi. 0,25,FRESH
	beq 3f
2:	mr 3,28
	bl mapRegister
	mr 26,3
3:	cmpwi 22,0
	beq 5f
	andi. 0,25,FRESH
	beq 4f
	addis 6,22,ag_pointer_owner@ha
	slwi 7,22,1
	lis 9,(ag_gpr_cache+20)@ha
	lbz 8,ag_pointer_owner@l(6)
	addi 9,9,(ag_gpr_cache+20)@l
	stb 28,ag_pointer_owner@l(6)
	slwi 8,8,5			/* only pointer 3 can still have an owner */
	slwi 6,28,5
	lwzx 0,9,8
	cmpw 0,7
	bne 1f
	li 0,0
	stwx 0,9,8
1:	stwx 7,9,6
4:	cmpwi 22,3
	beq 5f
	lis 6,ag_pointer_used@ha
	stw 22,ag_pointer_used@l(6)
5:	andi. 0,25,FRESH
	beq 7f
	andi. 0,25,VIRTUAL
	const32 8,(0x7c000214+(29<<11))	/* add ptr,ptr,r29 */
	rlwimi 8,18,21,6,10
	rlwimi 8,18,16,11,15
	bne 6f
	const32 3,0x5400023e		/* rlwinm ptr,rs,0,8,31 */
	rlwimi 3,26,21,6,10
	rlwimi 3,18,16,11,15
	mr 4,8
	bl ag_emit_pair
	b 8f
6:	const32 3,0x6c008000		/* xoris ptr,rs,0x8000 */
	rlwimi 3,26,21,6,10
	rlwimi 3,18,16,11,15
	const32 4,(0x7c000040+(RAM_SIZE<<11))	/* cmplw cr,ptr,r14 */
	rlwimi 4,21,23,6,8
	rlwimi 4,18,16,11,15
	mr 5,8
	bl ag_emit_triple
7:	andi. 0,25,VIRTUAL
	beq 8f
	addi 3,1,SPLIT
	bl snapshotRegisters
	li 3,0
	li 4,0
	bl add_jump_far
	mr 20,3
	lis 4,0x4080			/* bge cr,the rare code */
	rlwimi 4,21,18,11,13
	rlwimi 4,3,2,16,29
	mr 3,4
	bl set_next_dst
8:	get 5,ag_ppc_dst
	stw 5,8(1)
	andi. 0,25,UNSAFE
	beq 9f
	cmpwi 17,0			/* no displacement and no run? */
	bne 1f
	cmpwi 30,1
	beq 9f
1:	const32 3,0x38000000		/* addi rd,rs,immed */
	rlwimi 3,24,21,6,10
	rlwimi 3,26,16,11,15
	rlwimi 3,17,0,16,31
	bl set_next_dst
9:	mr 19,17
	b .Lwords

	/* The rare code behind it. */
.Lhost_done:
	andi. 0,25,VIRTUAL
	beq .Lhost_end
	get 5,ag_ppc_dst
	stw 5,12(1)
	addi 3,1,AFTER
	bl snapshotRegisters
	mr 3,20
	bl begin_rare
	andi. 0,25,FRESH
	beq 1f
	/* KSEG1 after all? */
	openv 5
	const32 7,0x540000c2		/* rlwinm ptr,rs,0,3,1 */
	rlwimi 7,26,21,6,10
	rlwimi 7,18,16,11,15
	stwu 7,4(5)
	const32 7,0x6c008000		/* xoris ptr,ptr,0x8000 */
	rlwimi 7,18,21,6,10
	rlwimi 7,18,16,11,15
	stwu 7,4(5)
	const32 7,(0x7c000040+(RAM_SIZE<<11))
	rlwimi 7,21,23,6,8
	rlwimi 7,18,16,11,15
	stwu 7,4(5)
	const32 7,(0x7c000214+(29<<11))
	rlwimi 7,18,21,6,10
	rlwimi 7,18,16,11,15
	stwu 7,4(5)
	closev 5,6,7,8
	li 3,0
	lwz 4,8(1)
	bl add_jump_far
	lis 4,0x4180			/* blt cr,the access */
	rlwimi 4,21,18,11,13
	rlwimi 4,3,2,16,29
	mr 3,4
	bl set_next_dst
1:	andi. 0,25,TIER
	beq 3f
	/* A page mapped into RDRAM. The pointer is made again for each access
	 * then, as the compare keeps its result. */
	openv 5
	const32 6,0x38000000		/* addi rd,rs,immed */
	rlwimi 6,24,21,6,10
	rlwimi 6,26,16,11,15
	rlwimi 6,17,0,16,31
	stwu 6,4(5)
	cmpwi 30,1
	beq 2f
	const32 6,0x5400053e		/* rlwinm r0,rd,0,20,31 */
	rlwimi 6,24,21,6,10
	lbz 7,13(15)
	mullw 7,7,30
	subfic 7,7,0x1000
	oris 7,7,0x2800			/* cmplwi r0,... */
	const32 8,0x41810034		/* bgt +13 */
	stwu 6,4(5)
	stwu 7,4(5)
	stwu 8,4(5)
2:	lis 9,tlb_r@ha
	addi 9,9,tlb_r@l
	const32 6,0x5400653a		/* rlwinm tmp,rd,12,20,29 */
	rlwimi 6,24,21,6,10
	rlwimi 6,23,16,11,15
	stwu 6,4(5)
	addis 7,9,1
	addi 7,7,-0x8000
	srwi 7,7,16
	oris 7,7,0x3c00			/* addis tmp,tmp,tlb_r@ha */
	rlwimi 7,23,21,6,10
	rlwimi 7,23,16,11,15
	stwu 7,4(5)
	lis 7,0x8000			/* lwz tmp,tlb_r@l(tmp) */
	rlwimi 7,23,21,6,10
	rlwimi 7,23,16,11,15
	rlwimi 7,9,0,16,31
	stwu 7,4(5)
	const32 6,0x5400b53a		/* rlwinm r0,rd,22,20,29 */
	rlwimi 6,24,21,6,10
	stwu 6,4(5)
	const32 6,0x7c00002e		/* lwzx tmp,tmp,r0 */
	rlwimi 6,23,21,6,10
	rlwimi 6,23,16,11,15
	stwu 6,4(5)
	const32 6,0x6c008000		/* xoris tmp,tmp,0x8000 */
	rlwimi 6,23,21,6,10
	rlwimi 6,23,16,11,15
	stwu 6,4(5)
	const32 6,(0x7c000040+(RAM_SIZE<<11))	/* cmplw tmp,r14 */
	rlwimi 6,23,16,11,15
	stwu 6,4(5)
	const32 6,0x40800014		/* bge +5 */
	stwu 6,4(5)
	const32 6,0x5000053e		/* rlwimi tmp,rd,0,20,31 */
	rlwimi 6,24,21,6,10
	rlwimi 6,23,16,11,15
	stwu 6,4(5)
	neg 7,17
	const32 6,0x38000000		/* addi ptr,tmp,-immed */
	rlwimi 6,18,21,6,10
	rlwimi 6,23,16,11,15
	rlwimi 6,7,0,16,31
	stwu 6,4(5)
	const32 6,(0x7c000214+(29<<11))	/* add ptr,ptr,r29 */
	rlwimi 6,18,21,6,10
	rlwimi 6,18,16,11,15
	stwu 6,4(5)
	closev 5,6,7,8
	lwz 4,8(1)
	bl .Lback
3:	addi 3,1,SPLIT
	bl emitFlushOf
	/* The guest register is in memory now, wherever it was. */
	mr 3,28
	li 4,3
	bl ag_load_low
	lis 3,0x3863			/* addi r3,r3,immed */
	rlwimi 3,17,0,16,31
	bl set_next_dst
	bl .Lcall
	addi 3,1,AFTER
	bl emitReloadOf
	lwz 4,12(1)
	bl .Lback
	bl end_rare
.Lhost_end:
	andi. 0,25,UNSAFE+TIER
	beq 1f
	mr 3,24
	bl unmapRegisterTemp
	mr 3,23
	bl unmapRegisterTemp
1:	cmpwi 22,0
	bne .Ldone
	mr 3,18
	bl unmapRegisterTemp
	b .Ldone

	/* Call dyna_mem for the guest address in r3. */
.Lcall:
	stwu 1,-16(1)
	mflr 0
	stw 0,20(1)
	lis 5,0x0182			/* SD, SDL and SDR */
	srw 5,5,31
	andi. 5,5,1
	beq 1f
	mr 3,30
	mr 4,29
	bl genStoreUpper
1:
srcpc 9,7,8
	addi 9,9,4
	get 10,ag_delay_slot
	open 3
	const32 4,0x38800000		/* li r4,rt */
	or 4,4,29
	const32 5,0x38a00000		/* li r5,count */
	rlwimi 5,30,0,16,31
	lis 6,0x3ce0			/* lis r7,pc */
	rlwimi 6,9,16,16,31
	const32 7,0x38c00000		/* li r6,type */
	or 7,7,31
	const32 8,0x60e70000		/* ori r7,r7,pc */
	rlwimi 8,9,0,16,31
	oris 10,10,0x3900		/* li r8,delay slot */
	oris 11,16,0x3920		/* li r9,reverse */
	put 3,4
	put 3,5
	put 3,6
	put 3,7
	put 3,8
	put 3,10
	put 3,11
	close 3,4,5
	li 3,0
	bl ag_clock_carry
	stw 3,8(1)
	bl ag_emit_clock
	addr 3,ag_clock_mem
	bl ag_emit_call
	open 3
	const32 4,(0x80010000+LR_SLOT)
	const32 5,0x2e830000		/* cmpwi cr5,r3,0 */
	const32 6,0x7c0803a6
	const32 7,0x4c960020		/* bnelr cr5 */
	put 3,4
	put 3,5
	put 3,6
	put 3,7
	close 3,8,9
	lwz 3,8(1)
	neg 3,3
	bl ag_emit_clock
	lwz 0,20(1)
	addi 1,1,16
	mtlr 0
	blr

	/* The pointer that no register has, or else the one used less lately,
	 * which is taken from its register. */
	.bss
	.balign 4
	.globl ag_pointer_owner
	.globl ag_pointer_used
ag_pointer_owner:
	.space 4
ag_pointer_used:
	.space 4
	.text
.Lpick:
	lis 6,ag_pointer_owner@ha
	addi 6,6,ag_pointer_owner@l
	lis 9,(ag_gpr_cache+20)@ha
	addi 9,9,(ag_gpr_cache+20)@l
	li 3,1
1:	lbzx 7,6,3
	slwi 7,7,5
	lwzx 8,9,7
	srwi 8,8,1
	cmpw 8,3
	bnelr
	addi 3,3,1
	cmpwi 3,3
	blt 1b
	lwz 8,4(6)
	li 0,0
	subfic 3,8,3
	lbzx 7,6,3
	slwi 7,7,5
	stwx 0,9,7
	blr

	/* Whether the code goes straight on to another access through guest
	 * register r3. A wrong guess only costs time. */
	.set POINTER_OPS,0xa2a20bbb
.Lused_again:
	mflr 12
	mr 10,3
	get 7,ag_src
	get 8,ag_src_last
	get 9,ag_src_first
	get 6,ag_addr_first
	li 11,16
	subf 9,9,7
	add 9,9,6
	rlwinm 9,9,30,22,31
	addis 9,9,ag_jump_dst@ha
	addi 9,9,ag_jump_dst@l
1:	cmplw 7,8
	bge 9f
	lbz 0,0(9)
	lwz 6,0(7)
	cmpwi 0,0
	bne 9f
	srwi 4,6,26
	cmplwi 4,32
	blt 2f
	rlwinm 0,6,11,27,31
	cmpw 0,10
	bne 2f
	const32 5,POINTER_OPS
	clrlwi 4,4,27
	srw 5,5,4
	andi. 0,5,1
	bne 8f
2:	mr 3,6
	bl ag_is_jump
	srwi 4,6,26
	cmpwi 3,0
	beq 5f
	/* What is known stays known where a branch is not taken. */
	rlwinm 4,4,0,26,29
	cmpwi 4,4
	cmpwi 1,4,20
	cror 2,2,6
	bne 9f
	b 4f
5:	cmpwi 4,0
	rlwinm 0,6,21,27,31
	beq 3f
	cmplwi 4,40
	bge 4f
	rlwinm 0,6,16,27,31
3:	cmpw 0,10
	beq 9f
4:	addic. 11,11,-1
	addi 7,7,4
	addi 9,9,1
	bne 1b
9:	li 3,0
	mtlr 12
	blr
8:	li 3,1
	mtlr 12
	blr
#endif
