/* GPL-2.0-or-later. Wii EABI. Shelf item and slot layouts are checked
 * in shelf.c. All selection routines are leaf calls without allocations. */
	.text
	.balign 4
	.globl ag_shelf_nearest
	.type ag_shelf_nearest,@function
ag_shelf_nearest:
	/* Search radially from at. At equal distance the next item wins.
	 * r3 = Item *, r4 = count, r5 = at. WANTED is zero. */
	addi 3,3,8
	li 6,88
	.size ag_shelf_nearest,.-ag_shelf_nearest
	.globl ag_game_nearest
	.type ag_game_nearest,@function
ag_game_nearest:
	/* r3 points to the first thumbnail status, r6 is the byte stride. */
	mr 12,6
	cmplw 5,4
	bge .Lnone
	mullw 6,5,12
	add 6,3,6
	lbz 0,0(6)
	cmpwi 0,0
	beq .Lfound
	neg 3,12
	mr 7,6
	mr 8,5
	addi 4,4,-1
	subf 4,5,4
	/* r4 and r8 count available entries to the right and left. */
	cmplw 4,8
	mr 9,4
	ble .Lpaired
	mr 9,8
.Lpaired:
	subf 4,9,4
	cmpwi 9,0
	beq .Lrest
	mtctr 9
.Lpair:
	lbzux 10,6,12
	addi 5,5,1
	cmpwi 10,0
	beq .Lfound
	lbzux 11,7,3
	addi 8,8,-1
	cmpwi 11,0
	beq .LleftFound
	bdnz .Lpair
.Lrest:
	cmpwi 4,0
	beq .LleftRest
	mtctr 4
.LrightOnly:
	lbzux 10,6,12
	addi 5,5,1
	cmpwi 10,0
	beq .Lfound
	bdnz .LrightOnly
	b .Lnone
.LleftRest:
	cmpwi 8,0
	beq .Lnone
	mtctr 8
.LleftOnly:
	lbzux 11,7,3
	addi 8,8,-1
	cmpwi 11,0
	beq .LleftFound
	bdnz .LleftOnly
.Lnone:
	li 3,-1
	blr
.LleftFound:
	mr 3,8
	blr
.Lfound:
	mr 3,5
	blr
	.size ag_game_nearest,.-ag_game_nearest

	.globl ag_shelf_slot
	.type ag_shelf_slot,@function
ag_shelf_slot:
	/* Prefer the first unused slot, otherwise the earliest farthest
	 * item. Compute each distance once and retain the maximum. */
	mr 6,3
	li 3,0
	cmpwi 4,1
	blelr
	mtctr 4
	li 7,0
	li 8,-1
.Lslot:
	lwz 9,4(6)
	addi 6,6,8
	cmpwi 9,0
	blt .Lfree
	subf. 9,5,9
	bge .Lpositive
	neg 9,9
.Lpositive:
	cmpw 9,8
	ble .Lkeep
	mr 3,7
	mr 8,9
.Lkeep:
	addi 7,7,1
	bdnz .Lslot
	blr
.Lfree:
	mr 3,7
	blr
	.size ag_shelf_slot,.-ag_shelf_slot

	.globl ag_shelf_system
	.type ag_shelf_system,@function
ag_shelf_system:
	/* r3 = items, r4 = count, r5 = selection, r6 = +1 / -1.
	 * Going backward from inside a system first returns to its start. */
	addi 3,3,9
	li 7,88
	.size ag_shelf_system,.-ag_shelf_system
	.globl ag_game_system
	.type ag_game_system,@function
ag_game_system:
	/* r3 = first sys field, r7 = record stride. */
	mr 12,7
	mr 7,3
	mr 3,5
	cmplw 3,4
	bgelr
	mullw 8,3,12
	add 8,7,8
	lbz 9,0(8)
	mtctr 4
	cmpwi 6,0
	blt .Lprevious
.Lforward:
	addi 3,3,1
	add 8,8,12
	cmpw 3,4
	blt .Ltest
	li 3,0
	mr 8,7
.Ltest:
	lbz 10,0(8)
	cmpw 10,9
	bnelr
	bdnz .Lforward
	blr
.Lprevious:
	neg 6,12
	cmpwi 3,0
	beq .Lbackward
	lbzx 10,8,6
	cmpw 10,9
	beq .Lfirst
.Lbackward:
	addic. 3,3,-1
	subf 8,12,8
	bge .Lcheck
	addi 3,4,-1
	mullw 8,3,12
	add 8,7,8
.Lcheck:
	lbz 10,0(8)
	cmpw 10,9
	bne .Lfirst
	bdnz .Lbackward
.Lfirst:
	cmpwi 3,0
	beqlr
	lbzx 11,8,6
	cmpw 10,11
	bnelr
	subf 8,12,8
	addi 3,3,-1
	b .Lfirst
	.size ag_game_system,.-ag_game_system
