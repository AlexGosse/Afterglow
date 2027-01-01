/* The texture hash: Bob Jenkins' lookup3 (public domain), which needs
 * no multiply. r3 hash so far, r4 data, r5 bytes. Broadway multiplies one
 * number at a time in up to five cycles, and the xxHash used before took two
 * of those for each word. The hash only names textures in memory, so its values
 * may change. Hash_Calculate() in CRC.cpp is the reference.
 */
#ifndef AFTERGLOW_PORTABLE
	.text
	/* a r6, b r7, c r3 */
	.macro step x,y,z,turn
	subf \x,\z,\x
	rotlwi 0,\z,\turn
	add \z,\z,\y
	xor \x,\x,0
	.endm
	.macro close x,y,turn
	rotlwi 0,\y,\turn
	xor \x,\x,\y
	subf \x,0,\x
	.endm

	/* The last one to three bytes of an incomplete word. */
	.macro part x,off
	cmplwi 5,0
	beq .Lclose
	lbz 9,\off(4)
	cmplwi 5,2
	slwi 9,9,24
	blt .Ladd\@
	lbz 10,\off+1(4)
	rlwimi 9,10,16,8,15
	beq .Ladd\@
	lbz 11,\off+2(4)
	rlwimi 9,11,8,16,23
.Ladd\@:
	add \x,\x,9
	b .Lclose
	.endm

	.globl ag_hash
	.type ag_hash,@function
ag_hash:
	lis 6,0xdeae
	add 3,3,5
	subi 6,6,0x4111		/* 0xdeadbeef */
	cmpwi 5,0
	cmplwi 1,5,12
	add 3,3,6
	beqlr
	mr 6,3
	mr 7,3
	ble 1,.Llast
.Lblock:
	lwz 9,0(4)
	lwz 10,4(4)
	lwz 11,8(4)
	add 6,6,9
	add 3,3,11
	add 7,7,10
	step 6,7,3,4
	subi 5,5,12
	step 7,3,6,6
	addi 4,4,12
	step 3,6,7,8
	cmplwi 1,5,12
	step 6,7,3,16
	step 7,3,6,19
	step 3,6,7,4
	bgt 1,.Lblock
.Llast:
	/* 1 to 12 bytes are left, and nothing past them may be read. */
	cmplwi 5,4
	blt .Lpart1
	lwz 9,0(4)
	subi 5,5,4
	cmplwi 5,4
	add 6,6,9
	blt .Lpart2
	lwz 10,4(4)
	subi 5,5,4
	cmplwi 5,4
	add 7,7,10
	blt .Lpart3
	lwz 11,8(4)
	add 3,3,11
.Lclose:
	close 3,7,14
	close 6,3,11
	close 7,6,25
	close 3,7,16
	close 6,3,4
	close 7,6,14
	close 3,7,24
	blr
.Lpart1:
	part 6,0
.Lpart2:
	part 7,4
.Lpart3:
	part 3,8
	.size ag_hash,.-ag_hash
#endif
