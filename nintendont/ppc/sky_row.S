/* GPLv2. Build one row of the sky gradient, carrying the previous row
 * forward as the upper half of the next strip. r3 strip, r4 palette,
 * r5 sine table, r6 nonzero when a previous row exists.
 * f1/f2 phases, f3 row index, f4 height, f5 swell, f6 light, f7 sine scale.
 * Scene palettes stay below 194 after warming, with light in [0,1]. */
.section .rodata
.balign 4
.Lrowdata:
    .float 0.0,0.0625,-8.0,41.0,4.2,0.6,3.4,0.7,0.18,1.0,2.0,0.5
.text
.balign 4

/* Mirror Sky_Sin including its negative integral boundary rule.
 * f0 phase in, interpolated value out. Uses volatile r8..10, f10..12. */
.macro interpolate
    fmuls 0,0,7
    fctiwz 10,0
    fcmpu 0,0,14
    stfd 10,16(1)
    lwz 8,20(1)
    bge 1f
    addi 8,8,-1
1:  xoris 9,8,0x8000
    rlwinm 8,8,2,21,29
    stw 9,12(1)
    add 10,5,8
    lfs 11,0(10)
    lfs 12,4(10)
    lfd 10,8(1)
    fsubs 12,12,11
    fsubs 10,10,26
    fsubs 0,0,10
    fmadds 0,12,0,11
.endm

.globl ag_sky_row
.type ag_sky_row,@function
ag_sky_row:
    stwu 1,-176(1)
    .irp n,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28
    stfd \n,48+8*(\n-14)(1)
    .endr
    lis 7,.Lrowdata@ha
    addi 7,7,.Lrowdata@l
    .irp n,14,15,16,17,18,19,20,21,22,23,24,25
    lfs \n,4*(\n-14)(7)
    .endr
    lis 8,0x4330
    lis 9,0x8000
    stw 8,8(1)
    stw 9,12(1)
    lfd 26,8(1)
    lfs 27,0(4)
    lfs 0,4(4)
    lfs 28,8(4)
    fmuls 0,0,6
    fadds 0,0,25
    fctiwz 0,0
    stfd 0,24(1)
    lwz 7,28(1)
    slwi 7,7,16
    ori 7,7,255
    fmr 8,14
    fmr 9,16
    fcmpu 1,5,14
    cmpwi 7,6,0
    li 0,17
    mtctr 0
.Lrow:
    fmadds 0,8,18,1
    fmadds 0,3,19,0
    interpolate
    fmadds 13,0,22,23
    fsubs 10,24,13
    fmuls 13,27,13
    fmuls 10,28,10
    fmuls 13,13,6
    fmuls 10,10,6
    fadds 13,13,25
    fadds 10,10,25
    fctiwz 13,13
    fctiwz 10,10
    stfd 13,24(1)
    stfd 10,32(1)
    beq 7,.Lfirst
    lwz 8,12(3)
    lwz 9,16(3)
    lwz 10,20(3)
    stw 8,0(3)
    stw 9,4(3)
    stw 10,8(3)
.Lfirst:
    fmr 13,4
    beq 1,.Lflat
    fmsubs 0,8,20,2
    fmadds 0,3,21,0
    interpolate
    fmuls 13,5,0
    fadds 13,4,13
.Lflat:
    lwz 8,28(1)
    lwz 9,36(1)
    stfs 9,12(3)
    stfs 13,16(3)
    rlwimi 7,8,24,0,7
    rlwimi 7,9,8,16,23
    fadds 8,8,15
    fadds 9,9,17
    stw 7,20(3)
    addi 3,3,24
    bdnz .Lrow
    .irp n,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28
    lfd \n,48+8*(\n-14)(1)
    .endr
    addi 1,1,176
    blr
.size ag_sky_row,.-ag_sky_row
