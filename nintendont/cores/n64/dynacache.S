/* Wii64 compiled function cache, based on FuncTree.c and Recompile.c by
 * Mike Slegeir and Mupen64 r4300.c by Hacktarux. GPL-2.0-or-later.
 * Preserve half-open guest ranges, page aliases and the conservative
 * overflow rule for links into code that moved during recompilation.
 */
#if !defined(AFTERGLOW_PORTABLE) && !defined(PROFILE)
	.text
	.macro begin name
	.globl \name
	.type \name,@function
\name:
	.endm
	.macro finish name
	.size \name,.-\name
	.endm

	/* The most frequent lookup needs only the function, not the parent
	 * link. Keep the function pointer in r3 across both comparisons. */
	begin find_func
	lwz 5,0(3)
.Ltest:
	cmpwi 5,0
	beq .Lmiss
	lwz 3,0(5)
	lwz 6,0(3)
	lwz 7,4(3)
	cmplw 4,6
	blt .Lleft
	cmplw 4,7
	bltlr
	lwz 5,8(5)
	b .Ltest
.Lleft:
	lwz 5,4(5)
	b .Ltest
.Lmiss:
	li 3,0
	blr
	finish find_func

	/* Mutations retain the address of the parent's link in r3, with the
	 * current node in r6. Match by start address as the C code does. */
	.macro locate miss
	lwz 5,0(4)
1:	lwz 6,0(3)
	cmpwi 6,0
	beq \miss
	lwz 7,0(6)
	lwz 8,0(7)
	lwz 9,4(7)
	cmplw 5,8
	blt 2f
	cmplw 5,9
	blt 3f
	addi 3,6,8
	b 1b
2:	addi 3,6,4
	b 1b
3:
	.endm
	begin insert_func
	locate .Lallocate
	blr
.Lallocate:
	mflr 0
	stwu 1,-16(1)
	stw 0,20(1)
	stw 3,8(1)
	stw 4,12(1)
	li 3,12
	bl MetaCache_Alloc
	lwz 0,20(1)
	lwz 5,8(1)
	lwz 4,12(1)
	li 6,0
	stw 3,0(5)
	stw 4,0(3)
	stw 6,4(3)
	stw 6,8(3)
	mtlr 0
	addi 1,1,16
	blr
	finish insert_func

	begin remove_func
	locate .Labsent
	lwz 7,4(6)
	lwz 8,8(6)
	cmpwi 7,0
	beq .Lunlink
	cmpwi 8,0
	bne .Lboth
	mr 8,7
.Lunlink:
	stw 8,0(3)
	mr 3,6
	b MetaCache_Free
.Lboth:
	/* Replace this function with the rightmost left-subtree function.
	 * The predecessor's own left child must remain reachable. */
	addi 9,6,4
.Lprior:
	mr 3,7
	lwz 7,8(3)
	cmpwi 7,0
	beq .Lreplace
	addi 9,3,8
	b .Lprior
.Lreplace:
	lwz 4,0(3)
	lwz 5,4(3)
	stw 4,0(6)
	stw 5,0(9)
	b MetaCache_Free
.Labsent:
	blr
	finish remove_func

	.globl ag_freed
	.bss
	.balign 4
ag_freed:
	.space 4+4*64
	.text
	begin clear_freed_funcs
	lis 4,ag_freed@ha
	li 5,0
	stw 5,ag_freed@l(4)
	blr
	finish clear_freed_funcs

	/* Entries the dispatcher found lately, see dispatch.S. Advancing the
	 * generation drops them all. It wraps after 2^32 changes. Keeps r3. */
	.globl ag_recent
	.bss
	.balign 32
	.space 28
.Lgeneration:
	.space 4
ag_recent:
	.space 4096*16
	.text
	begin ag_forget_entries
	lis 4,.Lgeneration@ha
	lwz 5,.Lgeneration@l(4)
	addi 5,5,1
	stw 5,.Lgeneration@l(4)
	blr
	finish ag_forget_entries

	begin note_freed_func
	mflr 6
	bl ag_forget_entries
	mtlr 6
	lis 4,ag_freed@ha
	addi 4,4,ag_freed@l
	lwz 5,0(4)
	cmplwi 5,64
	bgtlr
	addi 5,5,1
	stw 5,0(4)
	beqlr
	slwi 5,5,2
	stwx 3,4,5
	blr
	finish note_freed_func

	begin func_was_freed
	lis 4,ag_freed@ha
	addi 4,4,ag_freed@l
	lwz 5,0(4)
	cmpwi 5,0
	beq .Llive
	cmplwi 5,64
	bgt .Lstale
	mtctr 5
.Lscan:
	lwzu 6,4(4)
	cmpw 3,6
	beq .Lstale
	bdnz .Lscan
.Llive:
	li 3,0
	blr
.Lstale:
	li 3,1
	blr
	finish func_was_freed

	/* r3 is a KSEG0/KSEG1 address, r4 the invalidation byte table.
	 * If the current page is clean, a dirty mirror still invalidates it. */
	.macro aliases
	srwi 5,3,12
	xoris 6,5,2
	lbzx 7,4,5
	lbzx 8,4,6
	or. 8,7,8
	beq 2f
	cmpwi 7,0
	li 8,1
	stbx 8,4,5
	beq 2f
	stbx 8,4,6
2:
	.endm
	begin update_invalid_addr
	srwi 5,3,30
	cmpwi 5,2
	bne .Ltranslate
	lis 4,invalid_code@ha
	lwz 4,invalid_code@l(4)
	aliases
	blr
.Ltranslate:
	mflr 0
	stwu 1,-16(1)
	stw 0,20(1)
	stw 3,8(1)
	li 4,2
	bl virtual_to_physical_address
	lwz 0,20(1)
	lwz 9,8(1)
	addi 1,1,16
	mtlr 0
	cmpwi 3,0
	beqlr
	srwi 5,3,30
	lis 4,invalid_code@ha
	lwz 4,invalid_code@l(4)
	cmpwi 5,2
	bne .Lmapped
	aliases
.Lmapped:
	/* Translated 4 KiB intervals can straddle two physical pages. */
	clrlwi 5,9,20
	subf 5,5,3
	addi 6,5,4092
	srwi 5,5,12
	srwi 6,6,12
	srwi 9,9,12
	lbzx 7,4,5
	lbzx 8,4,6
	lbzx 10,4,9
	or. 7,7,8
	li 8,1
	beq .Lguest
	stbx 8,4,9
	b .Linvalidate
.Lguest:
	cmpwi 10,0
	beqlr
.Linvalidate:
	stbx 8,4,5
	stbx 8,4,6
	/* The entries of those pages are not good any more. */
	b ag_forget_entries
	finish update_invalid_addr
#endif
