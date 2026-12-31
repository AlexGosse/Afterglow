/* GPLv2. Project the two rings of a pipe band and shade their vertices.
 * r3 destination, r4 rotation, r5/r6 ring samples, r7 sunset RGB.
 * f14..22 rotation, f23..25 palette, f26..31 projection constants. */
.section .rodata
.balign 4
.Lparams:
    .float 0.0, 0.5, 7.0, 5.5, 2.0, 660.0
    .float 17.0, 320.0, 240.0
    .float -0.42, 0.60, 0.68, -0.23, 0.33, 0.916
    .float 1.3, -0.033, 1.0, 0.25
    .float 0.2, 0.9, 190.0, 255.0
.text
.balign 4
.globl ag_pipe_project
.type ag_pipe_project,@function
ag_pipe_project:
    stwu 1,-176(1)
    .irp n,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31
    stfd \n,32+8*(\n-14)(1)
    .endr
    lis 8,.Lparams@ha
    addi 8,8,.Lparams@l
    .irp n,14,15,16,17,18,19,20,21,22
    lfs \n,4*(\n-14)(4)
    .endr
    lfs 23,0(7)
    lfs 24,4(7)
    lfs 25,8(7)
    .irp n,26,27,28,29,30,31
    lfs \n,4*(\n-26)(8)
    .endr
    li 0,24
    mtctr 0
    li 0,255
.Lsample:
    lfs 0,0(5)
    lfs 1,4(5)
    lfs 2,8(5)
    lfs 3,12(5)
    lfs 4,16(5)
    lfs 5,20(5)
    fadds 0,0,27
    fadds 1,1,27
    fadds 2,2,27
    fmadds 9,14,3,26
    fmadds 10,17,3,26
    fmadds 11,20,3,26
    fsubs 0,0,28
    fsubs 1,1,29
    fsubs 2,2,29
    fmadds 9,15,4,9
    fmadds 10,18,4,10
    fmadds 11,21,4,11
    fmadds 6,14,0,26
    fmadds 7,17,0,26
    fmadds 8,20,0,26
    fmadds 9,16,5,9
    fmadds 10,19,5,10
    fmadds 11,22,5,11
    fmadds 6,15,1,6
    fmadds 7,18,1,7
    fmadds 8,21,1,8
    lfs 12,24(8)
    fmadds 8,22,2,8
    fmadds 6,16,2,6
    fmadds 7,19,2,7
    fsubs 8,12,8
    lfs 0,36(8)
    lfs 1,40(8)
    lfs 2,44(8)
    fcmpu 0,8,30
    lfs 3,48(8)
    lfs 4,52(8)
    lfs 5,56(8)
    bge .Lnear
    fmr 8,30
.Lnear:
    fmuls 6,6,31
    fmuls 7,7,31
    fmuls 1,10,1
    fmuls 4,10,4
    fmadds 1,9,0,1
    fmadds 4,9,3,4
    fmadds 1,11,2,1
    fmadds 4,11,5,4
    lfs 0,60(8)
    lfs 2,64(8)
    lfs 3,68(8)
    lfs 5,72(8)
    fmadds 0,8,2,0
    fcmpu 0,1,26
    bgt .Lsoft
    fmr 1,26
.Lsoft:
    fcmpu 0,4,26
    bgt .Lshine
    fmr 4,26
.Lshine:
    fmuls 4,4,4
    lfs 9,76(8)
    lfs 10,80(8)
    lfs 11,84(8)
    fmuls 4,4,4
    fcmpu 0,0,3
    fmadds 1,10,1,9
    ble .LnotClose
    fmr 0,3
.LnotClose:
    fmuls 4,4,4
    fcmpu 0,0,5
    bge .Ldistance
    fmr 0,5
.Ldistance:
    fmuls 4,4,4
    lfs 2,88(8)
    lfs 12,28(8)
    lfs 13,32(8)
    fmuls 4,4,4
    addi 9,5,24
    mr 5,6
    mr 6,9
    fmuls 4,4,11
    fmadds 9,23,1,4
    fmadds 10,24,1,4
    fmadds 11,25,1,4
    fmuls 9,9,0
    fmuls 10,10,0
    fmuls 11,11,0
    .irp n,9,10,11
    fcmpu 0,\n,2
    ble 1f
    fmr \n,2
1:  fctiwz \n,\n
    .endr
    fdivs 6,6,8
    stfd 9,8(1)
    stfd 10,16(1)
    stfd 11,24(1)
    fdivs 7,7,8
    lbz 9,15(1)
    lbz 10,23(1)
    lbz 11,31(1)
    fdivs 8,30,8
    stb 9,12(3)
    stb 10,13(3)
    stb 11,14(3)
    stb 0,15(3)
    fadds 6,12,6
    fsubs 7,13,7
    stfs 8,8(3)
    stfs 6,0(3)
    stfs 7,4(3)
    addi 3,3,16
    bdnz .Lsample
    .irp n,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31
    lfd \n,32+8*(\n-14)(1)
    .endr
    addi 1,1,176
    blr
.size ag_pipe_project,.-ag_pipe_project
