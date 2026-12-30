/* SPDX-License-Identifier: GPL-2.0-or-later
 * Game Boy sprite selection and rendering. The read-only OAM latch
 * must remain identical between the timing pass and the draw pass.
 */
	.text
	.balign 4
	.globl ag_gb_latch_oam
	.type ag_gb_latch_oam,@function
/* Capture all 40 objects at the mode 2 -> 3 boundary. Both the RAM
 * allocation + 0xfe00 and the latch are word aligned. */
ag_gb_latch_oam:
	.irp i,0,16,32,48,64,80,96,112,128,144
	lwz 5,\i(4)
	lwz 6,\i+4(4)
	lwz 7,\i+8(4)
	lwz 8,\i+12(4)
	stw 5,\i(3)
	stw 6,\i+4(3)
	stw 7,\i+8(3)
	stw 8,\i+12(3)
	.endr
	blr
	.size ag_gb_latch_oam,.-ag_gb_latch_oam

	.globl ag_gb_window_ticks
	.type ag_gb_window_ticks,@function
/* Add 1 or 3 ticks from window X (0..159) to 299. At most 50 sprite
 * ticks per pixel, so a word add cannot carry between lanes. */
ag_gb_window_ticks:
	lis 6,0x0101
	ori 6,6,0x0101
	mullw 5,5,6
	rlwinm 6,4,3,27,28
	clrrwi 4,4,2
	srw 6,5,6
	lwzx 7,3,4
	add 7,7,6
	stwx 7,3,4
	subfic 8,4,156
	srwi. 8,8,2
	beq 2f
	mtctr 8
1:
	addi 4,4,4
	lwzx 7,3,4
	add 7,7,5
	stwx 7,3,4
	bdnz 1b
2:
	/* No sprite can start after x=159, so the tail is uniform. */
	lwz 7,160(3)
	add 7,7,5
	.irp i,0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34
	stw 7,160+4*\i(3)
	.endr
	blr
	.size ag_gb_window_ticks,.-ag_gb_window_ticks

	.globl ag_gb_objects
	.type ag_gb_objects,@function
/* r3 ticks (300 aligned bytes), r4 latch, r5 LCDC, r6 LY, r7 speed,
 * r8 tile callback or null for timing. */
ag_gb_objects:
	stwu 1,-96(1)
	mflr 0
	stw 0,100(1)
	stmw 22,56(1)
	mr 22,3
	mr 23,4
	mr 24,6
	mr 25,7
	mr 26,8
	li 27,0
	li 28,0
	andi. 29,5,4
	slwi 30,29,1
	addi 30,30,8
	cmpwi 26,0
	bne 1f
	li 11,0
	li 12,15
	mtctr 12
	mr 10,22
0:
	.irp off,0,4,8,12,16
	stw 11,\off(10)
	.endr
	addi 10,10,20
	bdnz 0b
1:
	andi. 11,5,0x82
	cmpwi 11,0x82
	bne .Lgb_done
.Lgb_obj:
	lbz 11,0(23)
	lbz 4,1(23)
	addi 12,11,-1
	cmplwi 12,158
	bgt .Lgb_next
	addi 12,4,-1
	cmplwi 12,166
	bgt .Lgb_next
	subf 6,11,24
	addi 6,6,16
	cmplw 6,30
	bge .Lgb_next
	addi 4,4,-8
	cmpwi 26,0
	beq .Lgb_charge
	lbz 3,2(23)
	lbz 7,3(23)
	cmpwi 29,0
	beq 1f
	andi. 3,3,254
1:
	mr 5,24
	mr 8,29
	mr 9,27
	mtctr 26
	bctrl
	b .Lgb_count
.Lgb_charge:
	/* Each sprite increases all subsequent delays. Record only the
	 * starting edge now and expand all ten contributions together. */
	cmpwi 4,0
	bge 1f
	li 4,0
1:
	lbzx 11,22,4
	li 12,5
	cmpwi 25,0
	bne 1f
	andi. 12,28,1
	addi 12,12,2
1:
	add 11,11,12
	stbx 11,22,4
.Lgb_count:
	addi 28,28,1
	cmpwi 28,10
	beq .Lgb_finish
.Lgb_next:
	addi 27,27,1
	addi 23,23,4
	cmpwi 27,40
	blt .Lgb_obj
.Lgb_finish:
	cmpwi 26,0
	bne .Lgb_done
	cmpwi 28,0
	beq .Lgb_done
	/* Prefix sums in four big-endian byte lanes. At most 10*5
	 * ticks can accrue, so the additions cannot carry across lanes. */
	li 11,40
	mtctr 11
	li 8,0
	lis 9,0x0101
	ori 9,9,0x0101
1:
	lwz 10,0(22)
	srwi 11,10,8
	add 10,10,11
	srwi 11,10,16
	add 10,10,11
	add 10,10,8
	stw 10,0(22)
	clrlwi 8,10,24
	mullw 8,8,9
	addi 22,22,4
	bdnz 1b
	/* No sprite starts past pixel 159. */
	.irp i,0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34
	stw 8,4*\i(22)
	.endr
.Lgb_done:
	lmw 22,56(1)
	lwz 0,100(1)
	mtlr 0
	addi 1,1,96
	blr
	.size ag_gb_objects,.-ag_gb_objects

/* r3 pixels, r4 background and OBJ priority tags, r5 tile bank 0,
 * r6 X, r7 packed tile/row/size, r8 packed flags, r9 OAM index,
 * r10 palette, filter, OAM and Super Game Boy attribute row. */
	.globl ag_gb_sprite
	.type ag_gb_sprite,@function
ag_gb_sprite:
	stwu 1,-64(1)
	stmw 20,16(1)
	lwz 20,0(10)
	lwz 21,4(10)
	lwz 22,8(10)
	lwz 23,12(10)
	rlwinm 11,7,24,28,31
	andi. 12,8,64
	beq 1f
	rlwinm 12,7,23,28,28
	ori 12,12,7
	subf 11,11,12
1:
	rlwinm 12,7,4,20,27
	slwi 11,11,1
	add 12,12,11
	andi. 11,8,0x108
	cmpwi 11,0x108
	bne 1f
	addi 12,12,8192
1:
	add 5,5,12
	lbz 24,0(5)
	lbz 25,1(5)
	li 26,1
	mr 27,6
	andi. 11,8,32
	beq 1f
	li 26,-1
	addi 27,6,7
1:
	ori 28,9,0x200
	andi. 29,8,0x800
	andi. 30,8,0x100
	srwi 31,8,16
	li 11,8
	mtctr 11
.Lgb_pixel:
	rlwinm 11,24,25,31,31
	rlwimi 11,25,26,30,30
	cmpwi 11,0
	beq .Lgb_advance
	cmplwi 27,160
	bge .Lgb_advance
	slwi 10,27,1
	lhzx 12,4,10
	cmpwi 12,0x200
	bge .Lgb_tag
	cmpwi 29,0
	beq .Lgb_emit
	andi. 0,8,128
	beq .Lgb_emit
	andi. 0,12,255
	bne .Lgb_advance
	b .Lgb_emit
.Lgb_tag:
	cmpwi 12,0x300
	blt .Lgb_overlap
	beq .Lgb_emit
	cmpwi 29,0
	bne .Lgb_advance
	b .Lgb_emit
.Lgb_overlap:
	clrlwi 12,12,24
	cmpwi 30,0
	bne .Lgb_order
	slwi 7,12,2
	addi 7,7,1
	lbzx 0,22,7
	addi 7,6,8
	cmpw 0,7
	blt .Lgb_advance
	bgt .Lgb_emit
.Lgb_order:
	cmpw 12,9
	blt .Lgb_advance
.Lgb_emit:
	sthx 28,4,10
	cmpwi 30,0
	beq .Lgb_mono
	rlwinm 12,8,2,27,29
	addi 12,12,32
	add 11,11,12
	b .Lgb_color
.Lgb_mono:
	andi. 12,8,0x200
	bne .Lgb_super
	andi. 12,8,0x400
	beq .Lgb_map
	rlwinm 12,8,30,29,29
	addi 12,12,8
	add 11,11,12
	b .Lgb_color
.Lgb_super:
	slwi 11,11,1
	srw 11,31,11
	andi. 11,11,3
	beq .Lgb_color
	srwi 12,27,3
	lbzx 12,23,12
	slwi 12,12,2
	add 11,11,12
	b .Lgb_color
.Lgb_map:
	slwi 11,11,1
	srw 11,31,11
	andi. 11,11,3
.Lgb_color:
	slwi 11,11,1
	lhzx 11,20,11
	andi. 11,11,0x7fff
	cmpwi 21,0
	beq 1f
	slwi 11,11,1
	lhzx 11,21,11
1:
	sthx 11,3,10
.Lgb_advance:
	slwi 24,24,1
	slwi 25,25,1
	add 27,27,26
	bdnz .Lgb_pixel
	lmw 20,16(1)
	addi 1,1,64
	blr
	.size ag_gb_sprite,.-ag_gb_sprite
