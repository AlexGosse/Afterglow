/* SPDX-License-Identifier: GPL-2.0-or-later
 * Afterglow / VBA-M, Broadway EABI. Leaf routines use volatile regs only.
 * Screen entries and palette RAM are little endian. Pixel buffers are native.
 */
	.text
	.balign 4
	.macro entry sym
	.globl \sym
	.type \sym,@function
\sym:
	.endm
	.macro finish sym
	blr
	.size \sym,.-\sym
	.endm

/* r3 = aligned map of 65536 RGB555 halfwords. Each group of 32 shares
 * green and blue. Advance both packed red channels by two per store. */
	entry ag_gba_map
	li 4,0
	li 5,2048
	mtctr 5
	lis 6,0x0800
	ori 6,6,0x0800
1:
	andi. 7,4,0x3e0
	rlwimi 7,4,22,27,31
	ori 8,7,0x400
	rlwimi 8,7,16,0,15
	.irp off,0,4,8,12,16,20,24,28,32,36,40,44,48,52,56,60
	stw 8,\off(3)
	.if \off != 60
	add 8,8,6
	.endif
	.endr
	addi 4,4,32
	addi 3,3,64
	bdnz 1b
	finish ag_gba_map

/* r3 = four CorePad button words, r4 = four VBA button words. */
	entry ag_gba_pads
	.irp off,0,4,8,12
	lwz 5,\off(3)
	andi. 6,5,15           /* A, B, Select, Start */
	rlwimi 6,5,2,24,25     /* Up, Down */
	rlwimi 6,5,29,27,27    /* Right */
	rlwimi 6,5,31,26,26    /* Left */
	rlwimi 6,5,29,23,23    /* R */
	rlwimi 6,5,31,22,22    /* L */
	srwi 7,6,1
	and 7,7,6
	andi. 7,7,0x50         /* simultaneous presses on each axis */
	mulli 7,7,3
	andc 6,6,7
	stw 6,\off(4)
	.endr
	finish ag_gba_pads

/* r3 = 240 sprite/window words. 0x80000000 is the transparent sentinel. */
	entry ag_gba_clear
	li 4,15
	mtctr 4
	lis 5,0x8000
	addi 3,3,-4
1:
	.irp off,4,8,12,16,20,24,28,32,36,40,44,48,52,56,60
	stw 5,\off(3)
	.endr
	stwu 5,64(3)
	bdnz 1b
	finish ag_gba_clear

/* r3 = destination, r4 = line mix, r5 = native color map, r6 = GB border
 * in pixels. GBA pixels have an extra high halfword of priority flags.
 * gbLineMix is word aligned. The destination may start on an odd pixel.
 * Update forms on the final pixel advance both pointers by 16 pixels. */
	.macro scanline sym, groups, stride
	entry \sym
	li 7,\groups
	mtctr 7
	addi 3,3,-2
	.if \stride == 4
	addi 4,4,-2
	.else
	addi 4,4,-4
	.endif
1:
	.irp x,0,4,8,12
	.if \stride == 4
	lhz 7,(\x+1)*4(4)
	lhz 8,(\x+2)*4(4)
	lhz 9,(\x+3)*4(4)
	.if \x == 12
	lhzu 10,64(4)
	.else
	lhz 10,(\x+4)*4(4)
	.endif
	.irp reg,7,8,9,10
	slwi \reg,\reg,1
	.endr
	.else
	lwz 11,2*\x+4(4)
	.if \x == 12
	lwzu 12,32(4)
	.else
	lwz 12,2*\x+8(4)
	.endif
	rlwinm 7,11,17,15,30
	rlwinm 8,11,1,15,30
	rlwinm 9,12,17,15,30
	rlwinm 10,12,1,15,30
	.endif
	.irp reg,7,8,9,10
	lhzx \reg,5,\reg
	.endr
	sth 7,2*\x+2(3)
	sth 8,2*\x+4(3)
	sth 9,2*\x+6(3)
	.if \x == 12
	sthu 10,32(3)
	.else
	sth 10,2*\x+8(3)
	.endif
	.endr
	bdnz 1b
	li 7,0
	.if \stride == 2
	slwi 6,6,1
	add 3,3,6
	.endif
	sth 7,2(3)
	finish \sym
	.endm
	scanline ag_gba_line,15,4
	scanline ag_gb_line,10,2

/* r3 = map entry, r4 = y, r5 = tile data, r6 = palette, r7 = priority,
 * r8 = eight output words. Palette index zero is transparent in each bank.
 * 4bpp pixels are stored low nibble first, including on a big-endian host. */
	.macro pixel bpp, x, out
	.if \bpp == 8
	lbz 10,\x(5)
	slwi. 10,10,1
	.else
	lbz 10,\x/2(5)
	.if (\x & 1)
	rlwinm. 10,10,29,27,30
	.else
	rlwinm. 10,10,1,27,30
	.endif
	.endif
	lis 11,0x8000
	beq 3f
	lhbrx 11,6,10
	or 11,11,7
3:
	stw 11,\out(8)
	.endm

	.macro tile sym, bpp, shift
	entry \sym
	lhbrx 9,0,3
	.if \bpp == 4
	rlwinm 10,9,25,23,26   /* palette bank * 32 bytes */
	add 6,6,10
	.endif
	andi. 10,9,0x0800
	beq 1f
	xori 4,4,7             /* vertical flip */
1:
	andi. 4,4,7
	andi. 10,9,0x03ff
	slwi 10,10,3
	or 10,10,4
	slwi 10,10,\shift      /* (tile * 8 + row) * bytes per row */
	add 5,5,10
	andi. 10,9,0x0400
	bne 2f
	.irp pos,0,1,2,3,4,5,6,7
	pixel \bpp,\pos,4*\pos
	.endr
	blr
2:
	.irp pos,0,1,2,3,4,5,6,7
	pixel \bpp,\pos,28-4*\pos
	.endr
	finish \sym
	.endm
	tile ag_gba_tile8,8,3
	tile ag_gba_tile4,4,2
