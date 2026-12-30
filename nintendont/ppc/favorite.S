/* GPL-2.0-or-later. Broadway launch record parser. r3 private mutable text,
 * r4 separate Favorite, r5 system name table, r6 number of systems.
 * Keep 24 pointers and lengths, never a second 1620-byte Favorite. */
	.text
	.balign 4
	.globl ag_favorite_parse
	.type ag_favorite_parse,@function
ag_favorite_parse:
	stwu 1,-240(1)
	stmw 24,208(1)
	addi 24,1,16
	addi 25,1,112
	mr 26,4
	mr 27,5
	mr 28,6
	mr 29,3
	li 0,0
.Lline:
	cmpwi 29,0
	beq .Lfail
	lbz 7,0(29)
	cmpwi 7,0
	beq .Lfail
	stw 29,0(24)
	mr 30,29
	li 31,0
	cmpwi 7,35
	beq .Lskip
.Lscan:
	lbz 7,0(29)
	cmpwi 7,0
	beq .Lend
	cmpwi 7,10
	beq .Lend
	cmpwi 7,13
	beq .Lend
	cmpwi 7,9
	addi 29,29,1
	bne .Lscan
	stb 0,-1(29)
	subf 8,30,29
	addi 8,8,-1
	stwx 8,25,31
	addi 31,31,4
	cmpwi 31,96
	beq .Lskip
	stwx 29,24,31
	mr 30,29
	b .Lscan
.Lend:
	subf 8,30,29
	stwx 8,25,31
	addi 31,31,4
	cmpwi 7,13
	bne .Lnext
	stb 0,0(29)
	addi 29,29,1
	b .Lrest
.Lskip:
	/* Tabs in comments and beyond field 24 are left unchanged. */
	lbz 7,0(29)
	cmpwi 7,0
	beq .Lnext
	cmpwi 7,10
	beq .Lnext
	cmpwi 7,13
	addi 29,29,1
	bne .Lskip
	stb 0,-1(29)
.Lrest:
	lbz 7,0(29)
	cmpwi 7,0
	beq .Lnext
	cmpwi 7,10
	beq .Lnext
	addi 29,29,1
	b .Lrest
.Lnext:
	cmpwi 7,0
	beq .Lvalidate
	stb 0,0(29)
	addi 29,29,1
.Lvalidate:
	cmpwi 31,16
	blt .Lline
	lwz 7,12(25)
	addi 7,7,-1
	cmplwi 7,254
	bgt .Lline
	lwz 7,4(25)
	cmplwi 7,8
	bge .Lline
	lwz 7,0(25)
	cmplwi 7,8
	bge .Lline
	mr 8,27
	mtctr 28
.Lsystem:
	lwz 9,0(8)
	lwz 10,0(24)
.Lchar:
	lbz 11,0(9)
	lbz 12,0(10)
	cmpw 11,12
	bne .Ltry
	cmpwi 11,0
	beq .Laccept
	addi 9,9,1
	addi 10,10,1
	b .Lchar
.Ltry:
	addi 8,8,4
	bdnz .Lsystem
	b .Lline
.Lfail:
	li 3,0
	b .Lreturn

.Laccept:
	/* From here the record is valid. Keep optional oversized fields empty. */
	mr 8,26
	li 7,81
	mtctr 7
.Lclear:
	stw 0,0(8)
	stw 0,4(8)
	stw 0,8(8)
	stw 0,12(8)
	stw 0,16(8)
	addi 8,8,20
	bdnz .Lclear

	.macro copy_bytes
	cmpwi 7,0
	beq 2f
	mtctr 7
1:
	lbz 10,0(8)
	addi 8,8,1
	stb 10,0(9)
	addi 9,9,1
	bdnz 1b
2:
	.endm
	.macro field offset,dest
	lwz 7,\offset(25)
	lwz 8,\offset(24)
	addi 9,26,\dest
	copy_bytes
	.endm
	field 0,0
	field 4,8
	field 12,80
	/* Normalize usb1:/ to usb:/ only after checking the original size. */
	lwz 7,80(26)
	lis 8,0x7573
	ori 8,8,0x6231
	cmpw 7,8
	bne .Ltitle
	lhz 7,84(26)
	cmplwi 7,0x3a2f
	bne .Ltitle
	addi 8,26,84
.Lshift:
	lbz 7,0(8)
	stb 7,-1(8)
	addi 8,8,1
	cmpwi 7,0
	bne .Lshift
.Ltitle:
	/* Copy before filtering so unused bytes match snprintf + in-place compaction. */
	lwz 7,8(25)
	cmplwi 7,63
	ble .LcopyTitle
	li 7,63
.LcopyTitle:
	lwz 8,8(24)
	addi 9,26,16
	copy_bytes
	addi 8,26,16
	mr 9,8
.Lfilter:
	lbz 7,0(8)
	cmpwi 7,0
	beq .LtitleEnd
	addi 8,8,1
	cmpwi 7,32
	blt .Lfilter
	cmpwi 7,127
	blt .Lput
	cmpwi 7,192
	blt .Lfilter
	cmpwi 7,195
	bne .Lunknown
	lbz 10,0(8)
	cmpwi 10,169
	bne .Lunknown
	addi 8,8,1
	li 7,127
	b .Lput
.Lunknown:
	li 7,63
.Lput:
	stb 7,0(9)
	addi 9,9,1
	b .Lfilter
.LtitleEnd:
	stb 0,0(9)
	cmpwi 31,16
	ble .Lsuccess
	lwz 7,16(25)
	cmplwi 7,128
	bge .Lprogram
	field 16,336
.Lprogram:
	cmpwi 31,20
	ble .Lsuccess
	lwz 7,20(25)
	cmplwi 7,128
	bge .Lsuccess
	field 20,464
	li 11,24
	li 12,0
	addi 9,26,592
.Largs:
	cmpw 11,31
	bge .Lsave
	lwzx 7,25,11
	addi 7,7,1
	add 6,12,7
	cmplwi 6,1024
	bgt .Loverflow
	mr 12,6
	lwzx 8,24,11
	copy_bytes
	addi 11,11,4
	b .Largs
.Loverflow:
	stb 0,464(26)
.Lsave:
	stw 12,1616(26)
.Lsuccess:
	li 3,1
.Lreturn:
	lmw 24,208(1)
	addi 1,1,240
	blr
	.size ag_favorite_parse,.-ag_favorite_parse
