/* GPL-2.0-or-later. Broadway shelf path operations. USB drive numbers
 * alias each other. Only a literal lowercase sd: marks the SD card. */
	.text
	.balign 4
	.macro sd_flag ptr,out
	li \out,0
	lbz 0,0(\ptr)
	cmpwi 0,115
	bne 1f
	lbz 0,1(\ptr)
	cmpwi 0,100
	bne 1f
	lbz 0,2(\ptr)
	cmpwi 0,58
	bne 1f
	li \out,1
1:
	.endm

	.macro strip_drive ptr,tmp
	addi \tmp,\ptr,-1
2:
	lbzu 0,1(\tmp)
	cmpwi 0,0
	beq 3f
	cmpwi 0,58
	bne 2b
	addi \ptr,\tmp,1
3:
	.endm

	.globl ag_fix_after
	.type ag_fix_after,@function
ag_fix_after:
	strip_drive 3,6
	blr
	.size ag_fix_after,.-ag_fix_after

	.globl ag_fix_same
	.type ag_fix_same,@function
ag_fix_same:
	sd_flag 3,6
	sd_flag 4,7
	xor 3,6,7
	xori 3,3,1
	blr
	.size ag_fix_same,.-ag_fix_same

	.globl ag_fix_entry
	.type ag_fix_entry,@function
ag_fix_entry:
	sd_flag 3,6
	sd_flag 4,7
	cmpw 6,7
	bne .Lmiss
	strip_drive 3,6
	strip_drive 4,7
	/* Fuse length and prefix comparison. On differing bytes, let
	 * libc handle case folding for the rest of this prefix. */
.Lprefix:
	lbz 7,0(4)
	lbz 6,0(3)
	cmpwi 7,0
	beq .Lslash
	cmpw 6,7
	bne .Lfold
	addi 3,3,1
	addi 4,4,1
	b .Lprefix
.Lfold:
	mflr 0
	stwu 1,-32(1)
	stw 0,36(1)
	stw 5,8(1)
	li 5,1
.Llength:
	lbzx 6,4,5
	cmpwi 6,0
	addi 5,5,1
	bne .Llength
	addi 5,5,-1
	add 6,3,5
	stw 6,12(1)
	bl strncasecmp
	cmpwi 3,0
	lwz 0,36(1)
	lwz 5,8(1)
	lwz 3,12(1)
	mtlr 0
	addi 1,1,32
	bne .Lmiss
	lbz 6,0(3)
.Lslash:
	cmpwi 6,47
	bne .Lmiss
	addi 3,3,1
	li 4,0
.Lname:
	lbzx 6,3,4
	cmpwi 6,0
	beq .Lfound
	cmpwi 6,47
	beq .Lfound
	addi 4,4,1
	b .Lname
.Lfound:
	stw 4,0(5)
	blr
.Lmiss:
	li 3,0
	blr
	.size ag_fix_entry,.-ag_fix_entry

	.globl ag_fix_ends
	.type ag_fix_ends,@function
ag_fix_ends:
	li 5,0
.Lsuffix:
	lbzx 6,4,5
	cmpwi 6,0
	beq .Lstring
	lbzx 7,3,5
	cmpwi 7,0
	beq .Lmiss
	addi 5,5,1
	b .Lsuffix
.Lstring:
	lbzx 7,3,5
	cmpwi 7,0
	beq .Lmiss
.Ladvance:
	addi 3,3,1
	lbzx 7,3,5
	cmpwi 7,0
	bne .Ladvance
	mflr 0
	stwu 1,-16(1)
	stw 0,20(1)
	bl strcasecmp
	lwz 0,20(1)
	cntlzw 3,3
	srwi 3,3,5
	mtlr 0
	addi 1,1,16
	blr
	.size ag_fix_ends,.-ag_fix_ends
