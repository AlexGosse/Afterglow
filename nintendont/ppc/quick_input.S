/* GPL-2.0-or-later. Broadway EABI. Launcher input handling. */
	.text
	.balign 4
	.globl ag_quick_held
	.type ag_quick_held,@function
ag_quick_held:
	/* Merge all four button snapshots before traversing the mapping once.
	 * Direction tests remain per pad. The last active channel chooses the
	 * remote flag, with the GameCube pad taking precedence on a tie. */
	li 7,0
	li 8,0
	li 9,0
	li 0,4
	mtctr 0
.Lchannel:
	lwz 10,0(5)
	lwz 11,4(5)
	lwz 12,8(5)
	lwz 0,12(5)
	addi 5,5,16
	cmpwi 12,-45
	bge .Lright
	ori 7,7,4
.Lright:
	cmpwi 12,45
	ble .Lup
	ori 7,7,8
.Lup:
	cmpwi 0,45
	ble .Ldown
	ori 7,7,1
.Ldown:
	cmpwi 0,-45
	bge .Lbuttons
	ori 7,7,2
.Lbuttons:
	or. 12,10,11
	beq .Lidle
	or 8,8,10
	or 9,9,11
	cntlzw 10,10
	srwi 10,10,5
	stb 10,0(6)
	ori 7,7,0x4000
.Lidle:
	bdnz .Lchannel
	or. 0,8,9
	beq .Lreturn
	mtctr 4
.Lmap:
	lwz 10,0(3)
	lwz 11,4(3)
	lwz 12,8(3)
	or 11,11,12
	and 10,10,8
	and 11,11,9
	or. 10,10,11
	beq .Lmiss
	lwz 0,12(3)
	or 7,7,0
.Lmiss:
	addi 3,3,16
	bdnz .Lmap
.Lreturn:
	mr 3,7
	blr
	.size ag_quick_held,.-ag_quick_held

	.globl ag_quick_defer
	.type ag_quick_defer,@function
ag_quick_defer:
	/* Hide Z / minus actions until release unless another selection
	 * consumes the chord. r3 = pressed, r4 = held, r5 = games, r6 = later. */
	cmpwi 5,0
	beq .Lclear
	andi. 0,3,0x8000
	beq .Lrelease
	andi. 0,3,0x0600
	andc 3,3,0
	stw 0,0(6)
	blr
.Lrelease:
	andi. 0,4,0x8000
	bne .Lconsumed
	lwz 0,0(6)
	or 3,3,0
	b .Lclear
.Lconsumed:
	andi. 0,3,0x0fff
	beqlr
.Lclear:
	li 0,0
	stw 0,0(6)
	blr
	.size ag_quick_defer,.-ag_quick_defer

	.globl ag_quick_tile
	.type ag_quick_tile,@function
ag_quick_tile:
	/* Pointer override wins. The two large home buttons sit above
	 * four smaller buttons. Horizontal movement wraps over all six. */
	cmpwi 5,0
	blt .Lkeys
	mr 3,5
	blr
.Lkeys:
	cmpwi 4,2
	bge .Lbottom
	andi. 0,3,2
	beq .Lhorizontal
	slwi 4,4,1
	addi 4,4,2
	b .Lhorizontal
.Lbottom:
	andi. 0,3,1
	beq .Lhorizontal
	srwi 4,4,2
.Lhorizontal:
	rlwinm 6,3,29,31,31
	rlwinm 7,3,30,31,31
	add 4,4,6
	subf. 3,7,4
	bge .Lbound
	li 3,5
	blr
.Lbound:
	cmpwi 3,6
	bltlr
	li 3,0
	blr
	.size ag_quick_tile,.-ag_quick_tile
