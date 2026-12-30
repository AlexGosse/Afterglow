/* SPDX-License-Identifier: GPL-2.0-or-later
 * Broadway EABI. r3 = word-aligned buffer, r4 = number of stereo pairs.
 * Rotate the two 16-bit channels without touching sample bits or byte order.
 * Only volatile registers, CR0 and CTR change. */
	.text
	.balign 4
	.globl ag_gba_stereo
	.type ag_gba_stereo,@function
ag_gba_stereo:
	addi 3,3,-4
	srwi. 5,4,3
	beq .Lstereo_tail
	mtctr 5
.Lstereo_block:
	lwz 5,4(3)
	lwz 6,8(3)
	lwz 7,12(3)
	lwz 8,16(3)
	rotlwi 5,5,16
	rotlwi 6,6,16
	rotlwi 7,7,16
	rotlwi 8,8,16
	lwz 9,20(3)
	lwz 10,24(3)
	lwz 11,28(3)
	lwz 12,32(3)
	stw 5,4(3)
	stw 6,8(3)
	stw 7,12(3)
	stw 8,16(3)
	rotlwi 9,9,16
	rotlwi 10,10,16
	rotlwi 11,11,16
	rotlwi 12,12,16
	stw 9,20(3)
	stw 10,24(3)
	stw 11,28(3)
	stwu 12,32(3)
	bdnz .Lstereo_block
.Lstereo_tail:
	andi. 4,4,7
	beqlr
	mtctr 4
.Lstereo_pair:
	lwz 5,4(3)
	rotlwi 5,5,16
	stwu 5,4(3)
	bdnz .Lstereo_pair
	blr
	.size ag_gba_stereo,.-ag_gba_stereo
