/* Wii64 dyna_mem, based on Wrappers.c by Mike Slegeir. GPL-2.0-or-later.
 * Generated code calls this for accesses that cannot use direct RAM.
 * Preserve the bus callbacks, including any exception state they write.
 */
#if !defined(AFTERGLOW_PORTABLE) && !defined(PROFILE) && !defined(COMPARE_CORE)
	.section .rodata
	.balign 4
.Lmem:
	.long .Llw,.Llh,.Llb,.Lld,.Llwu,.Llhu,.Llbu,.Llwc1,.Lldc1
	.long .Lll,.Llwl,.Llwr,.Lldl,.Lldr,.Lsw,.Lsh,.Lsb,.Lsd
	.long .Lswc1,.Lsdc1,.Lsc,.Lswl,.Lswr,.Lsdl,.Lsdr
	.text
	/* r26 CPU or bus address base, r27 address, r28 register pointer, r29 remaining count,
	 * r30 register step, r31 address step. Reload the page mapping after
	 * every callback, even between the halves of a read-modify-write. */
	.macro bus slot,addr
	rlwinm 11,\addr,18,14,29
	addis 11,11,rwmem@ha
	lwz 11,rwmem@l(11)
	lwz 12,4*\slot(11)
	mtctr 12
	bctrl
	.endm
	.macro putaddr reg
	lis 10,address@ha
	stw \reg,address@l(10)
	.endm
	.macro checkread
	lis 10,address@ha
	lwz 10,address@l(10)
	cmpwi 10,0
	beq .Ldone
	.endm

	.globl dyna_mem
	.type dyna_mem,@function
dyna_mem:
	mflr 0
	stwu 1,-48(1)
	stw 0,52(1)
	stw 26,24(1)
	stw 27,28(1)
	stw 28,32(1)
	stw 29,36(1)
	stw 30,40(1)
	stw 31,44(1)
	lis 26,r4300@ha
	addi 26,26,r4300@l
	cmplwi 6,24
	stw 7,8(1)
	stw 3,12(1)
	stw 7,0(26)
	stw 8,952(26)
	bgt .Lunknown
	slwi 6,6,2
	addis 6,6,.Lmem@ha
	lwz 6,.Lmem@l(6)
	slwi 10,4,3
	mr 27,3
	addi 28,26,8
	mr 29,5
	mtctr 6
	add 28,28,10
	li 30,8
	bctr
.Lunknown:
	li 4,1
	stw 4,960(26)
	b .Ldone

	/* FPR batches use every other pointer, including in FR=0 mode. */
	.macro start shift,fpbase=0
	cmpwi 29,0
	beq .Ldone
	.if \fpbase
	slwi 10,4,2
	addi 28,26,\fpbase
	add 28,28,10
	.endif
	cmpwi 9,0
	li 31,1<<\shift
	beq 1f
	addi 5,29,-1
	slwi 6,5,3
	slwi 5,5,\shift
	add 28,28,6
	add 27,27,5
	li 30,-8
	neg 31,31
1:
	.endm
	.macro next label,exit
	addic. 29,29,-1
	beq \exit
	add 28,28,30
	add 27,27,31
	b \label
	.endm
	.macro load name,shift,slot,sym,ins,sign,fpbase=0,reg=28
.L\name:
	start \shift,\fpbase
	lis 26,address@ha
.Lloop\name:
	stw 27,address@l(26)
	bus \slot,27
	lwz 10,address@l(26)
	cmpwi 10,0
	beq .Ldone
	lis 6,\sym@ha
	.if \fpbase
	lwz 8,0(28)
	.endif
	\ins 5,\sym@l(6)
	.if \shift == 3
	lwz 7,\sym+4@l(6)
	stw 5,0(\reg)
	stw 7,4(\reg)
	.elseif \fpbase
	stw 5,0(\reg)
	.else
	.if \sign
	.if \shift == 0
	extsb 5,5
	.endif
	srawi 7,5,31
	.else
	li 7,0
	.endif
	stw 5,4(\reg)
	stw 7,0(\reg)
	.endif
	next .Lloop\name,.Ldone
	.endm
	load lw,2,0,word,lwz,1
	load lh,1,2,hword,lha,1
	load lb,0,1,byte,lbz,1
	load ld,3,3,dword,lwz,0
	load lwu,2,0,word,lwz,0
	load lhu,1,2,hword,lhz,0
	load lbu,0,1,byte,lbz,0
	load lwc1,2,0,word,lwz,0,808,8
	load ldc1,3,3,dword,lwz,0,680,8

	.macro store name,shift,slot,sym,ins,fpbase=0,reg=28
.L\name:
	slwi 6,29,\shift
	stw 6,16(1)
	start \shift,\fpbase
	lis 26,address@ha
.Lloop\name:
	stw 27,address@l(26)
	.if \fpbase
	lwz 8,0(28)
	.endif
	lis 6,\sym@ha
	.if \shift == 3
	lwz 5,0(\reg)
	lwz 7,4(\reg)
	stw 5,\sym@l(6)
	stw 7,\sym+4@l(6)
	.elseif \fpbase
	lwz 5,0(\reg)
	stw 5,\sym@l(6)
	.else
	lwz 5,4(\reg)
	\ins 5,\sym@l(6)
	.endif
	bus \slot,27
	next .Lloop\name,.Lstored
	.endm
	store sw,2,4,word,stw
	store sh,1,6,hword,sth
	store sb,0,5,byte,stb
	store sd,3,7,dword,stw
	store swc1,2,4,word,stw,808,8
	store sdc1,3,7,dword,stw,680,8

.Lll:
	putaddr 27
	bus 0,27
	checkread
	lis 6,word@ha
	lwz 5,word@l(6)
	li 7,1
	srawi 6,5,31
	stw 5,4(28)
	stw 6,0(28)
	stw 7,964(26)
	b .Lfinish
.Lsc:
	lwz 5,964(26)
	cmpwi 5,0
	beq .Lscresult
	putaddr 27
	lwz 5,4(28)
	lis 6,word@ha
	stw 5,word@l(6)
	bus 4,27
	mr 3,27
	bl invalidate_func
	lwz 5,964(26)
.Lscresult:
	li 6,0
	addic 7,5,-1
	subfe 5,7,5
	stw 6,0(28)
	stw 5,4(28)
	stw 6,964(26)
	b .Lfinish

	/* Word merges leave a zero high word for partial loads. A complete
	 * word load sign extends, as in the fallback's signed long cast. */
	.macro merge name,write,right,wide
.L\name:
	.if \wide
	clrrwi 5,27,3
	putaddr 5
	bus 3,5
	.else
	clrrwi 5,27,2
	putaddr 5
	bus 0,5
	.endif
	.if !\write
	checkread
	.endif
	.if \right
	not 9,27
	.else
	mr 9,27
	.endif
	.if \wide
	rlwinm 9,9,3,26,28
	lis 6,dword@ha
	addi 6,6,dword@l
	.if \write
	mr 7,28
	mr 8,6
	.else
	mr 7,6
	mr 8,28
	.endif
	.if \right == \write
	merge64 0,4,slw,srw
	.else
	merge64 4,0,srw,slw
	.endif
	.else
	rlwinm 9,9,3,27,28
	lis 6,word@ha
	.if \write
	lwz 4,4(28)
	lwz 5,word@l(6)
	.else
	lwz 4,word@l(6)
	lwz 5,4(28)
	.endif
	li 7,-1
	.if \right == \write
	slw 4,4,9
	slw 7,7,9
	.else
	srw 4,4,9
	srw 7,7,9
	.endif
	andc 5,5,7
	or 4,4,5
	.if \write
	stw 4,word@l(6)
	.else
	cmpwi 9,0
	li 5,0
	bne 1f
	srawi 5,4,31
1:	stw 5,0(28)
	stw 4,4(28)
	.endif
	.endif
	.if \write
	lis 10,address@ha
	lwz 10,address@l(10)
	.if \wide
	bus 7,10
	.else
	bus 4,10
	.endif
	mr 3,27
	li 4,4
	/* Single-target merges retain the CPU pointer in r26. */
	b .Lcheck
	.else
	b .Lfinish
	.endif
	.endm

	/* Shift the two halves in the same direction. Swap offsets and
	 * shift opcodes for rightward transfers. r9 is 0, 8, ... 56. */
	.macro merge64 hi,lo,shift,cross
	lwz 3,\lo(7)
	li 10,-1
	cmplwi 9,32
	bge 1f
	lwz 4,\hi(7)
	lwz 5,\lo(8)
	subfic 6,9,32
	\shift 4,4,9
	\cross 6,3,6
	\shift 3,3,9
	\shift 10,10,9
	or 4,4,6
	andc 5,5,10
	or 3,3,5
	stw 4,\hi(8)
	stw 3,\lo(8)
	b 2f
1:	addi 9,9,-32
	lwz 5,\hi(8)
	\shift 3,3,9
	\shift 10,10,9
	andc 5,5,10
	or 3,3,5
	stw 3,\hi(8)
2:
	.endm
	merge lwl,0,0,0
	merge lwr,0,1,0
	merge ldl,0,0,1
	merge ldr,0,1,1
	merge swl,1,0,0
	merge swr,1,1,0
	merge sdl,1,0,1
	merge sdr,1,1,1
.Lstored:
	lwz 3,12(1)
	lwz 4,16(1)
.Lcheck:
	/* Only the MMIO window bypasses compiled-code invalidation. */
	clrlwi 5,3,3
	addis 5,5,-0x3f0
	lis 6,0xa0
	cmplw 5,6
	ble .Ldone
	bl invalidate_func_range
.Ldone:
	lis 26,r4300@ha
	addi 26,26,r4300@l
.Lfinish:
	lwz 5,8(1)
	lwz 3,0(26)
	li 6,0
	stw 6,952(26)
	cmpw 3,5
	bne .Lredirect
	li 3,0
	b .Lreturn
.Lredirect:
	li 6,1
	stw 6,2772(26)
.Lreturn:
	lwz 0,52(1)
	lwz 26,24(1)
	lwz 27,28(1)
	lwz 28,32(1)
	lwz 29,36(1)
	lwz 30,40(1)
	lwz 31,44(1)
	mtlr 0
	addi 1,1,48
	blr
	.size dyna_mem,.-dyna_mem
#endif
