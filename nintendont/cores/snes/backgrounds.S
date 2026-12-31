/* GPL-2.0-or-later. SNES tiled backgrounds. r3 VRAM,
 * r4/r5 forward/reversed bit expansion, r6/r7 colour/mask pairs,
 * r8 priority bytes, r9 depth and r10 BgLine. Each entry spans
 * eight dots, so a large map tile supplies two successive entries.
 * Return bit 0/1 for any nonblank low/high priority pixels. */
	.text
	.balign 4
	.globl ag_snes_bg
	.type ag_snes_bg,@function
ag_snes_bg:
	stwu 1,-80(1)
	stmw 14,8(1)
	lwz 14,0(10)
	lwz 15,4(10)
	lwz 16,8(10)
	lwz 17,12(10)
	lwz 18,16(10)
	lwz 19,20(10)
	lwz 20,24(10)
	mr 24,10
	lwz 11,28(10)
	cmpwi 5,11,0
	li 21,0
	addi 8,8,-1
	li 0,33
	mtctr 0
	cmpwi 1,15,0
	cmpwi 9,2
	beq .Lstart2
	addi 27,4,4096
	cmpwi 9,4
	beq .Lstart4
	b .Lstart8

	/* Expand a pair of planes to two words of four pixels each.
	 * The first plane is the low byte of a big-endian VRAM word. */
	.macro planes pair
	rlwinm 9,\pair,3,21,28
	rlwinm 10,\pair,27,21,28
	lwzux 11,9,23
	lwzux 12,10,23
	lwz 9,4(9)
	lwz 10,4(10)
	slwi 12,12,1
	slwi 10,10,1
	or 25,11,12
	or 26,9,10
	.endm

	/* For 4/8 bpp, decode both planes at once. Pack each half of
	 * the row as (plane1 nibble << 4 | plane0 nibble) * 4. */
	.macro paired pair,bit
	rlwinm 9,\pair,30,26,29
	rlwinm 10,\pair,2,26,29
	rlwimi 9,\pair,26,22,25
	rlwimi 10,\pair,30,22,25
	.if \bit
	lwzx 11,27,9
	lwzx 12,27,10
	slwi 11,11,\bit
	slwi 12,12,\bit
	or 25,25,11
	or 26,26,12
	.else
	lwzx 25,27,9
	lwzx 26,27,10
	.endif
	.endm

	.macro render depth,shift
.Lstart\depth:
	bne 5,.Loffsets\depth
	bne 1,.Ldepth\depth
	/* Small tiles at constant scroll use a single scanline of each
	 * screen. Both 64-byte rows are aligned and fit entirely in VRAM.
	 * r24 caches the previous full map entry, including palette,
	 * priority and flips; r9/r10, r12 and r25/r26 retain the mask,
	 * priority and decoded pixels before horizontal reversal. */
	add 15,16,17
	clrlwi 15,15,16
	clrlwi 16,16,16
	add 15,15,3
	add 16,16,3
	/* The 33 entries cross exactly one 32-column boundary. Select
	 * the starting page once. r14 holds its last entry and r15
	 * points just before the first entry on the following page. */
	andi. 0,14,32
	rlwinm 9,14,1,26,30
	beq .Lfirst\depth
	mr 0,15
	mr 15,16
	mr 16,0
.Lfirst\depth:
	addi 14,16,62
	addi 15,15,-2
	add 16,16,9
	addi 16,16,-2
	li 24,-1
.Lfixed\depth:
	bne 1,.Ldepth\depth
	lhzu 22,2(16)
	cmpw 16,14
	bne .Ltest\depth
	mr 16,15
.Ltest\depth:
	cmpw 22,24
	bne .Lnew\depth
	/* Blank slots only update priority, never their old colour/mask. */
	cmpwi 12,2
	beq .Lstore\depth
	b .Lwrite\depth
.Lnew\depth:
	mr 24,22
	andi. 0,22,0x4000
	srwi 11,22,15
	rlwinm 12,22,\shift,22-\shift,31-\shift
	b .Lrow\depth
.Loffsets\depth:
	/* BG3 supplies a horizontal/vertical pair per entry. A missing
	 * override (FFFF) keeps the layer's own scroll on that axis. */
	li 22,33
.Loverride\depth:
	lwz 23,28(24)
	subfic 11,22,33
	slwi 12,11,2
	add 23,23,12
	lhz 9,0(23)
	lhz 10,2(23)
	cmplwi 6,9,65535
	cmplwi 7,10,65535
	lwz 14,0(24)
	lwz 18,16(24)
	beq 6,.LkeepX\depth
	srwi 14,9,3
.LkeepX\depth:
	add 14,14,11
	beq 7,.LkeepY\depth
	lwz 18,32(24)
	add 18,18,10
.LkeepY\depth:
	/* The map row can now vary per column. Vertical screen stride
	 * is 0, 2048 or 4096 bytes depending on the screen layout. */
	srw 9,18,15
	lwz 16,8(24)
	lwz 11,36(24)
	rlwinm 10,9,3,21,25
	andi. 0,9,256
	add 16,16,10
	beq .Ldepth\depth
	add 16,16,11
.Ldepth\depth:
	/* r16 is the start of the map row in bytes. Crossing column 31
	 * either wraps or selects the other 2 KiB screen. */
	srw 9,14,15
	slwi 10,9,6
	and 10,10,17
	rlwimi 10,9,1,26,30
	add 9,10,16
	clrlwi 9,9,16
	lhzx 22,3,9
	srwi 10,22,14
	srwi 11,22,15
	beq 1,.Lsingle\depth
	xor 9,10,14
	srwi 0,18,3
	xor 0,0,11
	rlwinm 9,9,0,31,31
	rlwimi 9,0,4,27,27
	add 12,22,9
	addi 14,14,1
.Lsmall\depth:
	andi. 0,10,1
	rlwinm 12,12,\shift,22-\shift,31-\shift
.Lrow\depth:
	neg 11,11
	xor 11,11,18
	rlwimi 12,11,1,28,30
	add 12,12,19
	clrlwi 12,12,16
	.if \depth == 2
	mr 23,4
	beq .Lnormal\depth
	mr 23,5
.Lnormal\depth:
	.else
	/* Preserve the horizontal flip test in CR6 until colour/mask stores. */
	crmove 26,2
	.endif
	/* Tile data is aligned to depth * 8 bytes. Each plane pair
	 * stays inside the same VRAM page even at the last tile. */
	add 12,3,12
	lhz 28,0(12)
	.if \depth == 2
	cmpwi 28,0
	.else
	lhz 29,16(12)
	.if \depth == 4
	or. 0,28,29
	.else
	lhz 30,32(12)
	lhz 31,48(12)
	or 0,28,29
	or 9,30,31
	or. 0,0,9
	.endif
	.endif
	beq .Lblank\depth
	.if \depth == 2
	planes 28
	.else
	paired 28,0
	paired 29,2
	.endif
	.if \depth == 8
	paired 30,4
	paired 31,6
	.else
	.if \depth == 2
	rlwinm 11,22,24,27,29
	or 11,11,20
	.else
	rlwinm 11,22,26,25,27
	.endif
	rlwimi 11,11,8,16,23
	rlwimi 11,11,16,0,15
	.endif
	/* Each bit in the folded plane pair means a nonzero pixel.
	 * Expand through the same forward/reversed bit table as the colour
	 * planes, then turn 00/01 bytes into 00/FF without cross-byte carries. */
	.if \depth == 2
	srwi 9,28,8
	or 9,9,28
	.else
	srwi 9,0,8
	or 9,9,0
	.endif
	rlwinm 12,9,3,21,28
	.if \depth == 2
	lwzux 9,12,23
	.else
	lwzux 9,12,4
	.endif
	lwz 10,4(12)
	rlwinm 12,22,19,31,31
	addi 0,12,1
	or 21,21,0
	mulli 9,9,255
	mulli 10,10,255
	.if \depth != 8
	and 28,9,11
	and 29,10,11
	or 25,25,28
	or 26,26,29
	.endif
.Lwrite\depth:
	.if \depth != 2
	beq 6,.Lforward\depth
	li 0,4
	stwbrx 10,0,7
	stwbrx 9,7,0
	stwbrx 26,0,6
	stwbrx 25,6,0
	b .Lstore\depth
.Lforward\depth:
	.endif
	stw 9,0(7)
	stw 10,4(7)
	stw 25,0(6)
	stw 26,4(6)
	b .Lstore\depth
.Lblank\depth:
	li 12,2
.Lstore\depth:
	stbu 12,1(8)
	addi 6,6,8
	addi 7,7,8
	bdnzt 22,.Lfixed\depth
	beq 5,.LendBg
	mfctr 22
	cmpwi 22,0
	bne .Loverride\depth
	b .LendBg
.Lsingle\depth:
	mr 12,22
	b .Lsmall\depth
	.endm

	render 2,4
	render 4,5
	render 8,6
.LendBg:
	mr 3,21
	lmw 14,8(1)
	addi 1,1,80
	blr
	.size ag_snes_bg,.-ag_snes_bg
