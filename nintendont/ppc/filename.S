/* GPL-2.0-or-later. FatFs UTF-16 filename to shelf UTF-8.
 * Keep the portable routine's five-byte reservation, partial writes on error
 * and treatment of an unpaired surrogate as a single three-byte unit. */
	.text
	.balign 4
	.globl ag_fix_utf8
	.type ag_fix_utf8,@function
ag_fix_utf8:
	addi 3,3,-2
	addi 4,4,-1
	add 5,5,4
	addi 5,5,-4
.Lread:
	lhzu 6,2(3)
	cmplwi 6,32
	blt .Lcontrol
	cmplw 4,5
	bge .Lerror
	cmplwi 6,128
	bge .Lmulti
	stbu 6,1(4)
	b .Lread
.Lcontrol:
	cmpwi 6,0
	bne .Lerror
	stb 6,1(4)
	li 3,1
	blr
.Lerror:
	li 3,0
	blr
.Lmulti:
	cmplwi 6,0x800
	bge .Lwide
	srwi 7,6,6
	ori 7,7,0xc0
	stbu 7,1(4)
	b .Llast
.Lwide:
	srwi 7,6,10
	cmpwi 7,54
	bne .Lthree
	lhz 8,2(3)
	srwi 7,8,10
	cmpwi 7,55
	bne .Lthree
	addi 3,3,2
	rlwinm 6,6,10,12,21
	rlwimi 6,8,0,22,31
	addis 6,6,1
	srwi 7,6,18
	ori 7,7,0xf0
	stbu 7,1(4)
	rlwinm 7,6,20,26,31
	ori 7,7,0x80
	b .Lmiddle
.Lthree:
	srwi 7,6,12
	ori 7,7,0xe0
.Lmiddle:
	stbu 7,1(4)
	rlwinm 7,6,26,26,31
	ori 7,7,0x80
	stbu 7,1(4)
.Llast:
	clrlwi 7,6,26
	ori 7,7,0x80
	stbu 7,1(4)
	b .Lread
	.size ag_fix_utf8,.-ag_fix_utf8
