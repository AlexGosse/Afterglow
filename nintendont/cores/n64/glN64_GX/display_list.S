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
	stmw 27,44(1)
	addi 27,5,-4              /* last complete lookahead word */
	lwz 7,count(3)            /* reloaded after each command, reused on entry */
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
	stwx 10,28,9
	cmpwi 7,1
	bne .Lpeek\@
	/* The final counted entry looks ahead in its parent list. */
	cmpwi 9,0
	beq .Lempty\@
	addi 9,9,-4
	lwzx 10,28,9
.Lpeek\@:
	cmplw 10,27
	bgt .Lempty\@
	.endif
	lbzx 8,29,10
.Lcall\@:
	stw 8,nextCmd(28)
	bctrl
	lwz 7,count(28)
	.if \factor5
	lwz 9,PCi(28)
	cmplwi 9,17
	bgt .Ldone\@
	slwi 9,9,2
	lwzx 10,28,9
	addi 10,10,8
	stwx 10,28,9
	.endif
	cmpwi 7,-1
	beq .Lnext\@
	addic. 7,7,-1
	beq .Lpop\@
	stw 7,count(28)
	b .Lnext\@
.Lpop\@:
	lwz 9,PCi(28)
	li 7,-1
	stw 7,count(28)
	cmpwi 9,0
	beq .Ldone\@
	addi 9,9,-1
	stw 9,PCi(28)
	b .Lnext\@
.Lempty\@:
	li 8,0
	b .Lcall\@
.Ldone\@:
	lwz 0,68(1)
	lmw 27,44(1)
	mtlr 0
	addi 1,1,64
	blr
	.size \name,.-\name
	.endm
	dispatch ag_rsp_dispatch,0
	dispatch ag_rsp_factor5,1

	/* Turbo3D (glN64_GX Turbo3D.cpp, based on GLideN64). Object lists
	 * contain 16-byte commands whose object and global state can each
	 * dispatch their own RDP lists. Save the full command across callbacks. */
	.globl ag_rsp_turbo
	.type ag_rsp_turbo,@function
ag_rsp_turbo:
	lwz 8,halt(3)
	cmpwi 8,0
	bnelr
	mflr 0
	stwu 1,-80(1)
	stw 0,84(1)
	stmw 24,48(1)
	mr 28,3
	mr 29,4
	addi 30,5,-17
	mr 31,6
	mr 27,7
	cmplwi 5,17
	blt .Lt_halt
	lwz 9,PCi(28)
	cmplwi 9,17
	bgt .Lt_halt
	slwi 9,9,2
	lwzx 10,28,9
.Lt_next:
	addi 11,10,-1             /* valid PC range is [1, size-16] */
	cmplw 11,30
	bgt .Lt_halt
	add 11,29,10
	lwz 3,0(11)
	lwz 24,4(11)
	lwz 25,8(11)
	lwz 26,12(11)
	cmpwi 24,0
	beq .Lt_halt
	cmpwi 3,0
	beq .Lt_object
	mtctr 31
	bctrl
.Lt_object:
	mtctr 27
	mr 3,24
	mr 4,25
	mr 5,26
	bctrl
	lwz 9,PCi(28)
	lwz 8,halt(28)
	cmplwi 9,17
	bgt .Lt_halt
	slwi 9,9,2
	lwzx 10,28,9
	addi 10,10,16
	stwx 10,28,9
	cmpwi 8,0
	beq .Lt_next
	b .Lt_done
.Lt_halt:
	li 8,1
	stw 8,halt(28)
.Lt_done:
	lmw 24,48(1)
	lwz 0,84(1)
	addi 1,1,80
	mtlr 0
	blr
	.size ag_rsp_turbo,.-ag_rsp_turbo

	.globl ag_rsp_turbo_rdp
	.type ag_rsp_turbo_rdp,@function
ag_rsp_turbo_rdp:
	cmplwi 5,9
	bltlr
	lwz 9,PCi(3)
	cmplwi 9,17
	bgtlr
	mflr 0
	stwu 1,-80(1)
	stw 0,84(1)
	stmw 27,60(1)
	mr 28,3
	mr 29,4
	addi 30,5,-9
	mr 31,6
	slwi 9,9,2
	lwzx 27,28,9
	mr 10,7
.Lrdp_next:
	addi 11,10,-1
	cmplw 11,30
	bgt .Lrdp_restore
	add 11,29,10
	lwz 3,0(11)
	lwz 4,4(11)
	add. 8,3,4
	beq .Lrdp_restore
	rlwinm 12,3,10,22,29
	srwi 8,3,24
	lwzx 12,31,12
	addi 10,10,8
	stw 8,cmd(28)
	stwx 10,28,9
	mtctr 12
	bctrl
	lwz 9,PCi(28)
	cmplwi 9,17
	bgt .Lrdp_done
	slwi 9,9,2
	lwzx 10,28,9
	b .Lrdp_next
.Lrdp_restore:
	stwx 27,28,9
.Lrdp_done:
	lmw 27,60(1)
	lwz 0,84(1)
	addi 1,1,80
	mtlr 0
	blr
	.size ag_rsp_turbo_rdp,.-ag_rsp_turbo_rdp
#endif
