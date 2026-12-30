/* MP3 task and synthesis transform from Mupen64Plus RSP HLE mp3.c.
 * Copyright Bobby Smiles (2014), Richard Goedeken (2009), Hacktarux (2002).
 * GPL-2.0-or-later. Big-endian Broadway EABI.
 */
#ifndef AFTERGLOW_PORTABLE
	.section .rodata
	.balign 4
.Lweights:
	.short 0xfec4,0xf4fa,0xc5e4,0xe1c4,0x1916,0x4a50,0xa268,0x78ae
	.short 0xfb14,0xd4dc,0x31f2,0x8e3a,0xec84,0x61f8
	.short 0xffb2,0xfd3a,0xf10a,0xf854,0xbdae,0xcda0,0xe76c,0xdb94
	.short 0x1920,0x4b20,0xac7c,0x7c68,0xabec,0x9880,0xdae8,0x839c

	.text
	.globl mp3_task
	.type mp3_task,@function
mp3_task:
	mflr 0
	stwu 1,-112(1)
	stw 0,116(1)
	.irp r,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31
	stw \r,32+4*(\r-14)(1)
	.endr

	/* 8: scratch, 12: output DMA, 16: phase, 20: frame input,
	 * 24: last frame sentinel, 28: remaining blocks. DMA addresses
	 * need not be word-aligned, so retain the platform memcpy. */
	lwz 6,0(3)
	addi 3,3,5120
	stw 4,16(1)
	add 4,6,5
	stw 3,8(1)
	stw 4,12(1)
	addi 30,3,0x8a0
	addi 31,3,0xac0
	addi 6,3,0xe70
	stw 6,24(1)
	li 5,3
	stw 5,28(1)
	addi 3,3,0xce8
	li 5,8
	bl memcpy
.Lblock:
	lwz 3,8(1)
	lwz 4,12(1)
	addi 3,3,0xcf0
	addi 4,4,8
	stw 3,20(1)
	li 5,0x180
	bl memcpy

.Lframe:
	lwz 3,20(1)
	lwz 4,16(1)
	add 30,30,4
	add 31,31,4

	/* r14..29 hold v[0..15] throughout. r30 and r31 point to
	 * the current columns of the two rotating history banks. */
	/* Input order is a reflected binary sequence. Mirror each pair at
	 * the midpoint, reversing the pair for groups 1, 2, 4 and 7. */
	.macro gather reg,a,b,odd
	lha 4,\a(3)
	lha 5,62-\a(3)
	lha 6,\b(3)
	lha 7,62-\b(3)
	.if \odd
	lhz 8,28+2*(\reg-14)(11)
	lhz 9,30+2*(\reg-14)(11)
	subf 4,5,4
	subf 6,7,6
	mullw 4,4,8
	mullw 6,6,9
	srawi \reg,4,16
	srawi \reg+1,6,16
	.else
	add \reg,4,5
	add \reg+1,6,7
	.endif
	.endm

	.macro inputs odd
	gather 14,0,2,\odd
	gather 16,6,4,\odd
	gather 18,14,12,\odd
	gather 20,8,10,\odd
	gather 22,30,28,\odd
	gather 24,24,26,\odd
	gather 26,16,18,\odd
	gather 28,22,20,\odd
	.endm

	lis 11,.Lweights@ha
	addi 11,11,.Lweights@l
	inputs 0
	bl .Lbutterflies

	/* Even outputs. The final one-wide sums and Q16 differences are
	 * already paired in consecutive registers. */
	neg 14,14
	neg 16,16
	neg 3,15
	sth 15,0(30)
	sth 14,0x200(31)
	sth 3,0(31)
	sth 16,0x100(31)
	add 17,17,16
	sth 17,0x100(30)
	neg 3,18
	add 19,19,18
	add 20,20,20
	subf 21,19,21
	subf 19,20,19
	subf 18,20,18
	sth 3,0x180(31)
	sth 21,0x180(30)
	sth 18,0x80(31)
	sth 19,0x80(30)

	add 16,22,23
	add 24,24,24
	add 26,26,26
	slwi 28,28,2
	add 17,22,24
	subf 27,16,27
	add 3,25,16
	add 27,27,26
	subf 29,3,29
	subf 28,28,17
	subf 4,24,27
	add 23,23,28
	subf 25,27,25
	subf 26,26,22
	neg 22,22
	add 24,24,26
	neg 24,24
	sth 23,0x40(30)
	sth 4,0xc0(30)
	sth 25,0x140(30)
	sth 29,0x1c0(30)
	sth 26,0x140(31)
	sth 22,0x1c0(31)
	sth 28,0x40(31)
	sth 24,0xc0(31)

	/* Odd outputs use weighted differences. Double only after truncation. */
	lwz 3,20(1)
	inputs 1
	.irp r,14,15,16,17,18,19,20,21,26,27,29
	add \r,\r,\r
	.endr
	bl .Lbutterflies
	srawi 14,14,1
	neg 16,16
	add 18,18,14
	add 19,19,15
	add 20,20,20
	add 21,21,14
	add 20,20,14
	add 21,21,15
	subf 20,16,20
	add 21,21,17
	neg 3,14
	sth 3,0x1e0(31)
	add 24,24,24
	add 25,25,22
	add 26,26,26
	add 24,24,22
	add 25,25,23
	subf 26,26,18
	slwi 28,28,2
	subf 27,26,27
	sth 26,0x120(31)
	subf 28,28,20
	subf 27,19,27
	subf 29,21,29
	sth 28,0x20(31)
	add 28,28,15
	sth 28,0x20(30)
	sth 29,0x1e0(30)
	add 23,23,24
	add 15,15,20
	subf 20,20,24
	subf 15,15,23
	add 24,24,16
	subf 24,24,18
	subf 26,26,16
	sth 20,0x60(31)
	sth 24,0xa0(31)
	sth 26,0xe0(31)
	add 19,18,19
	subf 18,18,22
	subf 14,22,14
	subf 21,25,21
	subf 25,17,25
	subf 17,27,17
	add 27,27,16
	subf 25,19,25
	subf 16,16,19
	subf 16,23,16
	sth 18,0x160(31)
	sth 14,0x1a0(31)
	sth 21,0x1a0(30)
	sth 15,0x60(30)
	sth 25,0x160(30)
	sth 17,0x120(30)
	sth 27,0xe0(30)
	sth 16,0xa0(30)

	lwz 6,16(1)
	lwz 4,20(1)
	lwz 7,8(1)
	subf 3,6,30
	subf 30,6,31
	mr 31,3
	lis 5,n64_mp3_coefficients@ha
	addi 5,5,n64_mp3_coefficients@l
	addi 4,4,0x180
	addi 7,7,0xce8
	bl n64_mp3_window
	lwz 3,20(1)
	lwz 4,16(1)
	lwz 5,24(1)
	addi 3,3,64
	addi 4,4,-2
	cmplw 3,5
	rlwinm 4,4,0,27,30
	stw 3,20(1)
	stw 4,16(1)
	blt .Lframe

	lwz 3,12(1)
	lwz 4,24(1)
	li 5,0x180
	bl memcpy
	lwz 4,28(1)
	addi 3,3,0x180
	addic. 4,4,-1
	stw 3,12(1)
	stw 4,28(1)
	bne .Lblock
	lwz 0,116(1)
	.irp r,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31
	lwz \r,32+4*(\r-14)(1)
	.endr
	addi 1,1,112
	mtlr 0
	blr

	/* Paired butterflies. Preserve the low 32 bits of each product
	 * before shifting, including overflows of signed intermediates. */
	.macro pair a,b,c,d,k,l
	subf 3,\b,\a
	subf 4,\d,\c
	add \a,\a,\b
	add \c,\c,\d
	mullw 3,3,\k
	mullw 4,4,\l
	srawi \b,3,16
	srawi \d,4,16
	.endm
.Lbutterflies:
	lhz 5,0(11)
	lhz 6,2(11)
	lhz 7,4(11)
	lhz 8,6(11)
	pair 14,22,15,23,5,6
	pair 16,24,17,25,7,8
	lhz 5,8(11)
	lhz 6,10(11)
	lhz 7,12(11)
	lhz 8,14(11)
	pair 18,26,19,27,5,6
	pair 20,28,21,29,7,8
	lhz 5,16(11)
	lhz 6,18(11)
	lhz 7,20(11)
	lhz 8,22(11)
	pair 14,18,15,19,5,6
	pair 16,20,17,21,7,8
	pair 22,26,23,27,5,6
	pair 24,28,25,29,7,8
	lhz 5,24(11)
	lhz 6,26(11)
	pair 14,16,15,17,5,6
	pair 18,20,19,21,5,6
	pair 22,24,23,25,5,6
	pair 26,28,27,29,5,6
	li 5,0
	lis 6,1
	lis 7,2
	lis 8,5
	ori 5,5,0xb504
	ori 6,6,0x6a09
	ori 7,7,0xd413
	ori 8,8,0xa827
	pair 14,15,16,17,5,6
	pair 18,19,20,21,6,7
	pair 22,23,24,25,6,7
	pair 26,27,28,29,7,8
	blr
	.size mp3_task,.-mp3_task
#endif
