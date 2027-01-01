/* Arithmetic for translated code that the Wii has no instructions for.
 * GPL-2.0-or-later. */
	.text
	/* DDIV and DDIVU: r3:r4 / r5:r6 with the rest to 0(r7), as the library
	 * does it. Division by zero leaves what the N64's processor leaves: all
	 * ones and the dividend. */
	.globl ag_divide
	.type ag_divide,@function
ag_divide:
	or. 0,5,6
	beq 1f
	b __udivmoddi4
1:	stw 3,0(7)
	stw 4,4(7)
	li 3,-1
	li 4,-1
	blr
	.size ag_divide,.-ag_divide

/* SQRT.S: f0 becomes the root of f0. Changes r30, cr1 and nothing else, so the guest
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
