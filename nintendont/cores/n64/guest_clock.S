/* The guest's Count while translated code runs.
 * GPL-2.0-or-later. The portable build uses this file too, because both
 * converters write the same words.
 *
 * Translated code keeps r17 = Count - next_interrupt - t, where t is
 * ((pc & 0xfff) >> 2) * count_per_op. That does not change along straight
 * code. At the end of a page a whole page of ticks has to be added. A jump
 * adds a constant, and a
 * check for interrupts compares r17 plus a constant with zero. Count and
 * last_pc in memory are older then. C code reads both, and can move Count,
 * the next interrupt and the PC. So each call from translated code to C
 * comes here first: memory is brought up to date for the instruction that
 * makes the call, and r17 is worked out again from memory afterwards.
 *
 * cr7 holds the result of comparing CU1 in Status with zero, so a branch
 * tells translated code whether the floating-point unit is on. C code does
 * not keep cr7. It is worked out again after each call here, and code that
 * calls anything else has to do that itself.
 *
 * The guest registers in pins.inc go to memory and back at the same time.
 *
 * Arguments and results are those of the functions that are called. */
	.text
#include "pins.inc"
	.set LAST_PC,4
	.set COUNT,332
	.set STATUS,344
	.set CAUSE,348
	.set EPC,352
	.set NEXT_INTERRUPT,944
	.set LLBIT,964
	.set NO_CHECK,2772
	.set GPR,8
	.set MI_INTR,8*6+4

	/* pc is the register with the address of the calling instruction. */
	.macro entry name,function,pc
	.globl \name
	.type \name,@function
\name:
	lis 12,\function@ha
	mr 11,\pc
	addi 12,12,\function@l
	b .Lcall
	.size \name,.-\name
	.endm
	entry ag_clock_interpret,.Linterpret,4
	entry ag_status_in_c,.Lstatus,3
	entry ag_clock_cop1,dyna_check_cop1_unusable,3
	entry ag_clock_eret,.Leret,3

	/* Games switch interrupts off and on all the time. C only has to help
	 * if one is due or waiting, or if FR changes. r3 to r6 are those of
	 * dyna_cop0_status: PC, old and new Status, delay slot. */
	.globl ag_clock_status
	.type ag_clock_status,@function
ag_clock_status:
	rlwinm 5,5,0,13,11		/* without 0x80000 */
	lis 7,count_per_op@ha
	xor 0,4,5
	rlwinm 8,3,30,22,31
	andis. 0,0,0x400
	lwz 7,count_per_op@l(7)
	addi 8,8,1
	bne ag_status_in_c
	mullw 8,8,7
	lis 9,(ag_plain_registers+MI_INTR)@ha
	lwz 9,(ag_plain_registers+MI_INTR)@l(9)
	add. 8,8,17
	lwz 10,CAUSE(28)
	bge ag_status_in_c
	lwz 11,0(9)			/* as in check_interupt */
	lwz 0,4(9)
	and. 0,0,11
	ori 11,10,0x400
	rlwinm 11,11,0,30,24
	bne 1f
	rlwinm 11,10,0,22,20
1:	clrlwi 0,5,29
	cmpwi 0,1
	and 0,5,11
	bne 2f
	andi. 0,0,0xff00
	bne ag_status_in_c
2:	rlwinm 4,5,0,2,2
	stw 11,CAUSE(28)
	cmpwi 7,4,0
	stw 5,STATUS(28)
	li 3,0
	blr
	.size ag_clock_status,.-ag_clock_status

	.bss
	.balign 8
.Lpolled:
	.space 8			/* PC and r17 */
	.text
	/* r3 to r9 are those of dyna_mem: address, register, count, type, PC,
	 * delay slot, reverse. */
	.globl ag_clock_mem
	.type ag_clock_mem,@function
ag_clock_mem:
	addi 0,5,-1			/* one LW? */
	srwi 10,3,24
	or. 0,0,6
	cmplwi 1,10,0xa4
	bne .Lmem
	rlwinm 12,3,16,24,27
	bne 1,.Lmem
	lis 10,ag_plain_registers@ha
	rlwimi 12,3,1,28,28
	addi 10,10,ag_plain_registers@l
	lwzux 0,10,12
	slwi 11,4,3
	cmplw 0,3
	add 11,11,28
	bne .Lmem
	lwz 10,4(10)
	li 3,0
	lwz 9,0(10)
	srawi 0,9,31
	stw 9,(GPR+4)(11)
	stw 0,GPR(11)
	.macro also_in guest,host
	cmpwi 4,\guest
	bne 1f
	mr \host,9
1:
	.endm
	each_pin also_in
	/* A loop that waits for PI or SI can go on at the next interrupt, as
	 * one of them makes the device ready. A loop that waits for anything
	 * else may count how long it takes. */
	cmplwi 1,12,16*6
	andi. 0,9,3
	bltlr 1
	beqlr
	lis 10,.Lpolled@ha
	lwzu 11,.Lpolled@l(10)
	lwz 12,4(10)
	stw 7,0(10)
	cmpw 11,7
	stw 17,4(10)
	lis 5,count_per_op@ha
	bnelr
	lwz 5,count_per_op@l(5)
	subf 12,12,17
	slwi 6,5,5
	rlwinm 0,7,30,22,31
	cmplw 12,6
	mullw 0,0,5
	bgtlr
	neg 0,0
	cmpw 17,0
	bgelr
	mr 17,0
	blr
.Lmem:
	lis 12,dyna_mem@ha
	mr 11,7
	addi 12,12,dyna_mem@l
.Lcall:
	mflr 0
	mtctr 12
	lis 10,count_per_op@ha
	stwu 1,-16(1)
	stw 0,20(1)
	lwz 12,count_per_op@l(10)
	bl ag_pins_out
	rlwinm 0,11,30,22,31
	stw 11,LAST_PC(28)
	mullw 0,0,12
	lwz 10,NEXT_INTERRUPT(28)
	add 0,0,17
	add 0,0,10
	stw 0,COUNT(28)
	bctrl
	each_pin load_pin
	lis 4,count_per_op@ha
	lwz 5,LAST_PC(28)
	lwz 4,count_per_op@l(4)
	rlwinm 5,5,30,22,31
	lwz 6,COUNT(28)
	mullw 5,5,4
	lwz 7,NEXT_INTERRUPT(28)
	lwz 0,20(1)
	subf 6,7,6
	addi 1,1,16
	subf 17,5,6
	mtlr 0
	lwz 4,STATUS(28)
	rlwinm 4,4,0,2,2
	cmpwi 7,4,0
	blr
	.size ag_clock_mem,.-ag_clock_mem

	/* Store the guest registers of pins.inc. ag_unpinned is ag_wide_regs
	 * from when the dispatcher was left: what has become wide since then
	 * is still where the running code put it. Changes r0, r10 and cr0. */
	.macro store_if_pinned guest,host
	rlwinm. 0,10,(32-\guest),31,31
	bne 1f
	store_pin \guest,\host
1:
	.endm
	.globl ag_pins_out
	.type ag_pins_out,@function
ag_pins_out:
	lis 10,ag_unpinned@ha
	lwz 10,ag_unpinned@l(10)
	andis. 0,10,PINS_HI
	bne .Lsome
	andi. 0,10,PINS_LO
	bne .Lsome
	each_pin store_pin
	blr
.Lsome:
	each_pin store_if_pinned
	blr
	.size ag_pins_out,.-ag_pins_out

	/* The interpreter reads all 64 bits of its registers, and can leave
	 * more than 32 in one. Then the code that called it is out of date.
	 * Instructions of COP0 only use the lower halves. */
.Linterpret:
	srwi 6,3,26
	cmpwi 6,16
	bne 3f
	b decodeNInterpret
3:
	stwu 1,-32(1)
	mflr 0
	stw 0,36(1)
	stw 4,8(1)
	stw 5,12(1)
	bl ag_upper_halves
	bl decodeNInterpret
	stw 3,16(1)
	bl ag_find_wide
	cmpwi 3,0
	beq 1f
	bl ag_widen_regs
	lwz 3,16(1)
	lwz 5,12(1)
	or. 3,3,5			/* a delay slot cannot be left */
	bne 1f
	lwz 3,8(1)
	li 5,1
	addi 3,3,4
	stw 5,NO_CHECK(28)
	stw 3,16(1)
1:	lwz 3,16(1)
	lwz 0,36(1)
	addi 1,1,32
	mtlr 0
	blr

	/* Extend the sign of each register that has no bit in ag_wide_regs.
	 * Keeps r3 to r5. */
	.macro registers
	lis 9,r4300@ha
	lis 10,ag_wide_regs@ha
	addi 9,9,r4300@l
	lwz 10,ag_wide_regs@l(10)
	li 0,33
	clrlwi 11,10,31			/* HI and LO */
	mtctr 0
	rlwimi 11,11,1,30,30
	.endm
	.macro next
	srwi 10,10,1
	rlwimi 10,11,31,0,0
	.endm
	.globl ag_upper_halves
	.type ag_upper_halves,@function
ag_upper_halves:
	registers
1:	next
	andi. 0,10,1
	lwz 6,(GPR+8+4)(9)
	addi 9,9,8
	srawi 7,6,31
	bne 2f
	stw 7,GPR(9)
2:	bdnz 1b
	blr
	.size ag_upper_halves,.-ag_upper_halves

	/* The registers that have no bit and need one. */
	.globl ag_find_wide
	.type ag_find_wide,@function
ag_find_wide:
	registers
	li 3,0
	li 4,1
1:	next
	andi. 0,10,1
	lwz 6,(GPR+8+4)(9)
	lwz 8,(GPR+8)(9)
	addi 9,9,8
	srawi 7,6,31
	slwi 4,4,1
	cntlzw 5,4			/* HI and LO: bit 0 */
	srwi 5,5,5
	or 5,5,4
	bne 2f
	cmpw 7,8
	beq 2f
	or 3,3,5
2:	bdnz 1b
	blr
	.size ag_find_wide,.-ag_find_wide

	/* dyna_cop0_status goes on to the next instruction. That can be in the
	 * next page, where r17 would be another one. */
.Lstatus:
	stwu 1,-16(1)
	mflr 0
	stw 0,20(1)
	bl dyna_cop0_status
	cmpwi 3,0
	lis 4,count_per_op@ha
	bne 1f
	lwz 5,LAST_PC(28)
	lwz 4,count_per_op@l(4)
	lwz 6,COUNT(28)
	addi 5,5,-4
	subf 6,4,6
	stw 5,LAST_PC(28)
	stw 6,COUNT(28)
1:	lwz 0,20(1)
	addi 1,1,16
	mtlr 0
	blr

	/* Leave the exception handler. An interrupt may be due at once, now
	 * that Status allows it, so check_interupt moves the next one. */
.Leret:
	lwz 3,STATUS(28)
	stwu 1,-16(1)
	mflr 0
	stw 0,20(1)
	li 4,0
	rlwinm 3,3,0,31,29
	stw 4,LLBIT(28)
	stw 3,STATUS(28)
	bl check_interupt
	lwz 3,EPC(28)
	lis 4,ag_resume_pc@ha
	lwz 0,20(1)
	stw 3,LAST_PC(28)
	stw 3,ag_resume_pc@l(4)
	mtlr 0
	addi 1,1,16
	blr

	.bss
	.balign 4
	.globl ag_unpinned
ag_unpinned:
	.space 4
	.globl ag_resume_pc
ag_resume_pc:
	.space 4
	.text

	/* JR and JALR jump here with the address in r3, and with Count minus
	 * the next interrupt in r4. The assembly dispatcher has its own. */
#ifdef AFTERGLOW_PORTABLE
	.globl ag_return
	.type ag_return,@function
ag_return:
	lis 5,count_per_op@ha
	rlwinm 6,3,30,22,31
	lwz 5,count_per_op@l(5)
	mullw 6,6,5
	subf 17,6,4
	blr
	.size ag_return,.-ag_return
#endif
