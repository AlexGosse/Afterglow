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
 * Arguments and results are those of the functions that are called. */
	.text
	.set LAST_PC,4
	.set COUNT,332
	.set STATUS,344
	.set EPC,352
	.set NEXT_INTERRUPT,944
	.set LLBIT,964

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
	entry ag_clock_interpret,decodeNInterpret,4
	entry ag_clock_status,dyna_cop0_status,3
	entry ag_clock_cop1,dyna_check_cop1_unusable,3
	entry ag_clock_eret,.Leret,3

	.globl ag_clock_mem
	.type ag_clock_mem,@function
ag_clock_mem:
	lis 12,dyna_mem@ha
	mr 11,7
	addi 12,12,dyna_mem@l
.Lcall:
	mflr 0
	lis 10,count_per_op@ha
	stwu 1,-16(1)
	stw 0,20(1)
	lwz 10,count_per_op@l(10)
	rlwinm 0,11,30,22,31
	stw 11,LAST_PC(28)
	mtctr 12
	mullw 0,0,10
	lwz 10,NEXT_INTERRUPT(28)
	add 0,0,17
	add 0,0,10
	stw 0,COUNT(28)
	bctrl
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
