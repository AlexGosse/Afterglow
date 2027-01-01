/* Wii64 COP1 moves, conversions and comparisons after MIPS-to-PPC.c
 * Copyright (C) 2007-2010 Mike Slegeir. GPL-2.0-or-later.
 * Each handler takes the MIPS word and, for formats S and D, whether the
 * operands are doubles. Emitted words match the C converter exactly. */
#ifndef AFTERGLOW_PORTABLE
#include "recompile.inc"

	.text
	.macro enter op
	begin ag_convert_\op
	frame
	mr 31,3
	mr 30,4
	bl ag_genCheckFP
	.endm
	.macro leave op
	done
	finish ag_convert_\op
	.endm
	.macro field shift
	rlwinm 3,31,(32-\shift),27,31
	.endm
	.macro read_fpr shift
	field \shift
	mr 4,30
	bl mapFPR
	.endm

	enter CVT_S_FP
	read_fpr 11
	mr 29,3
	field 6
	li 4,0
	bl mapFPRNew
	const32 7,0xfc000018		/* frsp */
	b .Lunary
	finish ag_convert_CVT_S_FP

	enter CVT_D_FP
	read_fpr 11
	mr 29,3
	field 6
	li 4,1
	bl mapFPRNew
	const32 7,0xfc000090		/* fmr */
.Lunary:
	rlwimi 7,3,21,6,10
	rlwimi 7,29,11,16,20
	mr 3,7
	bl set_next_dst
	leave CVT_D_FP

	/* fs is mapped before fd is dropped, which can store fd's partner.
	 * Modes: 0 as is, 2 up, 3 down, 4 whatever the guest's FCR31 asks. */
	.macro to_word op,mode,convert
	enter \op
	.if \mode == 4
	const32 3,(0xc81c0000+FCR31-4)	/* lfd f0,fcr0(r28) */
	const32 4,0xfc02058e		/* mtfsf 1,f0 */
	bl ag_emit_pair
	.elseif \mode
	const32 3,(0xff80010c+\mode*0x1000)
	bl set_next_dst
	.endif
	read_fpr 11
	mr 29,3
	field 6
	bl invalidateFPR
	.if \mode == 4
	bl mapRegisterTemp
	mr 28,3
	.endif
	const32 3,\convert
	rlwimi 3,29,11,16,20
	bl set_next_dst
	.if \mode == 4
	mr 3,28
	.else
	li 3,0
	.endif
	rlwinm 4,31,26,27,31
	li 5,0
	bl genFprAddress
	const32 3,0x7c0007ae		/* stfiwx f0,0,addr */
	.if \mode == 4
	rlwimi 3,28,11,16,20
	.endif
	bl set_next_dst
	.if \mode == 4
	mr 3,28
	bl unmapRegisterTemp
	.endif
	.if \mode
	const32 3,0xff80010c		/* mtfsfi 7,0 */
	bl set_next_dst
	.endif
	leave \op
	.endm
	to_word ROUND_W_FP,0,0xfc00001c
	to_word TRUNC_W_FP,0,0xfc00001e
	to_word CEIL_W_FP,2,0xfc00001c
	to_word FLOOR_W_FP,3,0xfc00001c
	to_word CVT_W_FP,4,0xfc00001c

	/* 64-bit results come from the library. The argument is always f1,
	 * as nothing else is mapped after the flush. */
	.macro library single,double
	cmpwi 30,0
	addr 3,\single
	beq 1f
	addr 3,\double
1:	bl ag_emit_call
	const32 3,0x4fdef182		/* crclr 4*cr7+eq: the unit is on */
	bl set_next_dst
	.endm
	.macro to_long op,single,double
	enter \op
	bl flushRegisters
	read_fpr 11
	field 11
	bl invalidateFPR
	.ifnc \single,none
	library \single,\double
	.endif
	b .Llong
	finish ag_convert_\op
	.endm
	to_long ROUND_L_FP,roundf,round
	to_long CEIL_L_FP,ceilf,ceil
	to_long FLOOR_L_FP,floorf,floor
	to_long TRUNC_L_FP,none,none
	to_long CVT_L_FP,none,none
.Llong:
	library __fixsfdi,__fixdfdi
	li 3,5
	rlwinm 4,31,26,27,31
	li 5,1
	bl genFprAddress
	open 3
	const32 4,(0x80010000+LR_SLOT)	/* lwz r0,12(r1) */
	const32 5,0x90650000		/* stw r3,0(r5) */
	const32 6,0x7c0803a6		/* mtlr r0 */
	const32 7,0x90850004		/* stw r4,4(r5) */
	put 3,4
	put 3,5
	put 3,6
	put 3,7
	close 3,8,9
	done

	enter SQRT_FP
	cmpwi 30,0
	bne 1f
	read_fpr 11			/* ag_sqrtf keeps everything but f0 */
	mr 29,3
	field 6
	mr 4,30
	bl mapFPRNew
	mr 28,3
	const32 3,0xfc000090		/* fmr f0,fs */
	rlwimi 3,29,11,16,20
	bl set_next_dst
	addr 3,ag_sqrtf
	bl ag_emit_call
	const32 3,0xfc000090		/* fmr fd,f0 */
	rlwimi 3,28,21,6,10
	bl set_next_dst
	b 2f
1:	bl flushRegisters
	read_fpr 11
	bl invalidateRegisters
	addr 3,sqrt
	bl ag_emit_call
	const32 3,0x4fdef182		/* crclr 4*cr7+eq: the unit is on */
	bl set_next_dst
	field 6
	mr 4,30
	bl mapFPRNew
2:	const32 3,(0x80010000+LR_SLOT)
	const32 4,0x7c0803a6
	bl ag_emit_pair
	leave SQRT_FP

	/* Integers are summed from unsigned halfwords: QR7 reads the signed
	 * upper one, QR5 the rest, each step scaled by 2^16. */
	.macro from_int op,long
	enter \op
	lis 5,r4300@ha
	addi 5,5,r4300@l
	lis 6,0x4780			/* 65536.0f */
	stw 6,TWO16(5)
	field 11
	bl flushFPR
	field 6
	mr 4,30
	bl mapFPRNew
	.if \long
	field 6
	mr 4,30
	bl mapFPRNew
	.endif
	mr 29,3
	bl mapRegisterTemp
	mr 28,3
	bl mapFPRTemp
	mr 27,3
	mr 3,28
	rlwinm 4,31,21,27,31
	li 5,\long
	bl genFprAddress
	open 3
	const32 4,(0xc01c0000+TWO16)	/* lfs f0,two16(r28) */
	const32 5,0xe000f000		/* psq_l fd,0(r2),1,qr7 */
	rlwimi 5,29,21,6,10
	rlwimi 5,28,16,11,15
	const32 6,0xe000d002		/* psq_l tmp,2(r2),1,qr5 */
	rlwimi 6,27,21,6,10
	rlwimi 6,28,16,11,15
	const32 7,0xec00003a		/* fmadd(s) fd,fd,f0,tmp */
	rlwimi 7,30,28,3,3
	rlwimi 7,29,21,6,10
	rlwimi 7,29,16,11,15
	rlwimi 7,27,11,16,20
	put 3,4
	put 3,5
	put 3,6
	put 3,7
	.if \long
	addi 6,6,2
	put 3,6
	put 3,7
	addi 6,6,2
	put 3,6
	put 3,7
	.endif
	close 3,8,9
	.if \long
	mr 3,28
	bl unmapRegisterTemp
	mr 3,27
	bl unmapFPRTemp
	.else
	mr 3,27
	bl unmapFPRTemp
	mr 3,28
	bl unmapRegisterTemp
	.endif
	leave \op
	.endm
	from_int CVT_FP_W,0
	from_int CVT_FP_L,1

	/* One handler for all sixteen predicates. Each rule holds the CR
	 * combination to emit, if any, and the RLWIMI that moves the deciding
	 * bit to FCR31. Zero means the predicate is never true. */
	.section .rodata
	.balign 8
	.macro rule combine,bit
	.long \combine
	.if \bit < 0
	.long 0
	.else
	.long 0x50000210+(((16+\bit-8)&31)<<11)
	.endif
	.endm
	.set CROR_EQ,0x4e539382		/* cror 18,19,18 */
	.set CROR_LT,0x4e138382		/* cror 16,19,16 */
	.set CRNOR_GT,0x4e538842		/* crnor 18,19,17 */
	.set CRORC_GT,0x4e538b42		/* crorc 18,19,17 */
.Lrules:
	rule 0,-1			/* F */
	rule 0,3			/* UN */
	rule 0,2			/* EQ */
	rule CROR_EQ,2			/* UEQ */
	rule 0,0			/* OLT */
	rule CROR_LT,0			/* ULT */
	rule CRNOR_GT,2			/* OLE */
	rule CRORC_GT,2			/* ULE */
	rule 0,-1			/* SF */
	rule 0,-1			/* NGLE */
	rule 0,2			/* SEQ */
	rule 0,2			/* NGL */
	rule 0,0			/* LT */
	rule 0,0			/* NGE */
	rule CRNOR_GT,2			/* LE */
	rule CRNOR_GT,2			/* NGT */
	.text
	enter compare_FP
	rlwinm 28,31,3,25,28
	addis 28,28,.Lrules@ha
	addi 28,28,.Lrules@l
	lwz 6,4(28)
	cmpwi 6,0
	beq .Lnever
	read_fpr 11
	mr 29,3
	read_fpr 16
	/* The result also stays in cr4 for a branch, see known_compare().
	 * In a delay slot that field holds the condition of the branch. */
	lis 27,ag_delay_slot@ha
	lis 4,0xfe00			/* fcmpu cr4,fs,ft */
	lwz 27,ag_delay_slot@l(27)
	cmpwi 27,0
	beq 1f
	lis 4,0xfc80			/* fcmpu cr1,fs,ft */
1:
	rlwimi 4,29,16,11,15
	rlwimi 4,3,11,16,20
	mr 29,4
	bl mapRegisterTemp
	lwz 5,0(28)
	lwz 9,4(28)
	const32 7,(0x801c0000+FCR31)	/* lwz r0,fcr31(r28) */
	const32 8,0x7c000026		/* mfcr sa */
	oris 10,7,0x1000
	rlwimi 8,3,21,6,10
	rlwimi 9,3,21,6,10
	mr 30,3
	cmpwi 27,0
	beq 1f
	/* The rules are for cr4. cr1 is 12 bits before it. */
	const32 6,0x018c6000
	rlwinm 11,9,21,27,31
	subi 11,11,12
	rlwimi 9,11,11,16,20
	cmpwi 5,0
	beq 1f
	subf 5,6,5
1:	cmpwi 5,0
	beq 1f
	open 3
	put 3,29
	put 3,7
	put 3,5
	put 3,8
	put 3,9
	put 3,10
	close 3,11,12
	b 2f
1:	open 3
	put 3,29
	put 3,7
	put 3,8
	put 3,9
	put 3,10
	close 3,11,12
2:	mr 3,30
	bl unmapRegisterTemp
	done
.Lnever:
	const32 3,(0x801c0000+FCR31)
	const32 4,0x5400024e		/* rlwinm r0,r0,0,9,7 */
	oris 5,3,0x1000
	bl ag_emit_triple
	leave compare_FP

	/* Moves between the register files go through the guest's memory. */
	enter MFC1
	field 16
	bl mapRegisterNew
	mr 29,3
	field 11
	bl flushFPR
	mr 3,29
	rlwinm 4,31,21,27,31
	li 5,0
	bl genFprAddress
	const32 3,0x80000000
	rlwimi 3,29,21,6,10
	rlwimi 3,29,16,11,15
	bl set_next_dst
	leave MFC1

	enter DMFC1
	field 16
	li 4,1
	bl ag_map64
	mr 29,3
	mr 28,4
	bl mapRegisterTemp
	mr 27,3
	field 11
	bl flushFPR
	const32 26,0x80000000
	b .Lpair
	finish ag_convert_DMFC1

	enter DMTC1
	field 16
	li 4,0
	bl ag_map64
	mr 29,3
	mr 28,4
	bl mapRegisterTemp
	mr 27,3
	field 11
	bl invalidateFPR
	const32 26,0x90000000
.Lpair:
	mr 3,27
	rlwinm 4,31,21,27,31
	li 5,1
	bl genFprAddress
	mr 3,26
	rlwimi 3,27,16,11,15
	addi 4,3,4
	rlwimi 3,29,21,6,10
	rlwimi 4,28,21,6,10
	bl ag_emit_pair
	mr 3,27
	bl unmapRegisterTemp
	leave DMTC1

	enter MTC1
	field 16
	bl mapRegister
	mr 29,3
	bl mapRegisterTemp
	mr 28,3
	field 11
	bl invalidateFPR
	mr 3,28
	rlwinm 4,31,21,27,31
	li 5,0
	bl genFprAddress
	const32 3,0x90000000
	rlwimi 3,29,21,6,10
	rlwimi 3,28,16,11,15
	bl set_next_dst
	mr 3,28
	bl unmapRegisterTemp
	leave MTC1

	enter CFC1
	rlwinm 5,31,21,27,31
	field 16
	cmpwi 5,31
	beq 1f
	cmpwi 5,0
	bne 3f
	bl mapRegisterNew
	const32 4,0x38000511		/* li rt,0x511 */
	b 2f
1:	bl mapRegisterNew
	const32 4,(0x801c0000+FCR31)
2:	rlwimi 4,3,21,6,10
	mr 3,4
	bl set_next_dst
3:	leave CFC1

	enter CTC1
	rlwinm 5,31,21,27,31
	field 16
	cmpwi 5,31
	bne 1f
	bl mapRegister
	const32 4,(0x901c0000+FCR31)
	rlwimi 4,3,21,6,10
	mr 3,4
	bl set_next_dst
1:	leave CTC1
#endif
