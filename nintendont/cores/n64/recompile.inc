/* Shared by the recompile_*.S files. The guest and host cursors live in
 * Recompile.c and the delay slot and COP1 flags in MIPS-to-PPC.c. Offsets
 * of R4300 and the register descriptors are checked by static assertions
 * next to those declarations. */
#include "pins.inc"
	.set PC_LAST,4
	.set GPR,8
	.set LOCAL_RS,284
	.set COP0,296
	.set COUNT,332
	.set STATUS,344
	.set EPC,352
	.set FCR31,940
	.set NEXT_INTERRUPT,944
	.set LLBIT,964
	.set NEXT_LRU,2768
	.set TWO16,2776
	.set CLOCK,17			/* see guest_clock.S */
	.set CODE_FUNC,30
	.set HOST_PTR,22		/* pointer k is r22+k, see genHostAccess */
	.set RAM_SIZE,14
	.set FUNC_LRU,12
	.set LR_SLOT,12

	.macro begin name
	.globl \name
	.type \name,@function
\name:
	.endm
	.macro finish name
	.size \name,.-\name
	.endm
	.macro addr reg,name
	lis \reg,\name@ha
	addi \reg,\reg,\name@l
	.endm
	.macro get reg,name
	lis \reg,\name@ha
	lwz \reg,\name@l(\reg)
	.endm

	/* Frame with r26..r31 saved. 8(1) and 12(1) are free for the body. */
	.macro frame
	stwu 1,-48(1)
	mflr 0
	stw 0,52(1)
	stmw 26,24(1)
	.endm
	.macro unframe
	lwz 0,52(1)
	lmw 26,24(1)
	mtlr 0
	addi 1,1,48
	.endm
	.macro done result=0
	unframe
	li 3,\result
	blr
	.endm

	/* Append words at the host cursor. Nothing else may emit, and no
	 * function may be called, between open and close. */
	.macro open cur
	lis \cur,ag_ppc_dst@ha
	lwz \cur,ag_ppc_dst@l(\cur)
	.set words,0
	.endm
	.macro put cur,reg
	stw \reg,words(\cur)
	.set words,words+4
	.endm
	/* Account for the words put since open (a constant number). */
	.macro close cur,tmp,tmp2
	lis \tmp,ag_code_length@ha
	lwz \tmp2,ag_code_length@l(\tmp)
	addi \cur,\cur,words
	addi \tmp2,\tmp2,(words/4)
	stw \tmp2,ag_code_length@l(\tmp)
	lis \tmp,ag_ppc_dst@ha
	stw \cur,ag_ppc_dst@l(\tmp)
	.endm

	/* The same for a number of words known only at run time. */
	.macro openv cur
	lis \cur,ag_ppc_dst@ha
	lwz \cur,ag_ppc_dst@l(\cur)
	addi \cur,\cur,-4
	.endm
	.macro closev cur,t1,t2,t3
	addi \cur,\cur,4
	lis \t1,ag_ppc_dst@ha
	lwz \t2,ag_ppc_dst@l(\t1)
	stw \cur,ag_ppc_dst@l(\t1)
	subf \t2,\t2,\cur
	lis \t1,ag_code_length@ha
	lwz \t3,ag_code_length@l(\t1)
	srwi \t2,\t2,2
	add \t3,\t3,\t2
	stw \t3,ag_code_length@l(\t1)
	.endm

	/* PC of the guest instruction read last. */
	.macro srcpc reg,t1,t2
	lis \reg,ag_src@ha
	lis \t1,ag_src_first@ha
	lis \t2,ag_addr_first@ha
	lwz \reg,ag_src@l(\reg)
	lwz \t1,ag_src_first@l(\t1)
	lwz \t2,ag_addr_first@l(\t2)
	subf \reg,\t1,\reg
	add \reg,\reg,\t2
	addi \reg,\reg,-4
	.endm
	/* LIS rd,value@ha and ADDI rd,rd,value@l, with rd in both words. */
	.macro address hi,lo,value,rd
	addis \hi,\value,1
	addi \hi,\hi,-0x8000
	srwi \hi,\hi,16
	oris \hi,\hi,(0x3c00+\rd*32)
	clrlwi \lo,\value,16
	oris \lo,\lo,(0x3800+\rd*33)
	.endm
	/* get_src_ticks: from the page's start to the instruction after the
	 * one read last. reg, t1 and t2 differ. */
	.macro ticks_here reg,t1,t2
	lis \reg,ag_src@ha
	lis \t1,ag_src_first@ha
	lwz \reg,ag_src@l(\reg)
	lwz \t1,ag_src_first@l(\t1)
	get \t2,ag_addr_first
	subf \reg,\t1,\reg
	clrlwi \t2,\t2,20
	get \t1,count_per_op
	add \reg,\reg,\t2
	srwi \reg,\reg,2
	mullw \reg,\reg,\t1
	.endm
	/* clock_ticks: the same for any address, which reg holds. */
	.macro ticks_at reg,t1
	get \t1,count_per_op
	rlwinm \reg,\reg,30,22,31
	mullw \reg,\reg,\t1
	.endm
	.macro const32 reg,value
	lis \reg,(\value)>>16
	.if (\value) & 0xffff
	ori \reg,\reg,(\value)&0xffff
	.endif
	.endm
