/* SPDX-License-Identifier: GPL-2.0-or-later
 * Shared color math for the tile and bitmap mixers. r12 is the top
 * pixel, r11 the second pixel and result. r28 enables sprite brightness.
 * The caller supplies the constants in r24-r27 and its own store label.
 */
	.macro blend_pixels id,alpha_only=0
.Lalpha\id:
	/* Blend three channels independently in one multiply per source. */
	rlwimi 12,12,16,0,15
	rlwimi 11,11,16,0,15
	and 12,12,25
	and 11,11,25
	mullw 12,12,8
	mullw 11,11,9
	add 11,11,12
	srwi 11,11,4
	cmpwi 26,16
	ble .Lmask\id
	and 30,11,24
	srwi 31,30,5
	subf 30,31,30
	or 11,11,30
	.if !\alpha_only
	b .Lmask\id
.Lbright\id:
	cmpwi 28,0
	beq .Lopaque\id
.Lbrightness\id:
	cmpwi 27,0x80
	blt .Lopaque\id
	rlwimi 12,12,16,0,15
	and 12,12,25
	bgt .Ldarker\id
	subf 30,12,25
	mullw 30,30,10
	srwi 30,30,4
	add 11,12,30
	b .Lmask\id
.Ldarker\id:
	mullw 30,12,10
	srwi 30,30,4
	and 30,30,25
	subf 11,30,12
	.endif
.Lmask\id:
	and 11,11,25
	srwi 30,11,16
	or 11,11,30
	b .Lstore_mix\id
.Lopaque\id:
	mr 11,12
	.endm
