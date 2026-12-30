/* GPL-2.0-only. Broadway EABI. n64.c checks shared structure offsets. */
#ifndef AFTERGLOW_PORTABLE
	.section .bss
	.balign 8
.Lpads:
	.space 32
	.text
	.macro addr reg,symbol
	lis \reg,\symbol@ha
	addi \reg,\reg,\symbol@l
	.endm
	.macro word reg,symbol
	lis \reg,\symbol@ha
	lwz \reg,\symbol@l(\reg)
	.endm

	.globl ag_n64_pads
	.type ag_n64_pads,@function
ag_n64_pads:
	addr 4,.Lpads
	addr 5,Controls
	li 6,4
	mtctr 6
	li 6,0
	li 7,2
	li 8,1
.Lpad:
	lwz 9,0(3)
	lwz 10,4(3)
	lbz 11,6(3)
	stw 9,0(4)
	stw 10,4(4)
	or 11,11,8
	stw 6,4(5)
	stw 7,8(5)
	stw 11,0(5)
	li 8,0
	addi 3,3,8
	addi 4,4,8
	addi 5,5,12
	bdnz .Lpad
	blr
	.size ag_n64_pads,.-ag_n64_pads

	.globl getKeys
	.type getKeys,@function
getKeys:
	addr 5,.Lpads
	slwi 3,3,3
	lwzux 6,5,3
	lhz 7,4(5)         /* X,Y in low bytes. Reserved bits remain zero. */
	.macro button bit,dst
	rlwimi 7,6,31-\dst-\bit,\dst,\dst
	.endm
	button 0,0
	button 1,1
	button 13,2
	button 3,3
	button 4,4
	button 5,5
	button 6,6
	button 7,7
	button 10,10
	button 11,11
	button 14,12
	button 15,13
	rlwimi 7,6,31,14,14
	rlwimi 7,6,29,15,15
	stw 7,0(4)
	blr
	.size getKeys,.-getKeys

	.globl aiDacrateChanged
	.type aiDacrateChanged,@function
aiDacrateChanged:
	addr 4,ag_n64_audio
	lwz 4,48(4)
	lwz 4,0(4)
	lis 5,ag_n64_pal@ha
	lbz 5,ag_n64_pal@l(5)
	addic. 4,4,1
	beqlr
	cmpwi 5,0
	lis 6,48681812@h
	ori 6,6,48681812@l
	beq .Ldivide
	lis 6,49656530@h
	ori 6,6,49656530@l
.Ldivide:
	divwu 7,6,4
	cmplwi 7,4000
	bltlr
	lis 8,96000@h
	ori 8,8,96000@l
	cmplw 7,8
	bgtlr
	lis 8,ag_n64_rate@ha
	stw 7,ag_n64_rate@l(8)
	blr
	.size aiDacrateChanged,.-aiDacrateChanged

	.globl aiLenChanged
	.type aiLenChanged,@function
aiLenChanged:
	addr 6,ag_n64_audio
	lwz 4,32(6)
	lwz 5,36(6)
	word 7,ram_mask
	lwz 4,0(4)
	lwz 5,0(5)
	word 8,ram_size
	and 4,4,7
	clrrwi 4,4,3
	rlwinm 5,5,0,14,28
	subf 8,4,8
	cmplw 5,8
	ble .Lroom
	mr 5,8
.Lroom:
	addr 6,ag_n64_count
	lwz 7,0(6)
	srwi 5,5,2
	subfic 8,7,8192
	cmplw 5,8
	ble .Lcopy
	mr 5,8
.Lcopy:
	cmpwi 5,0
	beqlr
	add 8,7,5
	word 9,rdram
	addr 3,ag_n64_samples
	stw 8,0(6)
	slwi 7,7,2
	add 4,4,9
	add 3,3,7
	slwi 5,5,2
	b memcpy
	.size aiLenChanged,.-aiLenChanged

	.globl aiReadLength
	.type aiReadLength,@function
aiReadLength:
	li 3,0
	blr
	.size aiReadLength,.-aiReadLength
	.globl processAList,readController,controllerCommand
processAList:
readController:
controllerCommand:
	blr
#endif
