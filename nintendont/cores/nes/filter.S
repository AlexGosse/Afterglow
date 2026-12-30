/* FCEUX output filtering for Broadway. GPL v2 or later, as in filter.cpp.
 * Fixed-point operations preserve the original signed shifts and carries.
 * All 64-bit register pairs are named high,low. Memory is big-endian.
 */
#if defined(__powerpc__) && (defined(HW_RVL) || defined(GEKKO)) && !defined(AFTERGLOW_PORTABLE)
	.macro routine name
	.section .text.\name,"ax",@progbits
	.balign 4
	.globl \name
	.type \name,@function
\name:
	.endm

/* Low 32 bits of a 64-bit right shift. */
	.macro narrow dst,hi,lo,bits
	srwi \dst,\lo,\bits
	rlwimi \dst,\hi,32-\bits,0,\bits-1
	.endm

/* r3 = samples, r4 = count, r5 = history. Starting at zero, each new
 * history lies between its previous value and a signed 32-bit target.
 * Avoid overflowing the difference by splitting before subtraction:
 *     h += floor((target - h)/8) = h + target/8 - ceil(h/8)
 * target is a multiple of 65536. subfic sets carry exactly when h has
 * no remainder, so subfe subtracts the extra 1 only for a nonzero tail. */
	routine nes_lowpass
	cmpwi 4,0
	blelr
	mtctr 4
	lwz 7,4(5)
	addi 3,3,-4
.Llow:
	lha 8,6(3)
	srawi 10,7,3
	clrlwi 9,7,29
	subfic 9,9,0
	slwi 8,8,13
	subfe 7,10,7
	add 7,7,8
	srawi 10,7,16
	stwu 10,4(3)
	bdnz .Llow
	srawi 6,7,31
	stw 6,0(5)
	stw 7,4(5)
	blr
	.size nes_lowpass,.-nes_lowpass

/* Add ((signed double-word difference) * positive multiplier) >> 16.
 * The high product includes the unsigned carry from the low word.
 * Difference is r14:r15, scratch r16:r17. */
	.macro update hi,lo,mul
	mulhwu 16,15,\mul
	mullw 17,14,\mul
	mullw 15,15,\mul
	add 16,16,17
	narrow 15,16,15,16
	srawi 16,16,16
	addc \lo,\lo,15
	adde \hi,\hi,16
	.endm

/* r3/r4 = input/output, r5 = count, r6/r7 = filter multipliers,
 * r8 = volume multiplier, r9/r10 = two 64-bit history pointers.
 * Clear the input before storing output, including the in-place case. */
	routine nes_filter
	cmpwi 5,0
	blelr
	stwu 1,-32(1)
	stw 9,8(1)
	stw 10,12(1)
	stw 14,16(1)
	stw 15,20(1)
	stw 16,24(1)
	stw 17,28(1)
	mtctr 5
	lwz 11,0(9)
	lwz 12,4(9)
	lwz 9,0(10)
	lwz 10,4(10)
	addi 3,3,-4
	addi 4,4,-4
.Lfilter:
	lwzu 15,4(3)
	li 14,0
	mulhw 5,15,8
	mullw 0,15,8
	stw 14,0(3)
	subfc 15,12,0
	subfe 14,11,5
	update 11,12,6
	subfc 15,12,0
	subfe 14,11,5
	subfc 15,10,15
	subfe 14,9,14
	update 9,10,7
	subfc 15,0,12
	subfe 14,5,11
	addc 15,15,10
	adde 14,14,9
	narrow 15,14,15,16
	extsh 16,15
	cmpw 15,16
	beq .Lfiltered
	srawi 15,15,31
	xori 15,15,32767
.Lfiltered:
	stwu 15,4(4)
	bdnz .Lfilter
	lwz 3,8(1)
	lwz 4,12(1)
	stw 11,0(3)
	stw 12,4(3)
	stw 9,0(4)
	stw 10,4(4)
	lwz 14,16(1)
	lwz 15,20(1)
	lwz 16,24(1)
	lwz 17,28(1)
	addi 1,1,32
	blr
	.size nes_filter,.-nes_filter

/* r3/r4 = input/output, r5 = exclusive 16.16 phase limit,
 * r6 = NES_Resample from kernels.h. Keep the event cursors across
 * windows. A negative event count selects the direct FIR for the block.
 * The stack provides linkage, argument space, and two FIR outputs. */
	routine nes_resample
	mflr 0
	stw 0,4(1)
	stwu 1,-128(1)
	stmw 14,56(1)
	mr 14,3
	mr 15,4
	mr 16,5
	mr 17,6
	lwz 22,0(17)       /* first active position */
	lwz 23,4(17)       /* and its delta */
	lwz 24,8(17)       /* prefix sums */
	lwz 25,12(17)      /* direct coefficients */
	lwz 18,16(17)      /* taps */
	lwz 19,20(17)      /* step */
	lwz 20,24(17)      /* current phase */
	lwz 26,28(17)      /* unexpired events */
	li 21,0            /* output count */
	slwi 3,18,2
	lwzx 27,24,3       /* prefix[taps] */
.Lwindow:
	cmplw 20,16
	bge .Ldone
	srwi 4,20,16
	subf 3,18,4        /* b = (phase >> 16) - taps */
	cmpwi 26,0
	blt .Ldense

	/* FIRSparse: discard events through b, then start both accumulators
	 * at in[b] * total and in[b+1] * total. Only expiration advances
	 * the persistent cursors. Adjacent windows can overlap. */
	addi 4,4,1         /* inclusive end b + taps + 1 */
	beq .Lflat_end
.Lexpire:
	lwz 5,0(22)
	cmplw 5,3
	bgt .Lbase
	addi 22,22,4
	addi 23,23,4
	addic. 26,26,-1
	bne .Lexpire
.Lflat_end:
	mr 5,16
	b .Lflat
.Lbase:
	cmplw 5,4
	bgt .Lflat_until
	slwi 3,3,2
	add 3,3,14
	lwz 5,0(3)
	lwz 6,4(3)
	mulhw 7,5,27
	mullw 8,5,27
	mulhw 9,6,27
	mullw 10,6,27
	mtctr 26
	addi 28,22,-4
	addi 29,23,-4
.Levent:
	lwzu 5,4(28)
	cmplw 5,4
	bgt .Lround
	subf 5,5,4
	lwzu 6,4(29)
	slwi 5,5,2
	add 5,5,24
	lwz 11,0(5)
	lwz 12,4(5)
	mullw 30,11,6
	mulhw 31,11,6
	mullw 0,12,6
	mulhw 3,12,6
	addc 8,8,30
	adde 7,7,31
	addc 10,10,0
	adde 9,9,3
	bdnz .Levent
.Lround:
	narrow 3,7,8,6
	narrow 4,9,10,6
	b .Linterp

	/* No transition in either window: the two FIR sums are equal.
	 * Keep the original narrowing before the signed shift. Reuse that
	 * sample until floor(phase) + 1 reaches the next event, or EOF. */
.Lflat_until:
	addi 5,5,-1
	slwi 5,5,16
.Lflat:
	slwi 3,3,2
	lwzx 6,14,3
	mulhw 7,6,27
	mullw 8,6,27
	narrow 3,7,8,6
	srawi 3,3,11
.Lrepeat:
	add 20,20,19
	stw 3,0(15)
	cmplw 20,5
	addi 15,15,4
	addi 21,21,1
	blt .Lrepeat
	b .Lwindow

.Ldense:
	slwi 3,3,2
	add 3,14,3
	mr 4,25
	mr 5,18
	addi 6,1,40
	addi 7,1,44
	bl nes_fir_pair
	lwz 3,40(1)
	lwz 4,44(1)
.Linterp:
	/* Signed 64-bit linear interpolation, then a single >> 27. */
	clrlwi 5,20,16
	lis 6,1
	subf 6,5,6
	mullw 7,3,6
	mulhw 8,3,6
	mullw 9,4,5
	mulhw 10,4,5
	addc 7,7,9
	adde 8,8,10
	narrow 3,8,7,27
	stw 3,0(15)
	addi 15,15,4
	addi 21,21,1
	add 20,20,19
	b .Lwindow
.Ldone:
	stw 20,24(17)
	mr 3,21
	lmw 14,56(1)
	addi 1,1,128
	lwz 0,4(1)
	mtlr 0
	blr
	.size nes_resample,.-nes_resample
#endif
