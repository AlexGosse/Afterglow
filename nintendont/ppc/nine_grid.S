/* GPLv2. Nine-slice menu art and focus rings. r3 FIFO, r4 color,
 * r5 skip center, r6/r7 local positions, r8/r9 texture coordinates,
 * r10 widescreen correction, f1/f2 screen origin. Preserve C rounding: right = left + (p1-p0). */
.section .rodata
.balign 4
.Lwide:
    .float 320.0,0.75
.text
.balign 4
.macro vertex x,y,u,v
    stfs \x,0(3)
    stfs \y,0(3)
    stw 0,0(3)
    stw 4,0(3)
    stw \u,0(3)
    stw \v,0(3)
.endm

.macro row offset,top,bottom
    lwz 7,\offset(9)
    lwz 12,4+\offset(9)
    vertex 9,\top,10,7
    vertex 10,\top,11,7
    vertex 10,\bottom,11,12
    vertex 9,\bottom,10,12
.endm

.globl ag_nine_grid
.type ag_nine_grid,@function
ag_nine_grid:
    cmpwi 1,10,0
    beq 1,.Lnormal
    lis 11,.Lwide@ha
    addi 11,11,.Lwide@l
    lfs 0,0(11)
    lfs 13,4(11)
.Lnormal:
    lfs 9,0(7)
    lfs 10,4(7)
    lfs 11,8(7)
    lfs 12,12(7)
    fadds 3,2,9
    fadds 5,2,10
    fadds 7,2,11
    fsubs 4,10,9
    fsubs 6,11,10
    fsubs 8,12,11
    fadds 4,3,4
    fadds 6,5,6
    fadds 8,7,8
    li 0,0
    li 7,3
    mtctr 7
    lfs 11,0(6)
    lwz 11,0(8)
.Lcolumn:
    lfs 12,4(6)
    mr 10,11
    lwz 11,4(8)
    fadds 9,1,11
    fsubs 10,12,11
    mfctr 7
    cmpwi 7,2
    fmr 11,12
    fadds 10,9,10
    beq 1,.Ldraw
    fsubs 9,9,0
    fsubs 10,10,0
    fmadds 9,9,13,0
    fmadds 10,10,13,0
.Ldraw:
    row 0,3,4
    bne .Lmiddle
    cmpwi 5,0
    bne .Lskip
.Lmiddle:
    row 4,5,6
.Lskip:
    row 8,7,8
    addi 6,6,4
    addi 8,8,4
    bdnz .Lcolumn
    blr
.size ag_nine_grid,.-ag_nine_grid
