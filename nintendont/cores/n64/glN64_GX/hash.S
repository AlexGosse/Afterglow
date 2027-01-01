/* The texture hash. The state is two words a and b, and each data word w
 * makes it b, a + w + (b turned left by 9) after swapping their names, so
 * four instructions do and none of them multiplies. The end is that of Bob
 * Jenkins' lookup3 (public domain). The hash only names textures in memory,
 * so its values may change. CRC.cpp has the reference.
 */
#ifndef AFTERGLOW_PORTABLE
	.text
	/* a r3, b r12, r9 data, r10 bytes */
	.macro take old,new,word
	rotlwi 0,\new,9
	add \old,\old,\word
	add \old,\old,0
	.endm
	.macro swap
	mr 0,3
	mr 3,12
	mr 12,0
	.endm
	.macro close x,y,turn
	rotlwi 0,\y,\turn
	xor \x,\x,\y
	subf \x,0,\x
	.endm
	.macro start
	lis 11,0xdeae
	subi 11,11,0x4111		/* 0xdeadbeef */
	add 3,3,11
	add 3,3,7
	add 12,3,8
	.endm

	/* r3 hash so far, r4 data, r5 bytes. Up to three bytes behind the data
	 * are read, but they do not matter. */
	.globl ag_hash
	.type ag_hash,@function
ag_hash:
	mr 7,5
	li 8,1
	mr 9,4
	start
	mr 10,7
	b .Lrow
	.size ag_hash,.-ag_hash

	/* r3 hash so far, r4 palette in TMEM, r5 entries, an even number. Each
	 * takes a doubleword, of which textures only use the first two bytes. */
	.globl ag_hash_palette
	.type ag_hash_palette,@function
ag_hash_palette:
	mr 7,5
	li 8,1
	subi 9,4,8
	srwi 10,5,1
	start
	mtctr 10
1:	lwzu 11,8(9)
	take 3,12,11
	lwzu 11,8(9)
	take 12,3,11
	bdnz 1b
	b .Lend
	.size ag_hash_palette,.-ag_hash_palette

	/* r3 hash so far, r4 TMEM, r5 first doubleword, r6 doublewords from
	 * one row to the next, r7 bytes of a row, r8 rows. TMEM has 512
	 * doublewords. A row stops at its end, and the next one may be back
	 * at its start. */
	.globl ag_hash_rows
	.type ag_hash_rows,@function
ag_hash_rows:
	cmpwi 8,0
	start
	beq .Lend
.Lnext:
	clrlwi 5,5,23
	subfic 10,5,512
	slwi 9,5,3
	slwi 10,10,3
	add 9,4,9
	cmplw 7,10
	add 5,5,6
	bge .Lrow
	mr 10,7
.Lrow:
	srwi. 0,10,3
	subi 9,9,8
	mtctr 0
	beq .Lrest
.Lpair:
	lwzu 11,8(9)
	take 3,12,11
	lwz 11,4(9)
	take 12,3,11
	bdnz .Lpair
.Lrest:
	andi. 0,10,7
	beq .Ldone
	andi. 0,10,4
	addi 9,9,8
	beq 1f
	lwz 11,0(9)
	addi 9,9,4
	take 3,12,11
	swap
1:	rlwinm. 0,10,3,27,28
	beq .Ldone
	lwz 11,0(9)
	subfic 0,0,32
	srw 11,11,0
	slw 11,11,0
	take 3,12,11
	swap
.Ldone:
	subic. 8,8,1
	bne .Lnext
.Lend:
	lis 6,0xdeae
	subi 6,6,0x4111
	/* a r3, b r12, c r6, which is the result */
	close 6,12,14
	close 3,6,11
	close 12,3,25
	close 6,12,16
	close 3,6,4
	close 12,3,14
	close 6,12,24
	mr 3,6
	blr
	.size ag_hash_rows,.-ag_hash_rows
#endif
