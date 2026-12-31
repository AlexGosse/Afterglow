/* SPDX-License-Identifier: GPL-2.0-or-later
 * VBA-M tiled composition. Each entry takes the output, a four-pointer
 * BG table, OBJ, backdrop, blend control, alpha A/B and brightness
 * (or an AgGbaWindows pointer for the windowed variant).
 *
 * r14-r17 are the BG base pointers, r18-r21 hold window or pixel state.
 * r22 is the byte offset, r23 the optional window descriptor, r31 the
 * visibility mask. r0 holds OBJ, r11/r29 the current pixel and layer.
 */
#include "blend.inc"
	.text
	.balign 4

	/* Standard Mode 0 without effects. Each opaque background pixel
	 * uses its layer's priority for the whole line. Sort adjacent
	 * pointers once, retaining BG number order on ties. */
	.macro order a,b,left,right
	cmplw \a,\b
	ble 1f
	mr 11,\a
	mr \a,\b
	mr \b,11
	mr 12,\left
	mr \left,\right
	mr \right,12
1:
	.endm
	.globl ag_gba_tiled0_plain
	.type ag_gba_tiled0_plain,@function
ag_gba_tiled0_plain:
	stwu 1,-32(1)
	stmw 28,16(1)
	lwz 28,0(4)
	lwz 29,4(4)
	lwz 30,8(4)
	lwz 31,12(4)
	order 7,8,28,29
	order 8,9,29,30
	order 7,8,28,29
	order 9,10,30,31
	order 8,9,29,30
	order 7,8,28,29
	li 4,240
	mtctr 4
	li 4,0
.Lplain_pixel:
	lwzx 8,5,4
	/* Disabled layers and transparent texels have bit 31 set. */
	.irp bg,28,29,30,31
	lwzx 7,\bg,4
	cmpwi 7,0
	bge .Lplain_obj
	.endr
	mr 7,6
.Lplain_obj:
	/* OBJ priority bytes are even and BG priorities are odd. */
	cmplw 8,7
	bge .Lplain_store
	mr 7,8
.Lplain_store:
	stwx 7,3,4
	addi 4,4,4
	bdnz .Lplain_pixel
	lmw 28,16(1)
	addi 1,1,32
	blr
	.size ag_gba_tiled0_plain,.-ag_gba_tiled0_plain

	/* Resolve the horizontal flags using cached pointers and the vertical
	 * enables latched for this scanline. Only the winning mask is loaded. */
	.macro window_mask desc,win0,win1,active0,active1
	srwi 11,22,2
	lbzx 30,\win0,11
	and. 30,30,\active0
	bne .Lw0\@
	lbzx 30,\win1,11
	and. 30,30,\active1
	bne .Lw1\@
	lwzx 30,4,22
	cmpwi 30,0
	lwz 31,28(\desc)
	blt .Lvisible\@
	lwz 31,32(\desc)
	b .Lvisible\@
.Lw0\@:
	lwz 31,20(\desc)
	b .Lvisible\@
.Lw1\@:
	lwz 31,24(\desc)
.Lvisible\@:
	/* Keep all six enables in volatile CR6/7 while comparisons use
	 * CR0. Each test then needs only a conditional branch. */
	mtcrf 3,31
	.endm

	.macro hidden bit,where
	.if \bit == 1
	bf 31,\where
	.elseif \bit == 2
	bf 30,\where
	.elseif \bit == 4
	bf 29,\where
	.elseif \bit == 8
	bf 28,\where
	.elseif \bit == 16
	bf 27,\where
	.else
	.error "invalid GBA window layer"
	.endif
	.endm

	/* Visit layers in tie-break order, skipping masked reads. */
	.macro candidate base,bit,masked
	.if \masked
	hidden \bit,1f
	.endif
	lwzx 12,\base,22
	rlwinm 30,11,0,0,7
	cmplw 12,30
	bge 1f
	mr 11,12
	li 29,\bit
1:
	.endm

	.macro backgrounds mode, masked
	mr 11,6
	li 29,32
	.if \mode != 2
	candidate 14,1,\masked
	candidate 15,2,\masked
	.endif
	candidate 16,4,\masked
	.if \mode != 1
	candidate 17,8,\masked
	.endif
	.endm

	.macro alpha_load dst,base,bit,masked
	.if \masked
	lis \dst,0x8000
	hidden \bit,1f
	.endif
	lwzx \dst,\base,22
1:
	.endm

	/* Alpha uses both front pixels. Keep (color, mask)
	 * in r12/r23 and r11/r29 rather than searching all layers again.
	 * The first two BGs arrive in tie-break order. */
	.macro alpha_pair first,second,firstbit,secondbit,masked
	alpha_load 12,\first,\firstbit,\masked
	alpha_load 11,\second,\secondbit,\masked
	li 23,\firstbit
	li 29,\secondbit
	rlwinm 30,12,0,0,7
	cmplw 11,30
	bge 1f
	mr 30,12
	mr 12,11
	mr 11,30
	li 23,\secondbit
	li 29,\firstbit
1:
	.endm

	.macro alpha_insert base,bit,masked
	.if \masked
	hidden \bit,2f
	.endif
	lwzx 18,\base,22
	rlwinm 30,11,0,0,7
	cmplw 18,30
	bge 2f
	rlwinm 30,12,0,0,7
	cmplw 18,30
	bge 1f
	mr 11,12
	mr 29,23
	mr 12,18
	li 23,\bit
	b 2f
1:
	mr 11,18
	li 29,\bit
2:
	.endm

	.macro alpha_line mode,id,masked
	.if \masked
	/* Alpha does not consume brightness, so reuse those registers
	 * for the descriptor and the two vertical enables. */
	mr 10,23
	mr 27,20
	mr 28,21
	mr 20,18
	mr 21,19
	.endif
	srwi 19,7,8
.Lpair_pixel\id:
	.if \masked
	window_mask 10,20,21,27,28
	.endif
	.if \mode == 2
	alpha_pair 16,17,4,8,\masked
	.else
	alpha_pair 14,15,1,2,\masked
	alpha_insert 16,4,\masked
	.if \mode == 0
	alpha_insert 17,8,\masked
	.endif
	.endif
	alpha_insert 5,16,\masked
	/* Resolve transparent candidates to the backdrop only after
	 * selecting the two lowest priorities. A semitransparent OBJ
	 * bypasses the first target test, never the second. */
	cmpwi 12,0
	bge 1f
	mr 12,6
	li 23,32
1:
	andis. 30,12,1
	bne 2f
	.if \masked
	bf 26,.Lopaque\id
	.endif
	and. 30,23,7
	beq .Lopaque\id
2:
	cmpwi 11,0
	bge 3f
	mr 11,6
	li 29,32
3:
	and. 30,29,19
	beq .Lopaque\id
	blend_pixels \id,1
.Lstore_mix\id:
	stwx 11,3,22
	addi 22,22,4
	bdnz .Lpair_pixel\id
	.endm

	.macro tiled name, mode, fx
	.globl \name
	.type \name,@function
\name:
	stwu 1,-96(1)
	stmw 14,16(1)
	.if \mode != 2
	lwz 14,0(4)
	lwz 15,4(4)
	.endif
	lwz 16,8(4)
	.if \mode != 1
	lwz 17,12(4)
	.endif
	.if \fx == 2
	mr 23,10
	lwz 4,8(23)
	lwz 10,36(23)
	lwz 18,0(23)
	lwz 19,4(23)
	lwz 20,12(23)
	lwz 21,16(23)
	.endif
	lis 24,0x0400
	ori 24,24,0x8020
	lis 25,0x03e0
	ori 25,25,0x7c1f
	add 26,8,9
	andi. 27,7,0xc0
	andi. 28,7,16
	li 22,0
	li 11,240
	mtctr 11
	.if \fx
	cmpwi 27,0x40
	bne .Lpixel\@
	.if \fx == 2
	alpha_line \mode,pair\@,1
	.else
	alpha_line \mode,pair\@,0
	.endif
	b .Ldone\@
	.endif
.Lpixel\@:
	.if \fx == 2
	window_mask 23,18,19,20,21
	backgrounds \mode,1
	bf 27,.Lbackground\@
	.else
	backgrounds \mode,0
	.endif
	lwzx 0,5,22
	rlwinm 30,11,0,0,7
	cmplw 0,30
	bge .Lbackground\@
	mr 12,0
	andis. 30,12,1
	bne .Lsemi_obj\@
	.if \fx
	.if \fx == 2
	bf 26,.Lopaque\@
	.endif
	cmpwi 28,0
	beq .Lopaque\@
	cmpwi 27,0x40
	blt .Lopaque\@
	bgt .Lbrightness\@
	.else
	b .Lopaque\@
	.endif
.Lsemi_obj\@:
	.if (\mode == 0) && (\fx == 0)
	/* The portable standard Mode 0 path compares r_back to the
	 * winning sprite's priority. In that path only backdrop qualifies. */
	mr 11,6
	li 29,32
	.endif
	srwi 30,7,8
	and. 30,30,29
	bne .Lalpha\@
	b .Lbright\@
.Lbackground\@:
	.if \fx
	.if \fx == 2
	bf 26,.Lstore_mix\@
	.endif
	and. 30,7,29
	beq .Lstore_mix\@
	cmpwi 27,0x40
	blt .Lstore_mix\@
	mr 12,11
	bgt .Lbrightness\@
	.else
	b .Lstore_mix\@
	.endif
	blend_pixels \@
.Lstore_mix\@:
	stwx 11,3,22
	addi 22,22,4
	bdnz .Lpixel\@
.Ldone\@:
	lmw 14,16(1)
	addi 1,1,96
	blr
	.size \name,.-\name
	.endm

	tiled ag_gba_tiled0,0,0
	tiled ag_gba_tiled0_fx,0,1
	tiled ag_gba_tiled0_windows,0,2
	tiled ag_gba_tiled1,1,0
	tiled ag_gba_tiled1_fx,1,1
	tiled ag_gba_tiled1_windows,1,2
	tiled ag_gba_tiled2,2,0
	tiled ag_gba_tiled2_fx,2,1
	tiled ag_gba_tiled2_windows,2,2
