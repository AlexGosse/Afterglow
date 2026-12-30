/* GPL-2.0-or-later. S-DSP BRR decoder. r3 = mirrored sample ring at
 * write position, r4 = four packed nibbles, r5 = block header. */
	.text
	.balign 4
	.globl ag_snes_brr
	.type ag_snes_brr,@function
ag_snes_brr:
	srwi 10,5,4
	cmpwi 1,10,12
	ble 1,.Lscale
	/* Ranges 13..15 yield just the sign times 2048. */
	andi. 4,4,0x8888
	li 10,9
.Lscale:
	andi. 5,5,12
	subfic 10,10,29
	cmpwi 5,5,4
	cmpwi 6,5,8
	rlwinm 6,4,16,0,3
	rlwinm 7,4,20,0,3
	rlwinm 8,4,24,0,3
	rlwinm 9,4,28,0,3
	sraw 6,6,10
	sraw 7,7,10
	sraw 8,8,10
	sraw 9,9,10
	beq .Lraw
	lha 11,22(3)
	lha 12,20(3)
	srawi 11,11,1
	srawi 12,12,1
	beq 5,.Lone
	beq 6,.Ltwo

/* Fold integral terms into each predictor before rounding. For
 * example 2*x + floor(-13*x/64) = floor(115*x/64). The second
 * predictor is independent, so the two products can overlap. */
	.macro sample val,pos,old,older,a,shift,b
	.if \a
	.if \b
	mulli 0,\older,\b
	.endif
	mulli 4,\old,\a
	.if \b
	srawi 0,0,4
	add \val,\val,0
	.endif
	srawi 4,4,\shift
	add \val,\val,4
	.if \b
	/* Only filters 2 and 3 can exceed the signed 16-bit range. */
	extsh 4,\val
	cmpw 4,\val
	beq 1f
	srawi \val,\val,31
	xori \val,\val,0x7fff
1:
	.endif
	.endif
	slwi \val,\val,1
	sth \val,\pos(3)
	sth \val,24+\pos(3)
	.if \a && (\pos != 6)
	extsh \older,\val
	srawi \older,\older,1
	.endif
	.endm

	.macro group a,shift,b
	sample 6,0,11,12,\a,\shift,\b
	sample 7,2,12,11,\a,\shift,\b
	sample 8,4,11,12,\a,\shift,\b
	sample 9,6,12,11,\a,\shift,\b
	blr
	.endm
	group 115,6,-13
.Ltwo:
	group 61,5,-15
.Lone:
	group 15,4,0
.Lraw:
	group 0,0,0
	.size ag_snes_brr,.-ag_snes_brr
