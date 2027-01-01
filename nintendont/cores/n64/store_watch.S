/* What translated code calls after a store to a page with translated code.
 * GPL-2.0-or-later. The portable build uses this file too, because the code
 * around the call keeps guest values in registers that C may change.
 *
 * ctr is the guest address in KSEG0 or KSEG1 and r0 the size in bytes, at
 * most 4 KiB. Everything but r0, ctr and cr6 is preserved. LR is loaded
 * again from the trampoline's frame, as it is after other calls. */
	.text
	.set FRAME,192
	.set LR_SLOT,12
	.set GPRS,24
	.set FPRS,64

	/* r6 the page's function tree or zero, for the address in r5. */
	.macro tree
	srwi 7,5,12
	li 6,0
	lbzx 8,9,7
	cmpwi 8,0
	rlwinm 7,5,12,20,29
	bne 1f
	addis 7,7,block_table@ha
	rlwinm 8,5,22,20,29
	lwz 7,block_table@l(7)
	cmpwi 7,0
	beq 1f
	lwzx 7,7,8
	cmpwi 7,0
	beq 1f
	lwz 6,8(7)
1:
	.endm

	.globl ag_store_watch
	.type ag_store_watch,@function
ag_store_watch:
	stwu 1,-FRAME(1)
	stw 3,GPRS(1)
	stw 4,GPRS+4(1)
	stw 5,GPRS+8(1)
	stw 6,GPRS+12(1)
	stw 7,GPRS+16(1)
	stw 8,GPRS+20(1)
	stw 9,GPRS+24(1)
	mflr 7
	mfctr 3
	mr 4,0
	mfcr 8
	stw 7,8(1)
	stw 8,12(1)
	lis 9,invalid_code@ha
	lwz 9,invalid_code@l(9)
	mr 5,3
.Lpage:
	tree
	cmpwi 6,0
	beq .Lempty
	/* Does any function here reach into r3..r3+r4? */
	add 8,3,4
.Lnode:
	lwz 7,0(6)
	lwz 0,0(7)
	cmplw 8,0
	lwz 7,4(7)
	ble .Lleft
	cmplw 3,7
	blt .Lhit
	lwz 6,8(6)
	b .Lnext
.Lleft:
	lwz 6,4(6)
.Lnext:
	cmpwi 6,0
	bne .Lnode
.Ldone:
	/* The store may go on in the next page. */
	add 7,3,4
	rlwinm 5,5,0,0,19
	addi 5,5,0x1000
	cmplw 5,7
	blt .Lpage
.Lback:
	lwz 8,12(1)
	lwz 7,8(1)
	mtcr 8
	mtctr 7
	lwz 3,GPRS(1)
	lwz 4,GPRS+4(1)
	lwz 5,GPRS+8(1)
	lwz 6,GPRS+12(1)
	lwz 7,GPRS+16(1)
	lwz 8,GPRS+20(1)
	lwz 9,GPRS+24(1)
	addi 1,1,FRAME
	lwz 0,LR_SLOT(1)
	mtlr 0
	bctr

	/* Nothing here now. Stop watching once neither this page nor the next
	 * one holds a function, at both of their addresses. */
.Lempty:
	stw 5,16(1)
	xoris 5,5,0x2000
	tree
	cmpwi 6,0
	bne .Lkeep
	rlwinm 7,5,20,21,31
	cmpwi 7,2047
	beq .Lclear
	addi 5,5,0x1000
	tree
	cmpwi 6,0
	bne .Lkeep
	xoris 5,5,0x2000
	tree
	cmpwi 6,0
	bne .Lkeep
.Lclear:
	lwz 5,16(1)
	li 8,0
	rlwinm 7,5,20,21,31
	addis 7,7,code_pages@ha
	stb 8,code_pages@l(7)
.Lkeep:
	lwz 5,16(1)
	b .Ldone

.Lhit:
	stw 10,GPRS+28(1)
	stw 11,GPRS+32(1)
	stw 12,GPRS+36(1)
	mfxer 7
	stw 7,20(1)
	.irp i,0,1,2,3,4,5,6,7,8,9,10,11,12,13
	stfd \i,FPRS+8*\i(1)
	.endr
	bl invalidate_func_range
	.irp i,0,1,2,3,4,5,6,7,8,9,10,11,12,13
	lfd \i,FPRS+8*\i(1)
	.endr
	lwz 7,20(1)
	mtxer 7
	lwz 10,GPRS+28(1)
	lwz 11,GPRS+32(1)
	lwz 12,GPRS+36(1)
	b .Lback
	.size ag_store_watch,.-ag_store_watch
