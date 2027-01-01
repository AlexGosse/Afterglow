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

	/* Visit layers in tie-break order. */
	.macro candidate base,bit
	lwzx 12,\base,22
	rlwinm 30,11,0,0,7
	cmplw 12,30
	bge 1f
	mr 11,12
	li 29,\bit
1:
	.endm

	.macro backgrounds mode
	mr 11,6
	li 29,32
	.if \mode != 2
	candidate 14,1
	candidate 15,2
	.endif
	candidate 16,4
	.if \mode != 1
	candidate 17,8
	.endif
	.endm

	.macro tiled name, mode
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
.Lpixel\@:
	backgrounds \mode
	lwzx 0,5,22
	rlwinm 30,11,0,0,7
	cmplw 0,30
	bge .Lstore_mix\@
	mr 12,0
	andis. 30,12,1
	beq .Lopaque\@
	.if \mode == 0
	/* The portable standard Mode 0 path compares r_back to the
	 * winning sprite's priority. In that path only backdrop qualifies. */
	mr 11,6
	li 29,32
	.endif
	srwi 30,7,8
	and. 30,30,29
	bne .Lalpha\@
	b .Lbright\@
	blend_pixels \@
.Lstore_mix\@:
	stwx 11,3,22
	addi 22,22,4
	bdnz .Lpixel\@
	lmw 14,16(1)
	addi 1,1,96
	blr
	.size \name,.-\name
	.endm

	/* Lines with effects, with or without windows. A layer has one priority for the whole line, so the layers are
	 * sorted once and the first opaque texel is the front pixel. The one behind it is only looked for when it is
	 * needed: for a first target of alpha blending.
	 *
	 * r0 OBJ, r12 the front pixel, r11 the one behind and the result, r22 byte offset, r14-r17 the sorted layers,
	 * r18-r21 about each its window bit, 1<<16 for a first target and 1<<17 for a second. r24, r25 as in blend.inc.
	 * CR6: OBJ first and second target, backdrop first and second. CR7: alpha, brighter or darker, darker, A+B>16.
	 * Windows: r23 descriptor, r4 OBJ window, r27, r28 horizontal flags, r29, r7 vertical enables, r31 the mask. */
	/* A layer without an opaque texel goes last. */
	.macro priority key,layer
	li 11,240
	mtctr 11
	addi 11,\layer,-4
1:
	lwzu 12,4(11)
	cmpwi 12,0
	bge 2f
	bdnz 1b
2:
	srwi \key,12,24
	.endm

	.macro sorted a,b
	cmplw 26+\a,26+\b
	ble 1f
	mr 11,26+\a
	mr 26+\a,26+\b
	mr 26+\b,11
	mr 11,14+\a
	mr 14+\a,14+\b
	mr 14+\b,11
	mr 11,18+\a
	mr 18+\a,18+\b
	mr 18+\b,11
1:
	.endm

	/* Looks for the next opaque texel from layer k on, r\to gets it. */
	.macro look k,to,masked,next
	.if \masked
	and. 30,31,18+\k
	beq \next
	.endif
	lwzx \to,14+\k,22
	cmpwi \to,0
	blt \next
	.endm

	.macro mixed name, mode, count, masked
	.globl \name
	.type \name,@function
\name:
	stwu 1,-96(1)
	stmw 14,16(1)
	.if \masked
	mr 23,10
	.endif
	.set at,0
	.irp bg,0,1,2,3
	.if ((\mode == 1) && (\bg == 3)) || ((\mode == 2) && (\bg < 2))
	.else
	lwz 14+at,4*\bg(4)
	li 18+at,1<<\bg
	rlwimi 18+at,7,16-\bg,15,15
	rlwimi 18+at,7,(41-\bg)&31,14,14
	.set at,at+1
	.endif
	.endr
	.set at,0
	.rept \count
	priority 26+at,14+at
	.set at,at+1
	.endr
	sorted 0,1
	.if \count > 2
	sorted 1,2
	.endif
	.if \count > 3
	sorted 2,3
	.endif
	.if \count > 2
	sorted 0,1
	.endif
	.if \count > 3
	sorted 1,2
	sorted 0,1
	.endif
	/* The flags for CR6 and CR7. */
	rlwinm 30,7,3,24,24
	rlwimi 30,7,26,25,25
	rlwimi 30,7,0,26,26
	rlwimi 30,7,23,27,27
	rlwinm 11,7,0,24,25
	cmpwi 11,0x40
	blt 2f
	bgt 1f
	ori 30,30,8
	b 2f
1:
	ori 30,30,4
	rlwimi 30,7,27,30,30
2:
	add 11,8,9
	cmpwi 11,16
	ble 1f
	ori 30,30,1
1:
	mtcrf 3,30
	.if \masked
	lwz 27,0(23)
	lwz 28,4(23)
	lwz 4,8(23)
	lwz 29,12(23)
	lwz 7,16(23)
	lwz 10,36(23)
	.endif
	lis 24,0x0400
	ori 24,24,0x8020
	lis 25,0x03e0
	ori 25,25,0x7c1f
	li 11,240
	mtctr 11
	li 22,0
.Lmix_pixel\name:
	.if \masked
	srwi 11,22,2
	lbzx 30,27,11
	and. 30,30,29
	bne 1f
	lbzx 30,28,11
	and. 30,30,7
	bne 2f
	lwzx 30,4,22
	lwz 31,28(23)
	cmpwi 30,0
	blt 3f
	lwz 31,32(23)
	b 3f
1:
	lwz 31,20(23)
	b 3f
2:
	lwz 31,24(23)
3:
	lwzx 0,5,22
	andi. 30,31,16
	clrlwi 31,31,26
	bne 1f
	lis 0,0x8000
1:
	.else
	lwzx 0,5,22
	.endif
	/* The front pixel, one path for each layer. */
	.set k,0
	.rept \count
	look_from \name,%k,\count,\masked
	.set k,k+1
	.endr
	/* No background here: OBJ or backdrop. */
	cmpwi 0,0
	mr 11,6
	mfcr 30
	rlwinm 30,30,13,14,14
	bge .Lmix_obj\name
	mr 12,6
	bf 26,.Lmix_store\name
	.if \masked
	andi. 30,31,32
	beq .Lmix_store\name
	.endif
	bt 29,.Lmix_bright\name
	bf 28,.Lmix_store\name
	bt 27,.Lmix_alpha\name
.Lmix_store\name:
	stwx 12,3,22
	addi 22,22,4
	bdnz .Lmix_pixel\name
	b .Lmix_done\name

	/* OBJ is in front, r11 is behind it and a second target if r30 has 1<<17. Semitransparent ones don't
	 * ask the window or the first targets. */
.Lmix_obj\name:
	andis. 12,0,1
	mr 12,0
	bne 1f
	bf 24,.Lmix_store\name
	.if \masked
	andi. 12,31,32
	mr 12,0
	beq .Lmix_store\name
	.endif
	bt 29,.Lmix_bright\name
	bf 28,.Lmix_store\name
	andis. 30,30,2
	bne .Lmix_alpha\name
	b .Lmix_store\name
1:
	andis. 30,30,2
	bne .Lmix_alpha\name
	bf 24,.Lmix_store\name
	bf 29,.Lmix_store\name
.Lmix_bright\name:
	rlwimi 12,12,16,0,15
	and 12,12,25
	bt 30,1f
	subf 30,12,25
	mullw 30,30,10
	srwi 30,30,4
	add 11,12,30
	b .Lmix_mask\name
1:
	mullw 30,12,10
	srwi 30,30,4
	and 30,30,25
	subf 11,30,12
	b .Lmix_mask\name
	/* OBJ or the backdrop is behind a background. */
.Lmix_behind_obj\name:
	bf 25,.Lmix_store\name
	mr 11,0
	b .Lmix_alpha\name
.Lmix_behind\name:
	cmpwi 0,0
	bge .Lmix_behind_obj\name
	bf 27,.Lmix_store\name
	mr 11,6
.Lmix_alpha\name:
	rlwimi 12,12,16,0,15
	rlwimi 11,11,16,0,15
	and 12,12,25
	and 11,11,25
	mullw 12,12,8
	mullw 11,11,9
	add 11,11,12
	srwi 11,11,4
	bf 31,.Lmix_mask\name
	and 30,11,24
	srwi 31,30,5
	subf 30,31,30
	or 11,11,30
.Lmix_mask\name:
	and 11,11,25
	srwi 30,11,16
	or 11,11,30
	stwx 11,3,22
	addi 22,22,4
	bdnz .Lmix_pixel\name
.Lmix_done\name:
	lmw 14,16(1)
	addi 1,1,96
	blr
	.size \name,.-\name
	.endm

	.altmacro
	/* If layer k has the first opaque texel, all of the rest for this pixel. */
	.macro look_from name,k,count,masked
	look \k,12,\masked,.Lnext\@
	cmplw 0,12
	bge .Lover\@
	mr 11,12
	mr 30,18+\k
	b .Lmix_obj\name
.Lover\@:
	andis. 30,18+\k,1
	beq .Lmix_store\name
	.if \masked
	andi. 30,31,32
	beq .Lmix_store\name
	.endif
	bt 29,.Lmix_bright\name
	bf 28,.Lmix_store\name
	.set j,\k+1
	.rept \count-1-\k
	look_behind \name,%j,\masked
	.set j,j+1
	.endr
	b .Lmix_behind\name
.Lnext\@:
	.endm
	.macro look_behind name,j,masked
	look \j,11,\masked,.Lnext\@
	cmplw 0,11
	blt .Lmix_behind_obj\name
	andis. 30,18+\j,2
	beq .Lmix_store\name
	b .Lmix_alpha\name
.Lnext\@:
	.endm

	tiled ag_gba_tiled0,0
	tiled ag_gba_tiled1,1
	tiled ag_gba_tiled2,2
	mixed ag_gba_tiled0_fx,0,4,0
	mixed ag_gba_tiled1_fx,1,3,0
	mixed ag_gba_tiled2_fx,2,2,0
	mixed ag_gba_tiled0_windows,0,4,1
	mixed ag_gba_tiled1_windows,1,3,1
	mixed ag_gba_tiled2_windows,2,2,1
