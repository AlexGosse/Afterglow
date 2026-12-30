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
