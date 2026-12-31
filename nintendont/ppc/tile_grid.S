/* GPLv2. Emit the nine textured quads of a gradient tile.
 * r3 write pipe, r4/r5 RGBA endpoints, r6/r7 axis offsets,
 * r8 UVs, f1/f2 origin. Cache the sixteen distinct corners.
 * Frame: 8..15 conversion, 16..47 XY, 48..63 normalized Y,
 * 64..127 colors in column-major order. */
    .section .rodata
    .balign 4
.Lscale: .float 128.0
    .text
    .balign 4
    .globl ag_tile_grid
    .type ag_tile_grid,@function
ag_tile_grid:
    stwu 1,-128(1)
    lis 9,.Lscale@ha
    lfs 3,.Lscale@l(9)
    lfs 4,12(6)
    lfs 5,12(7)
    .irp off,0,4,8,12
    lfs 6,\off(6)
    lfs 7,\off(7)
    fadds 8,6,1
    fadds 9,7,2
    fdivs 10,7,5
    stfs 8,16+\off(1)
    stfs 9,32+\off(1)
    stfs 10,48+\off(1)
    .endr
    /* For each pair of channels use a*256 + (b-a)*weight.
     * The sum fits in each 16-bit lane even at either endpoint. */
    lis 12,0xff
    ori 12,12,0xff
    srwi 9,4,8
    srwi 10,5,8
    and 9,9,12
    and 10,10,12
    and 4,4,12
    and 5,5,12
    subf 10,9,10
    subf 5,4,5
    slwi 9,9,8
    slwi 4,4,8
    li 11,4
    mtctr 11
    addi 7,1,64
.Lcolumn:
    lfs 6,0(6)
    fdivs 6,6,4
    .irp row,0,4,8,12
    lfs 7,48+\row(1)
    fadds 7,6,7
    fmuls 7,7,3
    fctiwz 7,7
    stfd 7,8(1)
    lwz 11,12(1)
    mullw 0,11,10
    mullw 11,11,5
    add 0,0,9
    add 11,11,4
    andc 0,0,12
    srwi 11,11,8
    and 11,11,12
    or 11,11,0
    stw 11,\row(7)
    .endr
    addi 6,6,4
    addi 7,7,16
    bdnz .Lcolumn

    .macro vertex x,y,u,v,c
    lwz 12,\c(7)
    stw \x,0(3)
    stw \y,0(3)
    stw 0,0(3)
    stw 12,0(3)
    stw \u,0(3)
    stw \v,0(3)
    .endm
    li 0,0
    li 4,3
    mtctr 4
    addi 7,1,64
.Lstrip:
    mfctr 6
    subfic 6,6,3
    slwi 6,6,2
    add 5,8,6
    add 6,1,6
    addi 6,6,16
    lwz 4,0(6)
    lwz 9,4(6)
    lwz 10,0(5)
    lwz 11,4(5)
    /* r6 and r5 are the moving X/UV pointers. Reload Y and V
     * at each row, retaining X and U for the entire column. */
    .irp row,0,4,8
    lwz 6,32+\row(1)
    lwz 5,\row(8)
    vertex 4,6,10,5,\row
    vertex 9,6,11,5,16+\row
    lwz 6,36+\row(1)
    lwz 5,4+\row(8)
    vertex 9,6,11,5,20+\row
    vertex 4,6,10,5,4+\row
    .endr
    addi 7,7,16
    bdnz .Lstrip
    addi 1,1,128
    blr
    .size ag_tile_grid,.-ag_tile_grid
