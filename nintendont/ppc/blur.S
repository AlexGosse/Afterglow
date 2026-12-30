/* GPL-2.0-only. Broadway EABI. r3 = output pairs, r4 = GX RGB565
 * tile row, r5 = number of 32-byte tiles. Match the original six
 * sample offsets. The blue sum of nine tiles fits below bit 11.
 * Subtract the green sum once to leave both other lanes packed. */
	.text
	.balign 4
	.globl ag_blur_strip
	.type ag_blur_strip,@function
ag_blur_strip:
	cmpwi 5,0
	beqlr
	mtctr 5
.Ltile:
	lhz 6,0(4)
	lhz 7,6(4)
	lhz 8,12(4)
	lhz 9,18(4)
	lhz 10,24(4)
	lhz 11,30(4)
	add 12,6,7
	andi. 6,6,0x7e0
	andi. 7,7,0x7e0
	add 0,8,9
	andi. 8,8,0x7e0
	andi. 9,9,0x7e0
	add 12,12,0
	add 0,10,11
	andi. 10,10,0x7e0
	andi. 11,11,0x7e0
	add 6,6,7
	add 8,8,9
	add 10,10,11
	add 6,6,8
	add 12,12,0
	add 6,6,10
	subf 12,6,12
	stw 6,4(3)
	stw 12,0(3)
	addi 4,4,32
	addi 3,3,8
	bdnz .Ltile
	blr
	.size ag_blur_strip,.-ag_blur_strip
