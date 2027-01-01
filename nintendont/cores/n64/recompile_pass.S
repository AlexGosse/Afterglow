/* Wii64 branch discovery and destination patching, after Recompile.c
 * Copyright (C) 2007-2010 Mike Slegeir. GPL-2.0-or-later. */
#ifndef AFTERGLOW_PORTABLE
	.text
	.globl ag_scan_mips
	.type ag_scan_mips,@function
ag_scan_mips:
	/* r3 MIPS page base, r4 first guest PC, r5 pre-cleared flags.
	 * r6 first word index, r8 page bits within a J/JAL target, r9 index.
	 * The original scanner stops at a wrapped final page boundary. */
	rlwinm 6,4,30,22,31
	rlwinm 8,4,30,6,21
	rlwinm 10,4,0,0,19
	addic. 10,10,4096
	beq .Lpage
	li 7,1
	mr 9,6
	slwi 10,6,2
	add 3,3,10
.Lread:
	lwz 10,0(3)
	srwi 11,10,26
	cmplwi 11,23
	bgt .Lnext
	cmplwi 11,3
	ble .Llow
	/* BEQ through BGTZ and their likely variants (opcodes 4..7,20..23). */
	andi. 12,11,12
	cmpwi 12,4
	beq .Lcompare
	cmpwi 11,17
	beq .Lcop1
	cmpwi 11,16
	bne .Lnext
	andi. 12,10,63
	cmpwi 12,24
	bne .Lnext
	addi 3,9,1
	blr
.Lcop1:
	rlwinm 12,10,11,27,31
	li 0,0
	cmpwi 12,8
	beq .Lbranch
.Lnext:
	addi 9,9,1
	addi 3,3,4
	cmplwi 9,1024
	blt .Lread
.Lpage:
	li 3,1024
	blr
.Llow:
	cmpwi 11,1
	beq .Lregimm
	blt .Lspecial
	/* Absolute J/JAL targets must be on this page and at or after
	 * the current function start. The top four PC bits are implicit. */
	rlwinm 12,10,0,6,21
	cmplw 12,8
	bne 1f
	clrlwi 12,10,22
	cmplw 12,6
	blt 1f
	stbx 7,5,12
1:	cmpwi 11,3
	beq .Lcontinue
	addi 3,9,2
	blr
.Lspecial:
	andi. 12,10,63
	cmpwi 12,9
	beq .Lcontinue
	cmpwi 12,8
	bne .Lnext
	addi 3,9,2
	blr
	/* What follows a branch that is always taken, or is returned to,
	 * starts anew. After others the registers stay mapped. r0 is not zero
	 * for the former. */
.Lregimm:
	rlwinm 12,10,11,27,31		/* rs */
	cntlzw 12,12
	rlwinm 0,10,0,11,11		/* links */
	rlwimi 0,12,27,31,31		/* rs is r0 */
	b .Lbranch
.Lcompare:
	rlwinm 12,10,11,27,31
	andi. 0,11,2
	bne 1f
	rlwinm 0,10,16,27,31		/* rt, or r0 for BLEZ and BGTZ */
	b 2f
1:	li 0,0
2:	xor 12,12,0
	cntlzw 0,12
	srwi 0,0,5
.Lbranch:
	extsh 12,10
	add 12,12,9
	addi 12,12,1
	cmplw 12,6
	blt 1f
	cmplwi 12,1024
	bge 1f
	stbx 7,5,12
1:	cmpwi 0,0
	bne .Lcontinue
	addi 9,9,2
	addi 3,3,8
	cmplwi 9,1024
	blt .Lread
	b .Lpage
.Lcontinue:
	addi 9,9,2
	addi 3,3,8
	cmplwi 9,1024
	bge .Lpage
	stbx 7,5,9
	b .Lread
	.size ag_scan_mips,.-ag_scan_mips

	.globl ag_patch_jumps
	.type ag_patch_jumps,@function
ag_patch_jumps:
	/* r3 jump_node array, r4 count, r5 first source word, r6 guest
	 * address, r7 MIPS-to-PPC address table, r8 original block address.
	 * Keep all offsets in bytes until recording the new word distance. */
	cmpwi 4,0
	beqlr
	mtctr 4
	rlwinm 8,8,0,0,3
	/* Normalize the guest jump displacement to a byte offset in
	 * code_addr. Absolute targets reuse the high nibble of the block. */
	subf 8,6,8
.Lfix:
	lwz 9,4(3)
	lwz 10,16(3)
	lwz 12,0(9)
	andi. 0,10,4
	bne .Lknown
	lwz 11,8(3)
	andi. 0,10,2
	bne .Lcall
	andi. 0,10,1
	slwi 11,11,2
	bne .Labsolute
	lwz 10,0(3)
	subf 10,5,10
	add 11,11,10
	b .Ldestination
.Labsolute:
	add 11,11,8
.Ldestination:
	lwzx 11,7,11
	subf 11,9,11
	srawi 0,11,2
	stw 0,12(3)
	b .Lwide
.Lcall:
	subf 11,9,11
.Lwide:
	rlwimi 12,11,0,6,29
	stw 12,0(9)
	addi 3,3,20
	bdnz .Lfix
	blr
.Lknown:
	lwz 11,12(3)
	andi. 0,10,1
	beq 1f
	rlwimi 12,11,2,6,29
	b 2f
1:	rlwimi 12,11,2,16,29
2:	stw 12,0(9)
	addi 3,3,20
	bdnz .Lfix
	blr
	.size ag_patch_jumps,.-ag_patch_jumps
#endif
