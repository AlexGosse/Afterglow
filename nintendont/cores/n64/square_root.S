/* SQRT.S for translated code. GPL-2.0-or-later.
 * f0 becomes the root of f0. Changes r30, cr1 and nothing else, so the guest
 * registers stay where they are. The Wii has no instruction for roots: two
 * steps on an estimate with 12 good bits leave 46, and the last step adds the
 * rounding error of the square. A root of a single is never so close to the
 * middle between two singles that what is left could round it the wrong way. */
	.section .rodata
	.balign 4
.Lhalf:
	.long 0x3f000000
	.text
	.globl ag_sqrtf
	.type ag_sqrtf,@function
ag_sqrtf:
	stwu 1,-48(1)
	lis 30,.Lhalf@ha
	stfd 1,8(1)
	stfd 2,16(1)
	lfs 1,.Lhalf@l(30)
	stfd 3,24(1)
	frsqrte 3,0			/* estimate of 1/root */
	fsub 2,1,1
	stfd 4,32(1)
	fcmpu 1,0,2
	bng 1,.Lspecial
	fcmpu 1,3,2
	bng 1,.Ldone			/* infinity */
	fmul 4,0,3			/* root */
	fmul 3,3,1			/* 1/(2 root) */
	fnmsub 2,4,3,1
	fmadd 4,4,2,4
	fmadd 3,3,2,3
	fnmsub 2,4,3,1
	fmadd 4,4,2,4
	fmadd 3,3,2,3
	fnmsub 2,4,4,0
	fmadd 0,2,3,4
	frsp 0,0
.Ldone:
	lfd 1,8(1)
	lfd 2,16(1)
	lfd 3,24(1)
	lfd 4,32(1)
	addi 1,1,48
	blr
.Lspecial:				/* zeros stay as they are */
	beq 1,.Ldone
	fsub 3,0,0			/* 0/0 for anything negative, and not a number */
	fdiv 0,3,3
	b .Ldone
	.size ag_sqrtf,.-ag_sqrtf
