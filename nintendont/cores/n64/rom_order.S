/* GPL-2.0-only. Broadway EABI. r3 = aligned ROM, r4 = whole words,
 * r5 = swap adjacent bytes when nonzero, else reverse each word.
 * No reads beyond the last complete word of a short cache fill. */
	.text
	.balign 4
	.globl ag_rom_order
	.type ag_rom_order,@function
ag_rom_order:
	cmpwi 5,0
	bne .Lhalves
	srwi. 6,4,2
	beq .Ltail
	mtctr 6
	li 7,4
	li 8,8
	li 9,12
.Lwords:
	lwbrx 10,0,3
	lwbrx 11,3,7
	lwbrx 12,3,8
	lwbrx 6,3,9
	stw 10,0(3)
	stw 11,4(3)
	stw 12,8(3)
	stw 6,12(3)
	addi 3,3,16
	bdnz .Lwords
.Ltail:
	andi. 4,4,3
	beqlr
	mtctr 4
.Lword:
	lwbrx 6,0,3
	stw 6,0(3)
	addi 3,3,4
	bdnz .Lword
	blr
.Lhalves:
	cmpwi 4,0
	beqlr
	mtctr 4
.Lpair:
	/* Byte-reversed load followed by a 16-bit rotate preserves half order. */
	lwbrx 6,0,3
	rotlwi 6,6,16
	stw 6,0(3)
	addi 3,3,4
	bdnz .Lpair
	blr
	.size ag_rom_order,.-ag_rom_order
