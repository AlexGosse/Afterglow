/* Afterglow NES bus routines for Broadway. GPL v2 or later.
 * Derived from FCE Ultra input.cpp (BERO and Xodnizel).
 */
#if defined(__powerpc__) && (defined(HW_RVL) || defined(GEKKO)) && !defined(AFTERGLOW_PORTABLE)

/* Standard controller callback. r3 is the port (0 or 1).
 * Debugger reads never advance the saved byte counter. */
	.section .text.nes_read_pad,"ax",@progbits
	.balign 4
	.globl nes_read_pad
	.type nes_read_pad,@function
nes_read_pad:
	lis 4,nes_pad_bits@ha
	lis 5,fceuindbg@ha
	add 4,4,3
	lwz 5,fceuindbg@l(5)
	lbz 6,nes_pad_bits@l(4)
	cmpwi 5,0
	cmplwi 1,6,8
	addi 7,6,1
	bne .Lpad_peek
	stb 7,nes_pad_bits@l(4)
.Lpad_peek:
	bge 1,.Lpad_extended
.Lpad_bit:
	lis 8,joy@ha
	add 8,8,3
	lbz 8,joy@l(8)
	srw 3,8,6
	clrlwi 3,3,31
	blr
.Lpad_extended:
	lis 8,nes_four_score@ha
	lbz 8,nes_four_score@l(8)
	cmplwi 1,6,16
	cmpwi 8,0
	beq .Lpad_high
	bge 1,.Lpad_signature
	addi 3,3,2
	addi 6,6,-8
	b .Lpad_bit
.Lpad_signature:
	/* Four Score identification pulse on bit 19 (port 0) or 18 (port 1). */
	add 6,6,3
	xori 6,6,19
	cntlzw 6,6
	srwi 3,6,5
	blr
.Lpad_high:
	li 3,1
	blr
	.size nes_read_pad,.-nes_read_pad
#endif
