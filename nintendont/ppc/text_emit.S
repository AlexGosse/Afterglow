/* Emit a run of glyphs from the menu's 512 x 512 RGBA atlas.
 * r3 FIFO, r4 Glyph table, r5 string, r6 RGBA, r7 x, r8 height, r9 narrow, f1 y.
 * Keep horizontal advances in signed 26.6 units throughout the run. */
.section .rodata
.balign 4
.LinvAtlas:
    .float 0.001953125,320.0,0.75

.text
.balign 4
.macro vertex px,py,u,v
    stfs \px,0(3)
    stfs \py,0(3)
    stw 0,0(3)
    stw 6,0(3)
    stfs \u,0(3)
    stfs \v,0(3)
.endm

.global ag_text_emit
.type ag_text_emit,@function
ag_text_emit:
    stwu 1,-64(1)
    cmpwi 1,9,0
    lis 9,.LinvAtlas@ha
    addi 9,9,.LinvAtlas@l
    lfs 2,0(9)
    lfs 12,4(9)
    lfs 13,8(9)
    lis 0,0x4330
    stw 0,8(1)
    stw 0,16(1)
    stw 0,24(1)
    stw 0,32(1)
    stw 0,40(1)
    lis 0,0x8000
    stw 0,12(1)
    xoris 8,8,0x8000
    stw 8,20(1)
    lfd 0,8(1)
    lfd 3,16(1)
    slwi 7,7,6
    addi 7,7,-32           /* floor(x + .5) - 1 */
    fsubs 3,3,0
    fadds 4,1,3
    li 0,0
.Lnext:
    lbz 9,0(5)
    addi 5,5,1
    cmpwi 9,0
    beq .Ldone
    addi 9,9,-32
    cmplwi 9,96
    ble .Lknown
    li 9,31                 /* '?' */
.Lknown:
    slwi 9,9,3
    add 12,4,9
    cmpwi 9,0
    lha 8,6(12)
    srawi 9,7,6
    add 7,7,8
    beq .Lnext              /* spaces advance without drawing */
    lha 10,4(12)
    lha 11,0(12)
    lha 12,2(12)
    xoris 9,9,0x8000
    xoris 10,10,0x8000
    xoris 11,11,0x8000
    xoris 12,12,0x8000
    stw 9,20(1)
    stw 10,28(1)
    stw 11,36(1)
    stw 12,44(1)
    lfd 5,16(1)
    lfd 6,24(1)
    lfd 7,32(1)
    lfd 8,40(1)
    fsubs 5,5,0
    fsubs 6,6,0
    fsubs 7,7,0
    fsubs 8,8,0
    fadds 9,5,6
    fadds 10,7,6
    fadds 11,8,3
    fmuls 7,7,2
    fmuls 8,8,2
    fmuls 10,10,2
    fmuls 11,11,2
    beq 1,.Lemit
    fsubs 5,5,12
    fsubs 9,9,12
    fmadds 5,5,13,12
    fmadds 9,9,13,12
.Lemit:
    vertex 5,1,7,8
    vertex 9,1,10,8
    vertex 9,4,10,11
    vertex 5,4,7,11
    b .Lnext
.Ldone:
    addi 1,1,64
    blr
.size ag_text_emit,.-ag_text_emit
