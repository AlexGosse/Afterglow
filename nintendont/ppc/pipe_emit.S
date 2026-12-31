/* GPLv2. Sunset pipes, two corners per step. r3 strip, r4 FIFO, r5 widescreen.
 * The game draws exactly 13 pairs per strip. Alpha is always opaque.
 * f1 horizontal center, f2 aspect factor, f3 depth scale, f4 depth offset. */
.text
.balign 4
.macro emit wide,game=0
    .if \wide
    lfs 5,0(3)
    lfs 6,16(3)
    fsubs 5,5,1
    fsubs 6,6,1
    .else
    lwz 6,0(3)
    lwz 7,16(3)
    .endif
    lfs 7,8(3)
    lfs 8,24(3)
    lwz 8,4(3)
    lwz 9,20(3)
    .if \wide
    fmadds 5,5,2,1
    fmadds 6,6,2,1
    .endif
    fmadds 7,7,3,4
    fmadds 8,8,3,4
    .if \game
    fmuls 7,7,9
    fmuls 8,8,9
    .endif
    lwz 10,12(3)
    lwz 11,28(3)
    .if \wide
    stfs 5,0(4)
    .else
    stw 6,0(4)
    .endif
    ori 10,10,255
    stw 8,0(4)
    ori 11,11,255
    stfs 7,0(4)
    addi 3,3,32
    stw 10,0(4)
    .if \wide
    stfs 6,0(4)
    .else
    stw 7,0(4)
    .endif
    stw 9,0(4)
    stfs 8,0(4)
    stw 11,0(4)
.endm
.globl ag_pipe_emit
.type ag_pipe_emit,@function
ag_pipe_emit:
    li 0,13
    cmpwi 5,0
    mtctr 0
    bne .Lwide
.Lnormal:
    emit 0
    bdnz .Lnormal
    blr
.Lwide:
    emit 1
    bdnz .Lwide
    blr
.size ag_pipe_emit,.-ag_pipe_emit

/* WiiFlow uses a normalized depth followed by a separate depth range.
 * Keep both operations, and the horizontal transform even for 4:3. */
.globl ag_game_pipe_emit
.type ag_game_pipe_emit,@function
ag_game_pipe_emit:
    fmr 9,5
    li 0,13
    mtctr 0
.Lgame:
    emit 1,1
    bdnz .Lgame
    blr
.size ag_game_pipe_emit,.-ag_game_pipe_emit
