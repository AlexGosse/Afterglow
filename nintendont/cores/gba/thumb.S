/* SPDX-License-Identifier: GPL-2.0-or-later
 * Broadway ARM7TDMI Thumb interpreter.  r3 = ThumbContext, r4 = JIT enabled.
 * Return 0 on handler exit, 1 on event, 2 to retry JIT lookup after a branch.
 */
	.text
	.balign 4
	.globl ag_thumb_run
	.type ag_thumb_run,@function
ag_thumb_run:
	mflr 0
	stwu 1,-96(1)
	stw 0,100(1)
	stmw 14,24(1)
	/* r14..29 match the first sixteen pointers in ThumbContext. */
	lmw 14,0(3)
	/* CR2 is preserved across handler calls. Cache the slice's JIT
	 * mode there so that both modes can share this dispatch loop. */
	mfcr 0
	cmpwi 2,4,0
	stw 0,8(1)
.Lthumb_next:
	lbz 5,0(29)
	cmpwi 5,0
	bne- .Lthumb_cheat
.Lthumb_fetch:
	/* Consume one halfword from the two-word pipeline. */
	lhz 3,2(14)
	lwz 4,4(14)
	lwz 5,0(15)
	li 0,0
	stw 4,0(14)
	stb 0,0(16)
	cmplwi 5,511
	bgt- .Lthumb_normalize
.Lthumb_dispatch:
	/* Fetch using the page of the actual new address, including wraps.
	 * Cache hints wrap within that page's backing store. */
	lwz 6,0(18)
	rlwinm 4,3,28,20,29
	lwzx 12,21,4
	addi 7,6,2
	lwz 31,0(17)
	rlwinm 8,7,11,21,28
	mtctr 12
	lwzux 9,8,19
	stw 6,0(17)
	lwz 10,4(8)
	stw 7,0(18)
	addi 6,6,32
	and 7,7,10
	and 6,6,10
	lhbrx 11,9,7
	dcbt 9,6
	stw 0,0(20)
	stw 11,4(14)
	bctrl
	lwz 4,0(20)
	cmpwi 4,0
	bgt .Lthumb_charge
	blt- .Lthumb_stop
	/* Zero means a normal sequential fetch at the old guest PC. */
	lwz 5,0(15)
	rlwinm 6,31,8,28,31
	cmpwi 5,0
	bne- .Lthumb_prefetched
.Lthumb_sequential:
	lbzx 4,27,6
.Lthumb_wait:
	addi 4,4,1
	stw 4,0(20)
.Lthumb_charge:
	lwz 5,0(22)
	lwz 6,0(23)
	add 5,5,4
	stw 5,0(22)
	beq 2,.Lthumb_limit
	lwz 7,0(17)
	addi 31,31,2
	cmplw 7,31
	bne .Lthumb_branch
.Lthumb_limit:
	cmpw 5,6
	bge .Lthumb_event
	lbz 7,0(24)
	lbz 8,0(25)
	lwz 9,0(26)
	or 7,7,8
	or. 7,7,9
	beq+ .Lthumb_next
.Lthumb_event:
	li 3,1
	b .Lthumb_done
.Lthumb_stop:
	li 3,0
	b .Lthumb_done
.Lthumb_branch:
	li 3,2
.Lthumb_done:
	lwz 0,8(1)
	mtcrf 32,0
	lwz 0,100(1)
	lmw 14,24(1)
	addi 1,1,96
	mtlr 0
	blr
.Lthumb_cheat:
	mtctr 30
	bctrl
	b .Lthumb_fetch
.Lthumb_normalize:
	clrlwi 5,5,24
	ori 5,5,256
	stw 5,0(15)
	b .Lthumb_dispatch
.Lthumb_prefetched:
	/* Mirror codeWaitPpc<false,true>. Consume only the low byte,
	 * preserving the overflow marker on a hit. */
	addi 7,6,-8
	cmplwi 7,5
	bgt .Lthumb_nonrom
	andi. 7,5,1
	bne .Lthumb_hit
	cmplwi 5,255
	ble .Lthumb_sequential
	li 5,0
	lbzx 4,28,6
	stw 5,0(15)
	b .Lthumb_wait
.Lthumb_hit:
	rlwimi 5,5,31,25,31
	rlwinm 5,5,0,25,23
	li 4,0
	stw 5,0(15)
	b .Lthumb_wait
.Lthumb_nonrom:
	li 5,0
	stw 5,0(15)
	b .Lthumb_sequential
	.size ag_thumb_run,.-ag_thumb_run
