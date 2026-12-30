/* GPL-2.0-or-later. Wii EABI, build Nintendont 0xB settings from a
 * successfully parsed Favorite. strtoul remains the platform function
 * for whitespace, signs, prefixes and overflow. Validate before writes. */
	.text
	.balign 4
	.globl ag_gc_settings
	.type ag_gc_settings,@function
ag_gc_settings:
	stwu 1,-96(1)
	mflr 0
	stw 0,100(1)
	stmw 24,64(1)
	mr 24,3
	mr 25,4
	mr 26,5
	lwz 6,1616(24)
	cmpwi 6,0
	beq .Lbad
	/* The path contains at most 255 bytes. Removing the colon and
	 * the drive leaves at most 254 bytes, including the leading slash. */
	addi 27,24,79
.Lcolon:
	lbzu 6,1(27)
	cmpwi 6,0
	beq .Lbad
	cmpwi 6,58
	bne .Lcolon
	lbzu 6,1(27)
	cmpwi 6,47
	bne .Lbad
	addi 28,24,592
	addi 29,1,24
	li 30,0
.Lvalue:
	mr 3,28
	addi 4,1,16
	li 5,16
	bl strtoul
	lwz 6,16(1)
	cmpw 6,28
	beq .Lbad
	stwx 3,29,30
	lbz 7,0(6)
	addi 30,30,4
	cmpwi 30,32
	beq .Lend
	cmpwi 7,44
	bne .Lbad
	addi 28,6,1
	b .Lvalue
.Lend:
	cmpwi 7,0
	bne .Lbad
	lwz 6,36(1)
	cmplwi 6,4
	bgt .Lbad
	lwz 31,24(1)
	andi. 0,31,1
	bne .Lbad
	/* Config overrides are applied last, including the drive bit. */
	rlwinm 31,31,0,22,20
	ori 31,31,128
	lwz 6,80(24)
	srwi 6,6,8
	lis 7,0x75
	ori 7,7,0x7362
	cmpw 6,7
	bne .Lflags
	ori 31,31,1024
.Lflags:
	or 31,31,25
	/* The launcher's destination is aligned, but callers may use
	 * arbitrary byte buffers. Only the long clear depends on alignment. */
	.macro put value,offset
	srwi 9,\value,24
	srwi 10,\value,16
	srwi 11,\value,8
	stb 9,\offset(26)
	stb 10,\offset+1(26)
	stb 11,\offset+2(26)
	stb \value,\offset+3(26)
	.endm
	lis 6,0x0107
	ori 6,6,0x0cf6
	put 6,0
	li 6,11
	put 6,4
	put 31,8
	lwz 6,28(1)
	put 6,12
	lwz 6,32(1)
	put 6,16
	addi 7,26,20
	li 8,0
	andi. 0,7,3
	bne .Lunaligned
	li 6,32
	mtctr 6
.Lclear:
	stw 8,0(7)
	stw 8,4(7)
	stw 8,8(7)
	stw 8,12(7)
	addi 7,7,16
	bdnz .Lclear
	b .Lcopy
.Lunaligned:
	li 6,512
	mtctr 6
	addi 7,7,-1
.Lbyte:
	stbu 8,1(7)
	bdnz .Lbyte
.Lcopy:
	addi 7,26,19
	addi 27,27,-1
.Lnext:
	lbzu 6,1(27)
	cmpwi 6,0
	stbu 6,1(7)
	bne .Lnext
	lwz 6,36(1)
	put 6,532
	lwz 6,8(24)
	put 6,536
	lwz 6,40(1)
	lwz 7,44(1)
	lwz 9,48(1)
	lwz 10,52(1)
	stb 6,540(26)
	stb 7,541(26)
	stb 9,542(26)
	stb 10,543(26)
	put 8,544
	li 3,1
	b .Lout
.Lbad:
	li 3,0
.Lout:
	lmw 24,64(1)
	lwz 0,100(1)
	mtlr 0
	addi 1,1,96
	blr
	.size ag_gc_settings,.-ag_gc_settings
