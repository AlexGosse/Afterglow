/* GPLv2. r3 PipeRing, r4 twelve {sin,cos} samples, r5 output,
 * f1 radial component. Each output is {at[3],face[3]}.
 * Work one axis at a time to keep the basis and tilt in registers.
 * Preserve single-precision multiply/add order for position and normal. */
.text
.balign 4
.globl ag_pipe_ring
.type ag_pipe_ring,@function
ag_pipe_ring:
    lfs 2,48(3)
    lfs 0,52(3)
    li 6,3
.Laxis:
    lfs 3,0(3)
    lfs 4,12(3)
    lfs 5,24(3)
    lfs 6,36(3)
    li 7,6
    mtctr 7
    mr 8,4
    mr 9,5
    fmuls 6,6,0
.Lpair:
    lfs 7,0(8)
    lfs 8,8(8)
    lfs 9,4(8)
    lfs 10,12(8)
    fmuls 7,5,7
    fmuls 8,5,8
    addi 8,8,16
    fmadds 7,4,9,7
    fmadds 8,4,10,8
    fmadds 9,7,2,3
    fmadds 10,8,2,3
    fmadds 11,7,1,6
    fmadds 12,8,1,6
    stfs 9,0(9)
    stfs 10,24(9)
    stfs 11,12(9)
    stfs 12,36(9)
    addi 9,9,48
    bdnz .Lpair
    addic. 6,6,-1
    addi 3,3,4
    addi 5,5,4
    bne .Laxis
    blr
.size ag_pipe_ring,.-ag_pipe_ring
