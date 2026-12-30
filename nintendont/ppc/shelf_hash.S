/* GPL-2.0-or-later. Non-cryptographic FNV-1a cache identifiers shared
 * with WiiFlow. Folder and cover strings are raw bytes, while FatFs
 * entries use UTF-8 with ASCII a-z folded to uppercase. */
	.text
	.balign 4
	.macro prime
	lis 12,0x0100
	ori 12,12,0x0193
	.endm
	.macro feed reg
	xor 3,3,\reg
	mullw 3,3,12
	.endm

	.globl ag_fix_cover_hash
	.type ag_fix_cover_hash,@function
ag_fix_cover_hash:
	mr 4,3
	lis 3,0x811c
	ori 3,3,0x9dc5
	.size ag_fix_cover_hash,.-ag_fix_cover_hash
	.globl ag_shelf_bytes
	.type ag_shelf_bytes,@function
ag_shelf_bytes:
	prime
	addi 4,4,-1
.Lbytes:
	lbzu 5,1(4)
	cmpwi 5,0
	beqlr
	feed 5
	b .Lbytes
	.size ag_shelf_bytes,.-ag_shelf_bytes

	.globl ag_shelf_sum
	.type ag_shelf_sum,@function
ag_shelf_sum:
	/* Append the four bytes of the order-independent directory sum,
	 * including zero bytes, most significant first. */
	prime
	srwi 5,4,24
	rlwinm 6,4,16,24,31
	rlwinm 7,4,24,24,31
	clrlwi 8,4,24
	feed 5
	feed 6
	feed 7
	feed 8
	blr
	.size ag_shelf_sum,.-ag_shelf_sum

	.globl ag_shelf_name
	.type ag_shelf_name,@function
ag_shelf_name:
	prime
	addi 4,3,-2
	lis 3,0x811c
	ori 3,3,0x9dc5
.Lunit:
	lhzu 5,2(4)
	cmpwi 5,0
	beqlr
	cmplwi 5,128
	bge .Lmulti
	addi 6,5,-97
	cmplwi 6,25
	bgt .Lascii
	addi 5,5,-32
.Lascii:
	feed 5
	b .Lunit
.Lmulti:
	cmplwi 5,0x800
	bge .Lwide
	srwi 6,5,6
	ori 6,6,0xc0
	feed 6
	b .Llast
.Lwide:
	srwi 6,5,10
	cmpwi 6,54
	bne .Lthree
	lhz 7,2(4)
	srwi 6,7,10
	cmpwi 6,55
	bne .Lthree
	addi 4,4,2
	rlwinm 5,5,10,12,21
	rlwimi 5,7,0,22,31
	addis 5,5,1
	srwi 6,5,18
	ori 6,6,0xf0
	feed 6
	rlwinm 6,5,20,26,31
	ori 6,6,0x80
	b .Lmiddle
.Lthree:
	srwi 6,5,12
	ori 6,6,0xe0
.Lmiddle:
	feed 6
	rlwinm 6,5,26,26,31
	ori 6,6,0x80
	feed 6
.Llast:
	clrlwi 6,5,26
	ori 6,6,0x80
	feed 6
	b .Lunit
	.size ag_shelf_name,.-ag_shelf_name
