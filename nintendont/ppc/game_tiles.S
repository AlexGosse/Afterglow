/* WiiFlow seven-tile home page. r3 buttons, r4 selection, r5 pointer
 * valid, r6 pointer history, r7 in shelf, r8 inset rectangles, f1/f2 xy.
 * Low byte is selection, 0x100 activates, 0x200 is shelf movement. */
.text
.balign 4
.globl ag_game_tile
.type ag_game_tile,@function
ag_game_tile:
    mr 9,3
    mr 3,4
    cmpwi 5,0
    beq .Lstill
    lfs 3,0(6)
    lfs 4,4(6)
    stfs 1,0(6)
    stfs 2,4(6)
    fsubs 3,1,3
    fsubs 4,2,4
    fabs 3,3
    fabs 4,4
    lis 10,.Lthreshold@ha
    lfs 5,.Lthreshold@l(10)
    fcmpu 0,3,5
    fcmpu 1,4,5
    cror 1,1,5
    ble .Lstill
    cmpwi 7,0
    bne .LmoveShelf
    /* Only a moving pointer can override the pad or suppress activation. */
    li 10,0
    li 0,7
    mtctr 0
.Lhit:
    lfs 3,0(8)
    lfs 4,4(8)
    fcmpu 0,1,3
    fcmpu 1,1,4
    blt .Lnext
    bge 1,.Lnext
    lfs 3,8(8)
    lfs 4,12(8)
    fcmpu 0,2,3
    fcmpu 1,2,4
    blt .Lnext
    bge 1,.Lnext
    mr 3,10
    b .Lconfirm
.Lnext:
    addi 8,8,16
    addi 10,10,1
    bdnz .Lhit
    b .Lpad
.LmoveShelf:
    ori 3,3,0x200
    blr
.Lstill:
    cmpwi 7,0
    bnelr
.Lconfirm:
    andi. 0,9,0x410
    beq .Lpad
    li 7,0x100
.Lpad:
    andi. 0,9,15
    beq .Lreturn
    cmpwi 3,2
    bge .Lbottom
    andi. 0,9,2
    beq .Lhorizontal
    mulli 3,3,3
    addi 3,3,2
    b .Lhorizontal
.Lbottom:
    andi. 0,9,1
    beq .Lhorizontal
    addi 3,3,3
    srwi 3,3,3
.Lhorizontal:
    andi. 0,9,8
    beq .Lleft
    addi 3,3,1
    cmpwi 3,7
    bne .Lleft
    li 3,0
.Lleft:
    andi. 0,9,4
    beq .Lreturn
    addic. 3,3,-1
    bge .Lreturn
    li 3,6
.Lreturn:
    or 3,3,7
    blr
.size ag_game_tile,.-ag_game_tile

.section .rodata
.balign 4
.Lthreshold:
    .float 2,0,1,0.002,0.28,0.01

.text
.balign 4
.globl ag_game_highlights
.type ag_game_highlights,@function
ag_game_highlights:
    /* r3 seven alphas, r4 tile, r5 active mask. The current tile is
     * always visible. Others can keep fading below the draw threshold. */
    li 6,1
    slw 6,6,4
    lwz 7,0(5)
    slwi 4,4,2
    andc. 7,7,6
    bne .Lupdate
    lwzx 8,3,4
    lis 9,0x3f80
    cmpw 8,9
    beq .Lstable
.Lupdate:
    lis 8,.Lthreshold@ha
    addi 8,8,.Lthreshold@l
    lfs 1,8(8)
    lfs 2,12(8)
    lfs 3,16(8)
    lfsx 5,3,4
    fsubs 6,1,5
    fcmpu 0,6,2
    blt .Lfull
    fmadds 1,6,3,5
.Lfull:
    stfsx 1,3,4
    mr 9,6
    cmpwi 7,0
    beq .Lsave
    lfs 0,4(8)
    lfs 4,20(8)
.Lfade:
    cntlzw 10,7
    subfic 10,10,31
    li 11,1
    slw 11,11,10
    slwi 10,10,2
    lfsx 5,3,10
    fcmpu 0,5,2
    blt .Lclear
    or 9,9,11
    fnmsubs 5,5,3,5
    fcmpu 0,5,4
    stfsx 5,3,10
    ble .Lskip
    or 6,6,11
    b .Lskip
.Lclear:
    stfsx 0,3,10
.Lskip:
    andc. 7,7,11
    bne .Lfade
.Lsave:
    stw 9,0(5)
.Lstable:
    mr 3,6
    blr
.size ag_game_highlights,.-ag_game_highlights
