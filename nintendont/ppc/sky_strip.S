/* GPLv2. Emit the GX triangle strip directly from cached SkyCorners.
 * r3 corners, r4 count, r5 light (256 = original), r6 GX write pipe.
 * Position words are already big-endian float payloads. Each packed RGBA
 * write sends exactly the four bytes used by GX_Color4u8, in order. */
    .text
    .balign 4
    .globl ag_sky_emit
    .type ag_sky_emit,@function
ag_sky_emit:
    cmpwi 4,0
    blelr
    mtctr 4
    li 0,0
    cmplwi 5,256
    beq .Lplain
    bgt .Lbright
    lis 12,0xff
    ori 12,12,0xff
    /* Red and blue are separated by 16 bits. Products fit the two lanes. */
.Ltint:
    lwz 7,8(3)
    lwz 8,0(3)
    srwi 9,7,8
    rlwinm 10,7,16,24,31
    and 9,9,12
    mullw 10,10,5
    lwz 11,4(3)
    mullw 9,9,5
    stw 8,0(6)
    rlwimi 7,10,8,8,15
    stw 11,0(6)
    rlwimi 7,9,0,0,7
    stw 0,0(6)
    rlwimi 7,9,0,16,23
    addi 3,3,12
    stw 7,0(6)
    bdnz .Ltint
    blr
.Lplain:
    lwz 8,0(3)
    lwz 9,4(3)
    lwz 10,8(3)
    stw 8,0(6)
    stw 9,0(6)
    stw 0,0(6)
    addi 3,3,12
    stw 10,0(6)
    bdnz .Lplain
    blr
    /* Preserve the reference's unsigned truncation for larger factors. */
.Lbright:
    lwz 7,8(3)
    lwz 8,0(3)
    srwi 9,7,24
    rlwinm 10,7,16,24,31
    rlwinm 11,7,24,24,31
    mullw 9,9,5
    lwz 12,4(3)
    mullw 10,10,5
    stw 8,0(6)
    mullw 11,11,5
    stw 12,0(6)
    rlwimi 7,9,16,0,7
    stw 0,0(6)
    rlwimi 7,10,8,8,15
    rlwimi 7,11,0,16,23
    addi 3,3,12
    stw 7,0(6)
    bdnz .Lbright
    blr
    .size ag_sky_emit,.-ag_sky_emit

    /* Build a float-to-byte map for a preview. Multiplying each exact
     * integer by f1 separately preserves rounding at byte boundaries.
     * r3 map, f1 factor, f2 0.0, f3 1.0. */
    .globl ag_sky_map
    .type ag_sky_map,@function
ag_sky_map:
    stwu 1,-48(1)
    li 0,64
    mtctr 0
.Lmap:
    .irp idx,0,1,2,3
    fmuls 4+\idx,2,1
    fadds 2,2,3
    .endr
    .irp idx,0,1,2,3
    fctiwz 4+\idx,4+\idx
    .endr
    .irp idx,0,1,2,3
    stfd 4+\idx,8+8*\idx(1)
    .endr
    .irp idx,0,1,2,3
    lbz 4+\idx,15+8*\idx(1)
    stb 4+\idx,\idx(3)
    .endr
    addi 3,3,4
    bdnz .Lmap
    addi 1,1,48
    blr
    .size ag_sky_map,.-ag_sky_map

    /* r3 corners, r4 count, r5 map, r6 FIFO. */
    .globl ag_sky_preview
    .type ag_sky_preview,@function
ag_sky_preview:
    cmpwi 4,0
    blelr
    mtctr 4
    li 0,0
.Lpreview:
    lbz 7,8(3)
    lbz 8,9(3)
    lbz 9,10(3)
    lwz 10,0(3)
    lwz 11,4(3)
    lbz 12,11(3)
    lbzx 7,5,7
    lbzx 8,5,8
    lbzx 9,5,9
    stw 10,0(6)
    rlwimi 12,7,24,0,7
    stw 11,0(6)
    rlwimi 12,8,16,8,15
    stw 0,0(6)
    rlwimi 12,9,8,16,23
    addi 3,3,12
    stw 12,0(6)
    bdnz .Lpreview
    blr
    .size ag_sky_preview,.-ag_sky_preview

    /* Emit 21 center/rim pairs. r3 points at a clipped, colored center.
     * r4 points at cached cosine/sine pairs. f1,f2 are the raw center,
     * f3,f4 radii. Keep the original clipping after the fused transform. */
    .section .rodata
    .balign 4
.LskyBounds:
    .float -300.0,940.0,780.0
    .text
    .balign 4
    .globl ag_sky_glow
    .type ag_sky_glow,@function
ag_sky_glow:
    lis 5,.LskyBounds@ha
    addi 5,5,.LskyBounds@l
    lfs 5,0(5)
    lfs 6,4(5)
    lfs 7,8(5)
    lwz 6,0(3)
    lwz 7,4(3)
    lwz 8,8(3)
    clrrwi 9,8,8
    li 0,21
    mtctr 0
.Lglow:
    lfs 8,0(4)
    lfs 9,4(4)
    stw 6,0(3)
    stw 7,4(3)
    fmadds 8,3,8,1
    fmadds 9,4,9,2
    stw 8,8(3)
    stw 9,20(3)
    fcmpu 0,8,5
    fcmpu 1,9,5
    fcmpu 6,8,6
    fcmpu 7,9,7
    bge 0,1f
    fmr 8,5
1:  bge 1,2f
    fmr 9,5
2:  ble 6,3f
    fmr 8,6
3:  ble 7,4f
    fmr 9,7
4:  stfs 8,12(3)
    stfs 9,16(3)
    addi 4,4,8
    addi 3,3,24
    bdnz .Lglow
    blr
    .size ag_sky_glow,.-ag_sky_glow

    /* Cache the fixed sky parameters shared by stars, clouds and sparks.
     * r3 array of 360 floats. At 2^36 the double ULP is exactly 1/65536.
     * The two lanes advance by successive multiples of the same hash seed. */
    .globl ag_sky_parameters
    .type ag_sky_parameters,@function
ag_sky_parameters:
    stwu 1,-32(1)
    lis 4,0x9e37
    ori 4,4,0x79b1
    lis 5,0x85eb
    ori 5,5,0xca77
    lis 6,0x4230
    li 7,0
    stw 6,8(1)
    stw 6,16(1)
    stw 7,12(1)
    lfd 0,8(1)
    li 0,180
    mtctr 0
.Lparams:
    add 8,7,4
    srwi 9,7,15
    srwi 10,8,15
    xor 9,9,7
    xor 10,10,8
    mullw 9,9,5
    mullw 10,10,5
    add 7,8,4
    srwi 11,9,13
    srwi 12,10,13
    xor 9,9,11
    xor 10,10,12
    clrlwi 9,9,16
    clrlwi 10,10,16
    stw 9,12(1)
    stw 10,20(1)
    lfd 1,8(1)
    lfd 2,16(1)
    fsubs 1,1,0
    fsubs 2,2,0
    stfs 1,0(3)
    stfs 2,4(3)
    addi 3,3,8
    bdnz .Lparams
    addi 1,1,32
    blr
    .size ag_sky_parameters,.-ag_sky_parameters

    /* Extend the prepared top vertex into a diamond. Caller checks bounds.
     * r3 first vertex, f1 x, f2 y, f3 radius, f4 aspect. */
    .globl ag_sky_dot
    .type ag_sky_dot,@function
ag_sky_dot:
    fnmsubs 5,3,4,1
    fmadds 6,3,4,1
    fadds 7,2,3
    lwz 4,8(3)
    stfs 2,16(3)
    stfs 2,28(3)
    stfs 1,36(3)
    stfs 5,12(3)
    stfs 6,24(3)
    stfs 7,40(3)
    stw 4,20(3)
    stw 4,32(3)
    stw 4,44(3)
    blr
    .size ag_sky_dot,.-ag_sky_dot
