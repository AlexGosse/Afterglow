/* Afterglow NES bus routines for Broadway. GPL v2 or later.
 * Derived from FCE Ultra input.cpp and cart.cpp (BERO and Xodnizel).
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

/* Map a bank wider than the chip, in 2 KiB pages. r3 pages, r4 RAM
 * flags, r5 address, r6 chip, r7 first page, r8 mask, r9 RAM, r10 count.
 * The bank starts on a count-page boundary, so its bits and x never
 * overlap. ((bank+x)&mask)-x = (bank&mask) - (x&~mask). */
	.section .text.nes_mirror_prg,"ax",@progbits
	.balign 4
	.globl nes_mirror_prg
	.type nes_mirror_prg,@function
nes_mirror_prg:
	cmpwi 6,0
	beq .Lunmapped
	and 7,7,8
	subf 6,5,6
	not 8,8
	slwi 7,7,11
	slwi 8,8,11
	add 6,6,7
	b .Lpages
.Lunmapped:
	li 8,0
	li 9,0
.Lpages:
	stw 6,0(3)
	stb 9,0(4)
	.macro page x
	andi. 11,8,(\x * 2048)
	stb 9,\x(4)
	subf 11,11,6
	stw 11,(\x * 4)(3)
	.endm
	.irp n,1,2,3
	page \n
	.endr
	cmpwi 10,4
	beqlr
	.irp n,4,5,6,7
	page \n
	.endr
	cmpwi 10,8
	beqlr
	.irp n,8,9,10,11,12,13,14,15
	page \n
	.endr
	blr
	.size nes_mirror_prg,.-nes_mirror_prg
#endif
