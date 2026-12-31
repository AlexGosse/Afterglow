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

/* Aurora, three passes over a shared strip. r3 buffer, r4..7 x/y/height/
 * intensity, r8 pass, r9/r10 packed low/high colors (alpha zero), f1 tilt.
 * The second pass retains the first vertex. The third moves the second
 * vertex into the first slot. All coordinates stay inside the sky bounds. */
.section .rodata
.balign 4
.Lcurtain:
    .float 14.0,0.35,255.0,0.5
.text
.balign 4
.globl ag_sky_curtain
.type ag_sky_curtain,@function
ag_sky_curtain:
    li 0,49
    mtctr 0
    cmpwi 8,2
    beq .Lupper
    stwu 1,-16(1)
    lis 11,.Lcurtain@ha
    addi 11,11,.Lcurtain@l
    lfs 2,0(11)
    lfs 3,4(11)
    lfs 4,8(11)
    lfs 5,12(11)
    cmpwi 8,0
    bne .Lmiddle
.Llower:
    lfs 6,0(7)
    lfs 7,0(5)
    lwz 11,0(4)
    fmuls 6,6,4
    fadds 8,7,2
    stw 11,0(3)
    stw 11,12(3)
    fadds 6,6,5
    stfs 7,4(3)
    stfs 8,16(3)
    fctiwz 6,6
    stw 9,20(3)
    addi 4,4,4
    addi 5,5,4
    stfd 6,8(1)
    addi 7,7,4
    lwz 12,12(1)
    or 12,12,9
    stw 12,8(3)
    addi 3,3,24
    bdnz .Llower
    addi 1,1,16
    blr
.Lmiddle:
    lfs 6,0(7)
    lfs 7,0(3)
    lfs 8,4(3)
    lfs 9,0(6)
    fmuls 6,6,5
    fmadds 7,1,3,7
    fnmsubs 8,9,3,8
    fmuls 6,6,4
    addi 6,6,4
    addi 7,7,4
    fadds 6,6,5
    stfs 7,12(3)
    stfs 8,16(3)
    fctiwz 6,6
    stfd 6,8(1)
    lwz 12,12(1)
    or 12,12,10
    stw 12,20(3)
    addi 3,3,24
    bdnz .Lmiddle
    addi 1,1,16
    blr
.Lupper:
    lfs 6,0(3)
    lfs 7,4(3)
    lfs 8,0(6)
    lwz 11,12(3)
    lwz 12,16(3)
    lwz 0,20(3)
    fadds 6,6,1
    fsubs 7,7,8
    stw 11,0(3)
    stw 12,4(3)
    stw 0,8(3)
    stfs 6,12(3)
    stfs 7,16(3)
    stw 10,20(3)
    addi 6,6,4
    addi 3,3,24
    bdnz .Lupper
    blr
.size ag_sky_curtain,.-ag_sky_curtain

/* Sunset reflections and clouds. Both have one RGB color per strip,
 * symmetric profiles, and a sine perturbation. r3 output, r4 RGB0,
 * r5 sine table; f1..3 center and half-width, f6 phase, f7 scale, f8 index. */
.section .rodata
.balign 4
.Lwave:
    .float 0.0,-1.0,0.25,1.0,4.0,255.0,0.5
.Lcloud:
    .float 0.0,0.0,6.0,1.0,5.0,255.0,0.5,3.0,0.30,-300.0,940.0
.text
.balign 4
.macro profile_start data,count
    stwu 1,-128(1)
    .irp n,14,15,16,17,18,19,20,21,22,23,24
    stfd \n,32+8*(\n-14)(1)
    .endr
    stfd 26,120(1)
    lis 7,\data@ha
    addi 7,7,\data@l
    .irp n,14,15,16,17,18,19,20
    lfs \n,4*(\n-14)(7)
    .endr
    lis 8,0x4330
    lis 9,0x8000
    stw 8,8(1)
    stw 9,12(1)
    lfd 26,8(1)
    li 0,\count
    mtctr 0
.endm
.macro profile_end
    .irp n,14,15,16,17,18,19,20,21,22,23,24
    lfd \n,32+8*(\n-14)(1)
    .endr
    lfd 26,120(1)
    addi 1,1,128
    blr
.endm
.macro alpha source
    fmuls 12,\source,19
    fadds 12,12,20
    fctiwz 12,12
    stfd 12,24(1)
    lwz 11,28(1)
    or 11,11,4
.endm

/* f4 half-height, f5 peak alpha. Reflections never cross the clip limits. */
.globl ag_sky_wave
.type ag_sky_wave,@function
ag_sky_wave:
    profile_start .Lwave,9
.Lreflection:
    fmadds 0,15,18,6
    fadds 0,0,8
    interpolate
    fnmsubs 9,15,15,17
    fmadds 10,15,3,1
    fadds 0,0,0
    fadds 0,2,0
    fmuls 11,5,9
    stfs 10,0(3)
    stfs 10,12(3)
    fnmsubs 13,4,9,0
    fmadds 10,4,9,0
    alpha 11
    stfs 13,4(3)
    stfs 10,16(3)
    fadds 15,15,16
    stw 11,8(3)
    stw 11,20(3)
    addi 3,3,24
    bdnz .Lreflection
    profile_end
.size ag_sky_wave,.-ag_sky_wave

/* f4 and f5 are the signed offsets of the two outer edges. Put both
 * strips in sky_c so the middle ridge and its alpha are calculated once. */
.globl ag_sky_cloud
.type ag_sky_cloud,@function
ag_sky_cloud:
    profile_start .Lcloud,13
    lfs 21,28(7)
    lfs 22,32(7)
    lfs 23,36(7)
    lfs 24,40(7)
.Lridge:
    fdivs 13,15,16
    fsubs 13,13,17
    fmadds 0,13,18,6
    fadds 0,0,8
    interpolate
    fmadds 10,13,3,1
    fnmsubs 9,13,13,17
    fmuls 0,0,21
    fcmpu 0,10,23
    fadds 0,2,0
    fmuls 11,22,9
    bge 1f
    fmr 10,23
1:  fcmpu 0,10,24
    ble 2f
    fmr 10,24
2:  stfs 10,0(3)
    stfs 10,12(3)
    stfs 10,312(3)
    stfs 10,324(3)
    fmadds 13,4,9,0
    fmadds 10,5,9,0
    alpha 11
    stfs 0,4(3)
    stfs 0,316(3)
    stfs 13,16(3)
    stfs 10,328(3)
    stw 11,8(3)
    stw 11,320(3)
    stw 4,20(3)
    stw 4,332(3)
    fadds 15,15,17
    addi 3,3,24
    bdnz .Lridge
    profile_end
.size ag_sky_cloud,.-ag_sky_cloud
