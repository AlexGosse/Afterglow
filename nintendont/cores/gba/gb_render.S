/* SPDX-License-Identifier: GPL-2.0-or-later
 * Game Boy scrolling background, LCD blanking, and window.
 * r14 points to AgGbLine. Keep the live pixel, tile masks and color
 * state in saved registers across monochrome palette-change callbacks.
 */
	.text
	.balign 4
	.globl ag_gb_render
	.type ag_gb_render,@function
ag_gb_render:
	stwu 1,-128(1)
	mflr 0
	stw 0,132(1)
	stmw 14,56(1)
	mr 14,3
	lwz 19,0(14)             /* output */
	lwz 20,4(14)             /* priority tags */
	lwz 21,8(14)             /* palette */
	lwz 22,12(14)            /* optional filter */
	lwz 23,16(14)            /* first VRAM bank */
	lwz 24,52(14)            /* CGB, SGB, colorize, double speed */
	lwz 17,56(14)            /* LY */
	lwz 11,48(14)
	lbz 31,0(11)             /* cached BGP */
	li 15,0
	cmplwi 17,144
	blt .Llcd
	/* VBlank clears the output but leaves priority tags untouched. */
	li 11,0
	li 12,80
	mtctr 12
	addi 19,19,-4
1:
	stwu 11,4(19)
	bdnz 1b
	b .Lreturn

.Llcd:
	lwz 11,60(14)
	andi. 12,11,128
	beq .Loff
	or 12,11,24
	andi. 12,12,1
	beq .Lhidden
	lwz 12,64(14)
	andi. 12,12,0x100
	beq .Lhidden
	li 18,0x1800
	rlwimi 18,11,7,21,21
	b .Lbackground

.Lhidden:
	andi. 12,24,1
	bne .Loff
	ori 24,24,32
.Lflat:
	li 30,0
	li 27,0
	b .Lemit

.Loff:
	/* LCD-off uses palette zero in DMG mode and white in CGB mode. */
	li 11,0x7fff
	andi. 12,24,1
	bne 1f
	lhz 11,0(21)
	andi. 11,11,0x7fff
1:
	cmpwi 22,0
	beq 1f
	slwi 11,11,1
	lhzx 11,22,11
1:
	li 12,160
	li 10,0
	mtctr 12
1:
	sthx 11,19,10
	li 9,0
	sthx 9,20,10
	addi 10,10,2
	bdnz 1b
	lwz 11,60(14)
	andi. 11,11,128
	bne .Lwindow_state
	b .Lreturn

	/* BG samples the sprite delay at each tile boundary, but the
	 * window and flat background sample it at every pixel. */
	.macro delayed
	lwz 11,20(14)
	lbzx 12,11,15
	andi. 11,24,8
	beq 1f
	slwi 12,12,1
	addi 26,12,5
	b 2f
1:
	slwi 12,12,2
	addi 26,12,11
2:
	lwz 11,32(14)
	add 26,26,11
	.endm
.Lbackground:
	delayed
	add 12,12,15
	lwz 11,24(14)
	lwz 10,28(14)
	andi. 9,24,8
	beq 1f
	addi 10,10,11
	b 2f
1:
	addi 11,11,4
	addi 10,10,5
2:
	lbzx 25,11,12
	lbzx 10,10,12
	li 16,8
	cmpwi 15,0
	bne 1f
	andi. 11,25,7
	subf 16,11,16
1:
	add 25,25,15
	rlwinm 25,25,29,27,31
	add 10,10,17
	b .Ltile

.Lwindow_state:
	lwz 3,72(14)
	lwz 4,68(14)
	lwz 5,76(14)
	lwz 6,0(3)
	lwz 7,60(14)
	cmpwi 6,-2
	bne 1f
	stw 5,0(4)
	li 6,0
	cmpw 17,5
	ble 2f
	li 6,146
2:
	stw 6,0(3)
	b .Lreturn
1:
	or 8,7,24
	andi. 8,8,1
	beq .Lreturn
	andi. 8,7,32
	beq .Lreturn
	lwz 8,64(14)
	andi. 8,8,0x2000
	beq .Lreturn
	cmpwi 6,-1
	beq 1f
	cmpwi 6,144
	ble 2f
1:
	stw 5,0(4)
	cmpw 17,5
	ble 2f
	li 6,146
	stw 6,0(3)
2:
	lwz 4,0(4)
	cmpw 17,4
	blt .Lreturn
	cmpwi 6,-1
	bne 1f
	li 6,0
	stw 6,0(3)
1:
	cmpwi 6,143
	bgt .Lreturn
	lwz 15,80(14)
	addi 15,15,-7
	cmpwi 15,159
	bgt .Lreturn
	mr 17,6
	li 18,0x1800
	rlwimi 18,7,4,21,21
	li 25,0
	li 16,8
	rlwinm 24,24,0,28,31
	ori 24,24,16
	cmpwi 15,-7
	beq .Lscrolled
	cmpwi 15,0
	bge .Lwindow
	add 16,16,15
	li 15,0
	b .Lwindow

.Lscrolled:
	/* WX=0 uses the first SCX latch and previous window colors. */
	lwz 11,24(14)
	lbz 11,0(11)
	addi 12,11,-1
	andi. 12,12,7
	subfic 12,12,7
	cmpwi 12,1
	bne 1f
	li 12,2
	b 2f
1:
	addi 11,11,1
2:
	andi. 11,11,7
	subf 16,11,16
	cmpwi 12,7
	bne 1f
	cmpwi 17,0
	bgt .Lwindow
	cmpwi 4,0
	beq .Lwindow
1:
	cmpwi 12,0
	beq .Lwindow
	lwz 11,84(14)
	mtctr 12
	li 12,0
1:
	lhzx 10,11,12
	sthx 10,19,12
	addi 12,12,2
	bdnz 1b
.Lwindow:
	mr 10,17
.Ltile:
	/* r10 source Y, r25 tile column, r16 number of source pixels. */
	rlwinm 11,10,2,22,26
	or 11,11,25
	or 11,11,18
	lbzx 9,23,11
	li 27,0
	andi. 12,24,1
	beq 1f
	addi 11,11,8192
	lbzx 27,23,11
1:
	lwz 11,60(14)
	andi. 11,11,16
	bne 1f
	xori 9,9,128
	addi 9,9,128
1:
	andi. 11,27,64
	beq 1f
	xori 10,10,7
1:
	slwi 9,9,4
	rlwimi 9,10,1,28,30
	rlwimi 9,27,10,18,18
	add 9,9,23
	lbz 28,0(9)
	lbz 29,1(9)
	andi. 11,27,32
	beq 1f
	lwz 11,40(14)
	lbzx 28,11,28
	lbzx 29,11,29
1:
	subfic 11,16,8
	slw 28,28,11
	slw 29,29,11
	/* High half holds the CGB palette offset; low half the tags. */
	rlwinm 11,27,18,11,13
	andi. 12,27,128
	beq 1f
	ori 11,11,0x300
1:
	rlwinm 27,24,4,23,23
	or 27,27,11
.Lpixel:
	rlwinm 30,28,25,31,31
	rlwimi 30,29,26,30,30
	cmpwi 15,0
	blt .Ladvance
.Lemit:
	or 11,27,30
	slwi 12,15,1
	sthx 11,20,12
	andi. 11,24,1
	beq .Lmono
	srwi 11,27,16
	add 30,30,11
	b .Lcolor

.Lmono:
	andi. 11,24,48
	beq .Lsample_bgp
	delayed
.Lsample_bgp:
	lbzx 11,26,15
	andi. 12,24,2
	bne .Lsuper
	cmpw 31,11
	beq 1f
	mr 31,11
	lwz 12,44(14)
	mtctr 12
	mr 3,31
	li 4,0
	bctrl
1:
	mr 11,31
	andi. 12,24,32
	bne .Lmono_blank
	andi. 12,24,4
	beq .Lmap
	andi. 12,24,16
	beq .Lcolor
	addi 30,30,4
	b .Lcolor
.Lsuper:
	andi. 12,24,32
	bne .Lmono_blank
	slwi 30,30,1
	srw 30,11,30
	andi. 30,30,3
	beq .Lcolor
	lwz 11,36(14)
	srwi 12,15,3
	lbzx 11,11,12
	slwi 11,11,2
	add 30,30,11
	b .Lcolor
.Lmono_blank:
	andi. 30,11,3
	b .Lcolor
.Lmap:
	slwi 30,30,1
	srw 30,11,30
	andi. 30,30,3
.Lcolor:
	slwi 11,30,1
	lhzx 11,21,11
	andi. 11,11,0x7fff
	cmpwi 22,0
	beq 1f
	slwi 11,11,1
	lhzx 11,22,11
1:
	slwi 12,15,1
	sthx 11,19,12
.Ladvance:
	addi 15,15,1
	cmpwi 15,160
	bge .Lline_end
	andi. 11,24,32
	bne .Lflat
	slwi 28,28,1
	slwi 29,29,1
	addic. 16,16,-1
	bne .Lpixel
	andi. 11,24,16
	beq .Lbackground
	addi 25,25,1
	li 16,8
	b .Lwindow
.Lline_end:
	andi. 11,24,16
	beq .Lwindow_state
	lwz 11,72(14)
	addi 17,17,1
	stw 17,0(11)
.Lreturn:
	lwz 11,48(14)
	stb 31,0(11)
	lwz 0,132(1)
	lmw 14,56(1)
	mtlr 0
	addi 1,1,128
	blr
	.size ag_gb_render,.-ag_gb_render
