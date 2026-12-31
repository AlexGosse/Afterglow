/* Based on Mupen64Plus RSP HLE musyx.c, Bobby Smiles (2013).
 * GPL-2.0-or-later. Broadway big-endian, four 192-sample channel planes. */
#ifndef AFTERGLOW_PORTABLE
	.text
	.macro entry name
	.globl ag_musyx_\name
	.type ag_musyx_\name,@function
ag_musyx_\name:
	.endm
	.macro done name
	blr
	.size ag_musyx_\name,.-ag_musyx_\name
	.endm
	.macro clamp reg,tmp
	extsh \tmp,\reg
	cmpw \tmp,\reg
	beq 1f
	srawi \reg,\reg,31
	xori \reg,\reg,32767
1:
	.endm

	/* r3 planes, r4 current sample, r5 end, r6 restart, r7 pitch,
	 * r8 pitch step, r9 envelopes, r10 steps, stack argument last[4]. */
	entry voice
	stwu 1,-80(1)
	stmw 14,8(1)
	lis 14,RESAMPLE_LUT@ha
	addi 14,14,RESAMPLE_LUT@l
	subf 6,5,6
	li 11,192
	mtctr 11
	.irp c,0,1,2,3
	lwz 24+\c,4*\c(9)
	lwz 28+\c,4*\c(10)
	.endr
.Lvoice:
	rlwinm 9,7,17,15,30
	rlwinm 10,7,25,23,28
	add 4,4,9
	add 10,14,10
	cmplw 4,5
	clrlwi 7,7,16
	add 7,7,8
	blt .Lsample
	add 4,4,6
.Lsample:
	.irp c,0,1,2,3
	lha 15+\c,2*\c(10)
	lha 19+\c,2*\c(4)
	.endr
	.irp c,0,1,2,3
	mullw 15+\c,15+\c,19+\c
	.endr
	/* The first two LUT weights have combined magnitude <= 29414.
	 * Their individually shifted products cannot saturate. */
	srawi 15,15,15
	srawi 16,16,15
	srawi 17,17,15
	srawi 18,18,15
	add 15,15,16
	add 15,15,17
	clamp 15,9
	add 15,15,18
	clamp 15,9

	.irp c,0,1,2,3
	srawi 19+\c,24+\c,16
	.endr
	.irp c,0,1,2,3
	mullw 19+\c,15,19+\c
	add 24+\c,24+\c,28+\c
	.endr
	.irp c,0,1,2,3
	lha 15+\c,384*\c(3)
	srawi 19+\c,19+\c,15
	.endr
	.irp c,0,1,2,3
	add 15+\c,15+\c,19+\c
	clamp 15+\c,9
	sth 15+\c,384*\c(3)
	.endr
	addi 3,3,2
	bdnz .Lvoice

	/* Only the final sample is written back. Mix with the unbounded
	 * product first, as -32768 times -32768 can yield +32768. */
	lwz 10,88(1)
	.irp c,0,1,2,3
	clamp 19+\c,9
	sth 19+\c,2*\c(10)
	.endr
	lmw 14,8(1)
	addi 1,1,80
	done voice

	entry init1
	lwz 4,1544(3)
	lwz 5,1548(3)
	clamp 4,6
	clamp 5,6
	li 6,0
	li 7,48
	mtctr 7
.Linit1:
	.irp i,0,2,4,6
	lha 8,768+\i(3)
	sth 5,1152+\i(3)
	add 8,8,4
	sth 6,768+\i(3)
	neg 9,8
	clamp 8,10
	clamp 9,10
	sth 8,\i(3)
	sth 9,384+\i(3)
	.endr
	addi 3,3,8
	bdnz .Linit1
	done init1

	entry init2
	.irp c,0,1,2,3
	lwz 4+\c,1536+4*\c(3)
	clamp 4+\c,8
	rlwimi 4+\c,4+\c,16,0,15
	.endr
	li 8,24
	mtctr 8
.Linit2:
	.irp c,0,1,2,3
	.irp i,0,4,8,12
	stw 4+\c,384*\c+\i(3)
	.endr
	.endr
	addi 3,3,16
	bdnz .Linit2
	done init2

	.macro accumulate reg,offset,val
	lha \reg,\offset(3)
	add \reg,\reg,\val
	clamp \reg,12
	sth \reg,\offset(3)
	.endm

	.macro main version
	entry main\version
	.if \version==2
	lhz 6,0(5)
	lhz 7,2(5)
	.endif
	li 8,96
	mtctr 8
.Lmain\version:
	.irp i,0,2
	lha 9,\i(4)
	.if \version==2
	mullw 10,9,7
	mullw 9,9,6
	srawi 10,10,16
	srawi 9,9,16
	accumulate 11,768+\i,10
	.endif
	accumulate 11,\i,9
	accumulate 11,384+\i,9
	.endr
	addi 3,3,4
	addi 4,4,4
	bdnz .Lmain\version
	done main\version
	.endm
	main 1
	main 2

	entry tap
	li 6,48
	mtctr 6
.Ltap:
	.irp i,0,2,4,6
	lha 9,\i(4)
	mullw 9,9,5
	addi 9,9,0x4000
	srawi 9,9,15
	accumulate 10,\i,9
	.endr
	addi 3,3,8
	addi 4,4,8
	bdnz .Ltap
	done tap

	entry fir
	li 7,192
	mtctr 7
	.irp c,0,1,2,3
	lha 7+\c,2*\c(6)
	mullw 7+\c,7+\c,5
	srawi 7+\c,7+\c,15
	.endr
.Lfir:
	lha 5,0(4)
	lha 6,2(4)
	lha 11,4(4)
	lha 12,6(4)
	mullw 5,5,7
	mullw 6,6,8
	mullw 11,11,9
	mullw 12,12,10
	add 5,5,6
	add 11,11,12
	add 5,5,11
	srawi 5,5,15
	accumulate 6,0,5
	addi 3,3,2
	addi 4,4,2
	bdnz .Lfir
	done fir

	entry stereo
	li 7,96
	mtctr 7
.Lstereo:
	.irp i,0,2
	lha 7,\i(4)
	lha 8,384+\i(4)
	add 7,7,5
	add 8,8,6
	clamp 7,9
	clamp 8,9
	sth 7,2*\i(3)
	sth 8,2*\i+2(3)
	.endr
	addi 3,3,8
	addi 4,4,4
	bdnz .Lstereo
	done stereo

	/* v2: seed L and R from the previous center bus while clearing the
	 * next bus. Saturate +32768 before truncating to a halfword. */
	entry route
	li 6,48
	li 7,0
	mtctr 6
.Lroute:
	.irp i,0,2,4,6
	lha 8,\i(5)
	sth 7,\i(4)
	neg 9,8
	sth 8,\i(3)
	clamp 9,10
	sth 9,384+\i(3)
	.endr
	addi 3,3,8
	addi 4,4,8
	addi 5,5,8
	bdnz .Lroute
	done route

	/* Accumulate three contiguous source planes with signed Q15 gain. */
	entry bus
	li 7,96
	mtctr 7
.Lbus:
	.irp i,0,2
	lha 7,\i(5)
	lha 8,384+\i(5)
	lha 9,768+\i(5)
	mullw 7,7,6
	mullw 8,8,6
	mullw 9,9,6
	addi 7,7,0x4000
	addi 8,8,0x4000
	addi 9,9,0x4000
	lha 10,\i(3)
	lha 11,384+\i(3)
	lha 12,\i(4)
	srawi 7,7,15
	srawi 8,8,15
	srawi 9,9,15
	add 7,7,10
	add 8,8,11
	add 9,9,12
	clamp 7,10
	clamp 8,11
	clamp 9,12
	sth 7,\i(3)
	sth 8,384+\i(3)
	sth 9,\i(4)
	.endr
	addi 3,3,4
	addi 4,4,4
	addi 5,5,4
	bdnz .Lbus
	done bus

	/* Combine two samples per pair of word loads, preserving BE order. */
	entry pack
	li 5,24
	mtctr 5
.Lpack:
	.irp i,0,4,8,12
	lwz 6,\i(4)
	lwz 7,384+\i(4)
	rlwinm 8,6,16,0,15
	rlwimi 6,7,16,16,31
	rlwimi 8,7,0,16,31
	stw 6,2*\i(3)
	stw 8,2*\i+4(3)
	.endr
	addi 3,3,32
	addi 4,4,16
	bdnz .Lpack
	done pack
#endif
