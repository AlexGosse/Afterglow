/* WiiFlow animated loading dots. r3 GX FIFO, r4 step, r5 widescreen,
 * f1 dot opacity, f2 global fade. Preserve both byte truncations. */
.section .rodata
.balign 8
.Lbias:
    .double 4503599627370496.0
.Ldots:
    /* x, y, widescreen x, packed RGB */
    .float 316,220,317
    .long 0xffc87000
    .float 328,224,326
    .long 0xff965c00
    .float 332,236,329
    .long 0xf5686800
    .float 328,248,326
    .long 0xd6488200
    .float 316,252,317
    .long 0x964ebe00
    .float 304,248,308
    .long 0xd6488200
    .float 300,236,305
    .long 0xf5686800
    .float 304,224,308
    .long 0xff965c00
.Llight:
    /* 255 * (256 - 30*i) / 256 */
    .float 255,225.1171875,195.234375,165.3515625
    .float 135.46875,105.5859375,75.703125,45.8203125
    .float 8,6
.text
.balign 4
.macro dotvertex x,y,u,v
    stfs \x,0(3)
    stfs \y,0(3)
    stw 0,0(3)
    stw 9,0(3)
    stw \u,0(3)
    stw \v,0(3)
.endm
.globl ag_game_dots
.type ag_game_dots,@function
ag_game_dots:
    stwu 1,-32(1)
    lis 6,.Ldots@ha
    addi 6,6,.Ldots@l
    addi 7,6,128
    lfd 0,-8(6)
    lis 8,0x4330
    stw 8,8(1)
    lfs 3,32(7)
    fmr 4,3
    li 8,0
    cmpwi 5,0
    beq .Ldraw
    li 8,8
    lfs 4,36(7)
.Ldraw:
    li 0,8
    mtctr 0
    li 0,0
    lis 10,0x3f80
.Lnext:
    rlwinm 11,4,2,27,29
    lfsx 5,7,11
    fmuls 5,5,1
    lfsx 6,6,8
    lfs 7,4(6)
    fctiwz 5,5
    fadds 8,6,4
    fadds 9,7,3
    stfd 5,16(1)
    lwz 11,20(1)
    stw 11,12(1)
    lfd 5,8(1)
    fsub 5,5,0
    fmuls 5,5,2
    lwz 9,12(6)
    fctiwz 5,5
    addi 4,4,-1
    addi 6,6,16
    stfd 5,16(1)
    lwz 11,20(1)
    rlwimi 9,11,0,24,31
    dotvertex 6,7,0,0
    dotvertex 8,7,10,0
    dotvertex 8,9,10,10
    dotvertex 6,9,0,10
    bdnz .Lnext
    addi 1,1,32
    blr
.size ag_game_dots,.-ag_game_dots
