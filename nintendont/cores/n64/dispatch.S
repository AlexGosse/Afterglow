/* Wii64 compiled-block dispatcher, based on Wrappers.c by Mike Slegeir.
 * GPL-2.0-or-later. The emitted guest blocks have a private calling
 * convention. r27..r31 and 12(sp) must match Wrappers.h exactly.
 */
#if !defined(AFTERGLOW_PORTABLE) && !defined(PROFILE) && !defined(COMPARE_CORE)
	.text
#include "pins.inc"
	/* r22 virtual PC, r23 physical PC, r24 page, r25 block then entry,
	 * r26 pending branch, r30 source function, r21 destination function.
	 * r18 recent entries. Translated code has guest registers in r19 to r22
	 * and r26, see pins.inc. None of what is there survives it.
	 * r14 ram_size, r15 the LRU stamp that linked jumps store,
	 * r16 count_per_op, r17 the clock of translated code (guest_clock.S).
	 * It is worked out when that code is entered, from Count in memory. */
	/* Translated code changes r23, r24 and r25. */
	.macro pageblock
	rlwinm 5,22,12,20,29
	rlwinm 6,22,22,20,29
	addis 5,5,block_table@ha
	lwz 5,block_table@l(5)
	lwzx 25,5,6
	.endm
	.macro entry
	lwz 5,0(21)
	lwz 6,28(21)
	subf 5,5,22
	clrrwi 5,5,2
	lwzx 25,6,5
	.endm
	.macro allocblock
	li 3,1
	li 4,12
	bl N64_Calloc
	mr 4,3
	mr 3,24
	bl block_set
	pageblock
	.endm

	/* 4096 entries of 16 bytes, found by the address within 16 KiB: guest PC,
	 * generation, function, code. The valid generation is before them. Only
	 * direct-mapped PCs, a mapped page can change under its address.
	 * r3 is the entry and r6 the generation that is valid now. */
	.macro recent
	rlwinm 3,22,2,16,27
	lwz 6,-4(18)
	add 3,18,3
	.endm

	.globl dynarec
	.type dynarec,@function
dynarec:
	mflr 0
	stwu 1,-96(1)
	stw 0,100(1)
	stw 14,28(1)
	stw 15,24(1)
	mfcr 0
	stw 0,16(1)
	stw 2,20(1)
	stw 16,88(1)
	stw 17,92(1)
	stw 18,80(1)
	stw 19,84(1)
	stw 20,32(1)
	stw 21,36(1)
	stw 22,40(1)
	stw 23,44(1)
	stw 24,48(1)
	stw 25,52(1)
	stw 26,56(1)
	stw 27,60(1)
	stw 28,64(1)
	stw 29,68(1)
	stw 30,72(1)
	stw 31,76(1)
	lis 28,r4300@ha
	addi 28,28,r4300@l
	lis 14,ram_size@ha
	lis 16,count_per_op@ha
	lwz 14,ram_size@l(14)
	lwz 16,count_per_op@l(16)
	lis 18,ag_recent@ha
	addi 18,18,ag_recent@l
	mr 22,3
	li 26,0
	bl ag_registers_in		/* C code may have changed them */
	lwz 4,960(28)
	cmpwi 4,0
	bne .Lexit
.Ldispatch:
	lis 20,invalid_code@ha
	lwz 20,invalid_code@l(20)
	/* Clean direct-mapped aliases need no writes or TLB lookup. Read
	 * both flags before deciding. Use the shared helper on a dirty pair. */
	srwi 4,22,30
	srwi 24,22,12
	cmpwi 4,2
	bne .Ltranslate
	xoris 5,24,2
	lbzx 4,20,24
	lbzx 5,20,5
	or. 5,4,5
	bne .Ltranslate
	/* A recent entry names both the function and its code, so neither
	 * the page's tree nor the function's own table has to be read. */
	recent
	lwz 5,0(3)
	lwz 4,4(3)
	cmpw 5,22
	cmpw 1,4,6
	bne .Ltree
	beq 1,.Lrecent
.Ltree:
	pageblock
	mr 23,22
	cmpwi 25,0
	bne .Llookup
	b .Lnew
.Ltranslate:
	mr 3,22
	bl update_invalid_addr
	cmpwi 3,0
	beq .Lfault
.Ltranslated:
	pageblock
	mr 23,3
	srwi 24,22,12
	cmpwi 25,0
	beq .Lnew
	lbzx 4,20,24
	cmpwi 4,0
	bne .Ldirty
.Llookup:
	addi 3,25,8
	mr 4,22
	bl find_func
	mr. 21,3
	beq .Lcompile
	entry
	cmpwi 25,0
	beq .Lhole
	andi. 0,25,1
	bne .Lresume
	srwi 4,22,30
	cmpwi 4,2
	bne .Lfound
	recent
	stw 22,0(3)
	stw 6,4(3)
	stw 21,8(3)
	stw 25,12(3)
.Lfound:
#ifdef USE_RECOMP_CACHE
	/* The common LRU update is just a timestamp. Use the existing heap
	 * rebuild for both unsigned wrap and the 0x80000000 threshold. */
	lwz 5,2768(28)
	cmpwi 5,0
	blt .Loverflow
	addi 6,5,1
	stw 5,12(21)
	stw 6,2768(28)
#endif
.Lready:
	cmpwi 26,0
	beq .Lrun
	mr 3,30
	bl func_was_freed
	cmpwi 3,0
	bne .Lrun
	mr 3,30
	mr 4,26
	mr 5,21
	mr 6,25
	bl RecompCache_Link
.Lrun:
	bl clear_freed_funcs
	lis 4,fpr_odd_base@ha
	lis 5,rdram@ha
	lwz 27,fpr_odd_base@l(4)
	lwz 29,rdram@l(5)
	lwz 6,4(28)
	lwz 7,332(28)
	lwz 8,944(28)
	lwz 15,2768(28)
	lwz 9,344(28)
	rlwinm 6,6,30,22,31
	rlwinm 9,9,0,2,2
	mullw 6,6,16
	subf 7,8,7
	cmpwi 7,9,0		/* see guest_clock.S */
	subf 17,6,7
	lis 10,ag_wide_regs@ha
	mtctr 25
	lwz 10,ag_wide_regs@l(10)
	lis 11,ag_unpinned@ha
	mr 30,21
	lis 9,.Lreturned@ha
	stw 10,ag_unpinned@l(11)
	addi 9,9,.Lreturned@l
	li 31,0
	stw 9,12(1)
	each_pin load_pin
.Lenter:
	bctrl
.Lreturned:
	/* blr preserves LR; blrl reports the source branch as LR - 4, and
	 * r30 is its function then. */
	mflr 11
	bl ag_pins_out
	lwz 9,12(1)
	lwz 4,2772(28)
	rlwinm 5,3,30,22,31
	stw 3,0(28)
	mr 22,3
	mullw 5,5,16
	cmpwi 1,4,0
	cmpw 11,9
	addi 26,11,-4
	bne .Lcheck
	li 26,0
.Lcheck:
	/* If C code changed the PC, Count and last_pc are right already. */
	bne 1,.Lnext
	add 5,5,17
.Lcount:
	lwz 6,944(28)
	cmpwi 5,0
	stw 22,4(28)
	add 6,6,5
	stw 6,332(28)
	bge .Linterrupt
.Lnext:
	lwz 4,960(28)
	li 5,0
	stw 5,2772(28)
	cmpwi 4,0
	beq .Ldispatch
.Lexit:
	stw 22,0(28)
	bl ag_upper_halves		/* and it may look at them */
	lwz 0,16(1)
	mtcrf 0x38,0
	lwz 0,100(1)
	lwz 2,20(1)
	lwz 14,28(1)
	lwz 15,24(1)
	lwz 16,88(1)
	lwz 17,92(1)
	lwz 18,80(1)
	lwz 19,84(1)
	lwz 20,32(1)
	lwz 21,36(1)
	lwz 22,40(1)
	lwz 23,44(1)
	lwz 24,48(1)
	lwz 25,52(1)
	lwz 26,56(1)
	lwz 27,60(1)
	lwz 28,64(1)
	lwz 29,68(1)
	lwz 30,72(1)
	lwz 31,76(1)
	mtlr 0
	addi 1,1,96
	blr

.Lrecent:
	lwz 21,8(3)
	lwz 25,12(3)
	b .Lfound
.Lfault:
	li 26,0
	lwz 22,0(28)
	mr 3,22
	bl update_invalid_addr
	b .Ltranslated
.Linterrupt:
	li 26,0
	lis 4,ag_resume_pc@ha
	stw 22,ag_resume_pc@l(4)
	bl gen_interupt
	lwz 22,0(28)
	b .Lnext
.Lnew:
	allocblock
	cmpwi 25,0
	bne .Linit
	li 3,1
	bl release
	allocblock
.Linit:
	clrrwi 4,22,12
	mr 3,25
	stw 4,4(25)
	bl init_block
	pageblock
	b .Llookup
.Ldirty:
	bl ag_forget_entries
	mr 3,25
	li 4,0
	bl invalidate_block
	pageblock
	b .Llookup
	/* This entry is only for going on after an interrupt. */
.Lresume:
	lis 4,ag_resume_pc@ha
	lwz 5,ag_resume_pc@l(4)
	li 0,0
	cmpw 5,22
	bne .Lhole
	stw 0,ag_resume_pc@l(4)
	subi 25,25,1
	b .Lfound
.Lhole:
	pageblock
.Lcompile:
	/* Compiling can move, split or extend the functions of the page. */
	bl ag_forget_entries
	clrrwi 3,23,12
	bl fast_mem_access
	stw 3,0(25)
	pageblock
	mr 3,25
	mr 4,22
	bl recompile_block
	mr 21,3
	entry
	b .Lready
#ifdef USE_RECOMP_CACHE
.Loverflow:
	mr 3,21
	bl RecompCache_Update
	entry
	clrrwi 25,25,1
	b .Lready
#endif
	.size dynarec,.-dynarec

	/* JR and JALR come here with the address in r3, and with Count minus
	 * the next interrupt in r4. Most go to a recent entry. Whatever makes
	 * one unusable drops it: freed, moved or changed code. A request to
	 * stop has to wait for the next interrupt or for a new entry. */
	.globl ag_return
	.type ag_return,@function
ag_return:
	rlwinm 5,3,30,22,31
	rlwinm 7,3,2,16,27
	mullw 5,5,16
	cmpwi 4,0
	lwzux 9,7,18
	lwz 6,-4(18)
	lwz 8,4(7)
	lwz 0,12(7)
	cmpw 1,9,3
	lwz 11,8(7)
	cmpw 6,8,6
	subf 17,5,4
	bge .Lleft
	mtctr 0
	bne 1,.Lleft
	bne 6,.Lleft
#ifdef USE_RECOMP_CACHE
	stw 15,12(11)
#endif
	bctr
.Lleft:
	bl ag_pins_out
	stw 3,0(28)
	mr 22,3
	li 26,0
	mr 5,4
	b .Lcount
	.size ag_return,.-ag_return
#endif
