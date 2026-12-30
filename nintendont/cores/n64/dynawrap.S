/* Wii64 Wrappers.c by Mike Slegeir and Mupen64 recomp.c by Hacktarux.
 * Interpreter handoff, COP exceptions and generated-store invalidation.
 * GPL-2.0-or-later. Profiling and core comparison keep the instrumented C.
 */
#if !defined(AFTERGLOW_PORTABLE) && !defined(PROFILE) && !defined(COMPARE_CORE)
	.macro begin name
	.globl \name
	.type \name,@function
\name:
	.endm
	.macro endfn name
	.size \name,.-\name
	.endm
	.macro ptr reg,name
	lis \reg,\name@ha
	addi \reg,\reg,\name@l
	.endm
	.macro frame
	mflr 0
	stwu 1,-16(1)
	stw 0,20(1)
	.endm
	.macro pop
	lwz 0,20(1)
	mtlr 0
	addi 1,1,16
	.endm

	/* Primary decoder. Secondary tables select formats, including the
	 * reserved slots that deliberately leave every byte of PC untouched. */
	.section .rodata
	.balign 4
.Lprimary:
	.long .Lspecial,.Lregimm,.Lj,.Lj,.Li,.Li,.Li,.Li
	.long .Li,.Li,.Li,.Li,.Li,.Li,.Li,.Li
	.long .Lcop0,.Lcop1,.Lnone,.Lnone,.Li,.Li,.Li,.Li
	.long .Li,.Li,.Li,.Li,.Lnone,.Lnone,.Lnone,.Lnone
	.long .Li,.Li,.Li,.Li,.Li,.Li,.Li,.Li
	.long .Li,.Li,.Li,.Li,.Li,.Li,.Li,.Lnone
	.long .Li,.Llf,.Lnone,.Lnone,.Li,.Llf,.Lnone,.Li
	.long .Li,.Llf,.Lnone,.Lnone,.Li,.Llf,.Lnone,.Li
.Lformats:
	.ascii "RNRRRNRRIRNNNNNNRRRRRNRRRRRRRRRR"
	.ascii "RRRRRRRRNNRRRRRRNNNNRNNNRNRRRNRR"
.Lsingle:
	.ascii "FFFFFFFFFFFFFFFFNNNNNNNNNNNNNNNN"
	.ascii "NFNNFFNNNNNNNNNNFFFFFFFFFFFFFFFF"
.Ldouble:
	.ascii "FFFFFFFFFFFFFFFFNNNNNNNNNNNNNNNN"
	.ascii "FNNNFFNNNNNNNNNNFFFFFFFFFFFFFFFF"
	.text
	begin prefetch_opcode
	lis 4,src@ha
	lis 5,op@ha
	rlwinm 6,3,8,24,29
	addis 6,6,.Lprimary@ha
	lwz 6,.Lprimary@l(6)
	stw 3,src@l(4)
	stw 3,op@l(5)
	mtctr 6
	ptr 4,PC
	bctr
.Lspecial:
	clrlwi 5,3,26
	addis 5,5,.Lformats@ha
	lbz 5,.Lformats@l(5)
	cmpwi 5,78 /* N */
	beqlr
	cmpwi 5,73 /* I */
	beq .Li
	li 9,0
	b .Lr
.Lregimm:
	andis. 5,3,12
	bnelr
.Li:
	ptr 5,r4300+8
	rlwinm 6,3,14,24,28
	rlwinm 7,3,19,24,28
	add 6,5,6
	add 7,5,7
	stw 6,0(4)
	stw 7,4(4)
	sth 3,8(4)
	blr
.Lj:
	clrlwi 5,3,6
	stw 5,0(4)
	blr
.Llf:
	rlwinm 5,3,11,27,31
	srwi 6,3,16
	stb 5,0(4)
	andi. 6,6,31
	stb 6,1(4)
	sth 3,2(4)
	blr
.Lcop1:
	rlwinm 5,3,11,27,31
	cmpwi 5,8
	beq .Li
	bgt .Lfp
	andi. 5,5,3
	cmpwi 5,3
	beqlr
	li 9,1
	b .Lr
.Lcop0:
	rlwinm 5,3,11,27,31
	li 9,2
	cmpwi 5,0
	beq .Lr
	cmpwi 5,4
	bnelr
	li 9,1
.Lr:
	/* r9 selects normal, numbered destination or CP0 source. */
	ptr 5,r4300+8
	rlwinm 6,3,14,24,28
	rlwinm 7,3,19,24,28
	rlwinm 8,3,21,27,31
	rlwinm 10,3,26,27,31
	add 6,5,6
	add 7,5,7
	stw 6,0(4)
	stw 7,4(4)
	stb 10,12(4)
	cmpwi 9,0
	beq .Lgpr
	stb 8,13(4)
	cmpwi 9,2
	bne .Lgpr
	addi 5,5,288
	slwi 8,8,2
	b .Lrd
.Lgpr:
	slwi 8,8,3
.Lrd:
	add 8,5,8
	stw 8,8(4)
	blr
.Lfp:
	clrlwi 6,3,26
	cmpwi 5,16
	beq .Ls
	cmpwi 5,17
	beq .Ld
	rlwinm 5,5,0,0,30
	cmpwi 5,20
	bnelr
	rlwinm 6,6,0,0,30
	cmpwi 6,32
	bnelr
	b .Lcf
.Ls:
	addis 6,6,.Lsingle@ha
	lbz 6,.Lsingle@l(6)
	b .Lcheckfmt
.Ld:
	addis 6,6,.Ldouble@ha
	lbz 6,.Ldouble@l(6)
.Lcheckfmt:
	cmpwi 6,70 /* F */
	bnelr
.Lcf:
	rlwinm 5,3,16,27,31
	rlwinm 6,3,21,27,31
	rlwinm 7,3,26,27,31
	stb 5,0(4)
	stb 6,1(4)
	stb 7,2(4)
.Lnone:
	blr
	endfn prefetch_opcode

	begin decodeNInterpret
	frame
	ptr 6,r4300
	rlwinm 7,3,8,24,29
	addi 8,4,4
	stw 5,952(6)
	stw 4,0(6)
	stw 7,8(1)
	stw 8,12(1)
	bl prefetch_opcode
	lwz 7,8(1)
	addis 7,7,interp_ops@ha
	lwz 7,interp_ops@l(7)
	mtctr 7
	bctrl
.Lresume:
	ptr 4,r4300
	lwz 5,12(1)
	lwz 3,0(4)
	li 6,0
	stw 6,952(4)
	pop
	cmpw 3,5
	bne .Lredirect
	li 3,0
	blr
.Lredirect:
	li 6,1
	stw 6,2772(4)
	blr
	endfn decodeNInterpret

	begin dyna_cop0_status
	frame
	ptr 7,r4300
	rlwinm 5,5,0,13,11 /* clear 0x80000 */
	xor 4,4,5
	andis. 4,4,0x400
	addi 8,3,4
	stw 3,0(7)
	stw 6,952(7)
	stw 8,12(1)
	beq .Lstatus
	stw 5,8(1)
	mr 3,5
	bl set_fpr_pointers
	ptr 7,r4300
	lwz 5,8(1)
.Lstatus:
	lwz 3,0(7)
	stw 5,344(7)
	addi 3,3,4
	stw 3,0(7)
	bl update_count
	bl check_interupt
	ptr 7,r4300
	lis 4,interrupt_unsafe_state@ha
	lwz 5,interrupt_unsafe_state@l(4)
	lwz 6,332(7)
	lwz 7,944(7)
	ori 5,5,1
	subf. 6,7,6
	blt .Lsafe
	stw 5,interrupt_unsafe_state@l(4)
	bl gen_interupt
	lis 4,interrupt_unsafe_state@ha
	lwz 5,interrupt_unsafe_state@l(4)
.Lsafe:
	clrrwi 5,5,1
	stw 5,interrupt_unsafe_state@l(4)
	b .Lresume
	endfn dyna_cop0_status

	begin dyna_update_count
	ptr 4,r4300
	lis 5,count_per_op@ha
	lwz 6,4(4)
	lwz 5,count_per_op@l(5)
	stw 3,4(4)
	subf 6,6,3
	srwi 6,6,2
	mullw 6,6,5
	lwz 7,332(4)
	lwz 8,944(4)
	add 7,7,6
	stw 7,332(4)
	subf 3,8,7
	blr
	endfn dyna_update_count

	begin dyna_check_cop1_unusable
	frame
	ptr 5,r4300
	lis 6,0x1000
	stw 4,952(5)
	ori 6,6,44
	stw 3,0(5)
	stw 6,348(5)
	bl exception_general
	ptr 5,r4300
	li 6,0
	li 7,1
	lwz 3,0(5)
	stw 6,952(5)
	stw 7,2772(5)
	pop
	blr
	endfn dyna_check_cop1_unusable

	begin invalidate_func
	li 4,4
	b .Lpage
	endfn invalidate_func

	begin invalidate_func_range
	cmpwi 4,0
	beqlr
.Lpage:
	lis 5,invalid_code@ha
	srwi 6,3,12
	lwz 5,invalid_code@l(5)
	lbzx 5,5,6
	cmpwi 5,0
	bne .Lskip
	rlwinm 5,3,12,20,29
	rlwinm 6,3,22,20,29
	addis 5,5,block_table@ha
	lwz 5,block_table@l(5)
	lwzx 5,5,6
	lwz 5,8(5)
	cmpwi 5,0
	li 9,0
	beq .Lskip
.Lnode:
	lwz 6,0(5)
	lwz 7,0(6)
	lwz 8,4(6)
	cmplw 3,7
	blt .Lleft
	cmplw 3,8
	blt .Lfree
	lwz 5,8(5)
	b .Lnext
.Lleft:
	mr 9,7
	lwz 5,4(5)
.Lnext:
	cmpwi 5,0
	bne .Lnode
	/* On a miss no function begins before the closest left turn.
	 * Round up to the next sampled word, retaining unaligned offsets.
	 * Bound the skip by the page in case a function spans blocks. */
	cmplwi 4,4
	blelr
	xor 6,9,3
	srwi. 6,6,12
	bne .Lskip
	cmpwi 9,0
	beq .Lskip
	subf 6,3,9
	addi 6,6,3
	clrrwi 6,6,2
	b .Ladvance
.Lskip:
	/* Skip a dirty or empty page without changing the word stride. */
	rlwinm 6,3,0,20,29
	subfic 6,6,4096
.Ladvance:
	cmplw 4,6
	blelr
	add 3,3,6
	subf 4,6,4
	b .Lpage
.Lfree:
	/* A free can change the tree, block and dirty bit. Always reload. */
	cmplwi 4,4
	bgt .Lmore
	mr 3,7
	b RecompCache_Free
.Lmore:
	frame
	addi 3,3,4
	addi 4,4,-4
	stw 3,8(1)
	stw 4,12(1)
	mr 3,7
	bl RecompCache_Free
	lwz 3,8(1)
	lwz 4,12(1)
	pop
	b .Lpage
	endfn invalidate_func_range
#endif
