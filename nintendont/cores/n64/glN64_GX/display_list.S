/* glN64_GX display list dispatch, adapted from RSP.cpp by Orkin and
 * sepp256. GPL-2.0-or-later. The callbacks may alter every RSP field,
 * switch microcode, and move between entries in the PC stack. */
#ifndef AFTERGLOW_PORTABLE
	.text
	.set PCi,72
	.set halt,80
	.set cmd,104
	.set nextCmd,108
	.set count,112
	.macro dispatch name,factor5
	.globl \name
	.type \name,@function
\name:
	cmplwi 5,8
	bltlr
	mflr 0
	stwu 1,-64(1)
	stw 0,68(1)
	stw 28,48(1)
	stw 29,52(1)
	stw 30,56(1)
	stw 31,60(1)
	mr 28,3                   /* RSPInfo */
	mr 29,4                   /* RDRAM */
	addi 30,5,-8              /* last complete command */
	mr 31,6                   /* live 256-entry GBI handler table */
.Lnext\@:
	lwz 8,halt(28)
	lwz 9,PCi(28)
	cmpwi 8,0
	bne .Ldone\@
	cmplwi 9,17
	bgt .Ldone\@
	slwi 9,9,2
	lwzx 10,28,9
	cmplw 10,30
	bgt .Ldone\@
	add 11,29,10
	lwz 3,0(11)
	lwz 4,4(11)
	rlwinm 12,3,10,22,29      /* top byte times sizeof(GBIFunc) */
	srwi 8,3,24
	lwzx 12,31,12
	stw 8,cmd(28)
	addi 10,10,8
	mtctr 12
	.if \factor5
	/* Factor 5 peeks ahead before advancing, and advances the PC that
	 * the callback leaves active. The peek requires a full command. */
	cmplw 10,30
	bgt .Lempty\@
	.else
	lwz 8,count(28)
	stwx 10,28,9
	cmpwi 8,1
	bne .Lpeek\@
	/* The final counted entry looks ahead in its parent list. */
	cmpwi 9,0
	beq .Lempty\@
	addi 9,9,-4
	lwzx 10,28,9
.Lpeek\@:
	addi 8,30,4
	cmplw 10,8
	bgt .Lempty\@
	.endif
	lbzx 8,29,10
	b .Lcall\@
.Lempty\@:
	li 8,0
.Lcall\@:
	stw 8,nextCmd(28)
	bctrl
	lwz 8,count(28)
	.if \factor5
	lwz 9,PCi(28)
	cmplwi 9,17
	bgt .Ldone\@
	slwi 9,9,2
	lwzx 10,28,9
	addi 10,10,8
	stwx 10,28,9
	.endif
	cmpwi 8,-1
	beq .Lnext\@
	addic. 8,8,-1
	beq .Lpop\@
	stw 8,count(28)
	b .Lnext\@
.Lpop\@:
	lwz 9,PCi(28)
	li 8,-1
	stw 8,count(28)
	cmpwi 9,0
	beq .Ldone\@
	addi 9,9,-1
	stw 9,PCi(28)
	b .Lnext\@
.Ldone\@:
	lwz 0,68(1)
	lwz 28,48(1)
	lwz 29,52(1)
	lwz 30,56(1)
	lwz 31,60(1)
	mtlr 0
	addi 1,1,64
	blr
	.size \name,.-\name
	.endm
	dispatch ag_rsp_dispatch,0
	dispatch ag_rsp_factor5,1
#endif
