/* Broadway depth image helpers for glN64_GX DepthCopy.cpp. GPL-2.0-or-later. */
#ifndef AFTERGLOW_PORTABLE
	.text
	/* Build the full 65536-entry Z16 lookup table in memory order.
	 * r3 table, r4 near Z24, r5 scale, r6 far Z24, r7 clear word. */
	.globl ag_depth_lut
	.type ag_depth_lut,@function
ag_depth_lut:
	clrrwi 6,6,8             /* far-plane test uses the end of each bucket */
	li 8,128                 /* middle of the first bucket */
	lis 9,4
	addi 9,9,-512            /* 261632 */
	li 10,256
	addi 3,3,-2
.Lzgroup:
	mtctr 10
.Lbucket:
	cmplw 8,6
	bge .Lclear
	cmplw 8,4
	ble .Lzero
	subf 11,4,8
	mulhwu 11,11,5
	cmplw 11,9
	ble .Lencode
	mr 11,9
.Lencode:
	slwi 12,11,14
	nor 12,12,12
	oris 12,12,0x0100        /* cap the count of leading ones at 7 */
	cntlzw 12,12
	cmpwi 12,6
	bge .Lpack
	subfic 0,12,6
	srw 11,11,0
.Lpack:
	slwi 12,12,13
	rlwimi 12,11,2,19,29
	b .Lstore
.Lzero:
	li 12,0
	b .Lstore
.Lclear:
	mr 12,7
.Lstore:
	sthu 12,2(3)
	addis 8,8,1
	bdnz .Lbucket
	clrlwi 8,8,16
	addi 8,8,256
	cmplwi 8,65535
	ble .Lzgroup
	blr
	.size ag_depth_lut,.-ag_depth_lut

	/* Convert 4x4 GX tiles back to linear N64 depth. The source is 32-byte
	 * aligned. Halfword stores also support unaligned destination cache lines.
	 * r3 destination, r4 tiles, r5 table, r6 width, r7 height. */
	.globl ag_depth_convert
	.type ag_depth_convert,@function
ag_depth_convert:
	srwi. 7,7,2
	beqlr
	srwi. 8,6,2
	beqlr
	slwi 6,6,1
	or 9,3,6
	clrlwi 9,9,27
	cmpwi 1,9,0              /* claim only complete, aligned cache lines */
	mulli 0,6,-3
	li 9,8
	add 0,0,9                /* from fourth output row to next tile */
	.macro convert_tile
	addi 9,4,128
	dcbt 0,9
	.irp row,0,1,2,3
	.if \row
	add 3,3,6
	.endif
	lwz 9,8*\row(4)
	lwz 10,8*\row+4(4)
	rlwinm 11,9,17,15,30
	rlwinm 12,10,17,15,30
	rlwinm 9,9,1,15,30
	rlwinm 10,10,1,15,30
	lhzx 11,5,11
	lhzx 12,5,12
	lhzx 9,5,9
	lhzx 10,5,10
	sth 11,0(3)
	sth 12,4(3)
	sth 9,2(3)
	sth 10,6(3)
	.endr
	addi 4,4,32
	add 3,3,0
	.endm

	bne 1,.Lband
	srwi 8,8,2
.Laligned_band:
	mtctr 8
.Lcache_line:
	add 9,3,6
	add 10,9,6
	add 11,10,6
	dcbz 0,3
	dcbz 0,9
	dcbz 0,10
	dcbz 0,11
	.rept 4
	convert_tile
	.endr
	bdnz .Lcache_line
	mulli 9,6,3
	add 3,3,9
	addic. 7,7,-1
	bne .Laligned_band
	blr

.Lband:
	mtctr 8
.Ltile:
	convert_tile
	bdnz .Ltile
	slwi 9,6,2
	slwi 10,8,3
	subf 9,10,9
	add 3,3,9
	addic. 7,7,-1
	bne .Lband
	blr
	.size ag_depth_convert,.-ag_depth_convert

	/* r3 destination, r4 pixel count, r5 clear word */
	.globl ag_depth_fill
	.type ag_depth_fill,@function
ag_depth_fill:
	cmpwi 4,0
	beqlr
	andi. 6,3,2
	beq .Lbulk
	sth 5,0(3)
	addi 3,3,2
	addi 4,4,-1
.Lbulk:
	srwi. 6,4,4
	beq .Ltail
	rlwimi 5,5,16,0,15
	mtctr 6
.Lfill:
	.irp off,0,4,8,12,16,20,24,28
	stw 5,\off(3)
	.endr
	addi 3,3,32
	bdnz .Lfill
.Ltail:
	andi. 4,4,15
	beqlr
	mtctr 4
	addi 3,3,-2
.Lhalf:
	sthu 5,2(3)
	bdnz .Lhalf
	blr
	.size ag_depth_fill,.-ag_depth_fill
#endif
