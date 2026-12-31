/* WiiFlow uses larger Item records than the launcher. The caller supplies
 * the stride and field addresses so SDK header sizes do not enter the ABI. */
.text
.balign 4
.globl ag_game_layout
.type ag_game_layout,@function
ag_game_layout:
    /* r3 x, r4 system, r5 stride, r6 count, r7 columns, r8 headings,
     * r9 system flags. f1 starting y, f2 left, f3 dx, f4 dy, f5 heading. */
    cmpwi 6,0
    beqlr
    mtctr 6
    li 10,-1
    li 11,-1
    li 12,0
    li 6,1
.Litem:
    lbz 0,0(4)
    stbx 6,9,0
    cmpwi 8,0
    beq .Lcol
    cmpw 0,11
    beq .Lcol
    fadds 1,1,5
    mr 11,0
    b .Lrow
.Lcol:
    cmpwi 12,0
    bne .Lplace
.Lrow:
    cmpwi 10,0
    blt .Lfirst
    fadds 1,1,4
.Lfirst:
    addi 10,10,1
    fmr 6,2
    mr 12,7
.Lplace:
    stfs 6,0(3)
    stfs 1,4(3)
    stw 10,12(3)
    addi 12,12,-1
    fadds 6,6,3
    add 3,3,5
    add 4,4,5
    bdnz .Litem
    blr
.size ag_game_layout,.-ag_game_layout

.globl ag_game_row
.type ag_game_row,@function
ag_game_row:
    /* r3 first x, r4 count, r5 selection, r6 direction, r7 stride.
     * Every row starts at the same x and has equally spaced columns.
     * Scan from the near edge until we hit that column or the row ends. */
    mullw 8,5,7
    add 8,3,8
    mr 3,5
    lwz 9,12(8)
    lfs 1,0(8)
    add 9,9,6
    cmpwi 9,0
    bltlr
    mullw 7,6,7
.Lstep:
    add 5,5,6
    add 8,8,7
    cmplw 5,4
    bgelr
    lwz 10,12(8)
    cmpw 10,9
    bne .Lstep
.Lcandidate:
    lfs 2,0(8)
    mr 3,5
    fcmpu 0,2,1
    beqlr
    /* Moving up from a wider row may start left of the chosen column. */
    bgt .Lmore
    cmpwi 6,0
    bltlr
.Lmore:
    add 5,5,6
    add 8,8,7
    cmplw 5,4
    bgelr
    lwz 10,12(8)
    cmpw 10,9
    beq .Lcandidate
    blr
.size ag_game_row,.-ag_game_row

.globl ag_game_point
.type ag_game_point,@function
ag_game_point:
    /* r3 first x, r4 count, r5 stride, r6 previous selection.
     * f1/f2 pointer, f3 scroll, f4 top, f5/f6 cover dimensions.
     * Lower bound on the bottom edge, in the same FP order as C++.
     * Rows never overlap. Test at most one row of x positions. */
    mr 7,3
    mr 3,6
    li 8,0
    mr 9,4
.Llower:
    cmplw 8,9
    bge .Lcheck
    add 10,8,9
    srwi 10,10,1
    mullw 11,10,5
    add 11,7,11
    lfs 7,4(11)
    fsubs 7,7,3
    fadds 7,7,4
    fadds 7,7,6
    fcmpu 0,2,7
    blt .Lleft
    addi 8,10,1
    b .Llower
.Lleft:
    mr 9,10
    b .Llower
.Lcheck:
    cmplw 8,4
    bgelr
    mullw 11,8,5
    add 11,7,11
    lfs 7,4(11)
    fsubs 7,7,3
    fadds 7,7,4
    fcmpu 0,2,7
    bltlr
    lwz 9,12(11)
.Lx:
    lfs 8,0(11)
    fcmpu 0,1,8
    bltlr
    fadds 8,8,5
    fcmpu 0,1,8
    blt .Lhit
    addi 8,8,1
    add 11,11,5
    cmplw 8,4
    bgelr
    lwz 10,12(11)
    cmpw 10,9
    beq .Lx
    blr
.Lhit:
    mr 3,8
    blr
.size ag_game_point,.-ag_game_point

.section .rodata
.balign 4
.Lease:
    .float 0,1,0.002,0.3
.text
.balign 4
.globl ag_game_animate
.type ag_game_animate,@function
ag_game_animate:
    /* r3 first pop, r4 stride, r5 selected index, r6 active indices,
     * r7 active count. Decay previous selections in place and compact.
     * The caller reserves one extra slot for the selected item. */
    lis 8,.Lease@ha
    addi 8,8,.Lease@l
    lfs 0,0(8)
    lfs 1,4(8)
    lfs 2,8(8)
    lfs 3,12(8)
    mr 9,6
    mr 10,6
    cmpwi 7,0
    beq .Lselect
    mtctr 7
.Lfade:
    lwz 8,0(9)
    addi 9,9,4
    cmpw 8,5
    beq .Lskip
    mullw 11,8,4
    lfsx 4,3,11
    fcmpu 0,4,2
    blt .Lsettled
    fsubs 5,0,4
    fmadds 4,5,3,4
    stw 8,0(10)
    addi 10,10,4
    stfsx 4,3,11
    b .Lskip
.Lsettled:
    stfsx 0,3,11
.Lskip:
    bdnz .Lfade
.Lselect:
    mullw 11,5,4
    lfsx 4,3,11
    fsubs 5,1,4
    stw 5,0(10)
    fcmpu 0,5,2
    blt .Lfull
    fmadds 1,5,3,4
.Lfull:
    stfsx 1,3,11
    subf 3,6,10
    srwi 3,3,2
    addi 3,3,1
    blr
.size ag_game_animate,.-ag_game_animate

.globl ag_game_first
.type ag_game_first,@function
ag_game_first:
    /* First cover satisfying offset + y + height > clip. Section
     * headings have a stricter lower edge and cannot precede it. */
    mr 6,3
    li 3,0
.Lfind:
    cmplw 3,4
    bgelr
    add 7,3,4
    srwi 7,7,1
    mullw 8,7,5
    lfsx 4,6,8
    fadds 4,1,4
    fadds 4,4,2
    fcmpu 0,4,3
    bgt .Lbefore
    addi 3,7,1
    b .Lfind
.Lbefore:
    mr 4,7
    b .Lfind
.size ag_game_first,.-ag_game_first
