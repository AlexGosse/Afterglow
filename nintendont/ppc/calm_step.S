/* GPLv2. Shared WiiFlow/Nintendont idle timer, display drift and logo.
 * Keep the original single-precision math calls and the double clock. */
.section .rodata
.balign 8
.Lparams:
    .float 0.0,1.0,0.25,6.2831853
    .float 240,307,45,4
    .float 0.5,0.95,0.05,0.3
    .float 608,448,32,300
    .float 600,299,66,54
    .double 4503599627370496.0
    .float 0.000030517578125
.text
.balign 4
.macro drift period,out
    lfs 2,\period(30)
    fdivs 1,30,2
    bl sinf
    lfs 2,28(30)
    lfs 3,32(30)
    fmadds 1,1,2,3
    /* The rounded input is 4*sin + .5, in [-3.5,4.5]. Add 4 in
     * double precision to make truncation equivalent to floor. Even
     * near zero the preceding single-precision sine has steps of at
     * least 2^-27 around -1/8, so the shift cannot lose a boundary. */
    fadd 1,1,2
    fctiwz 1,1
    stfd 1,8(1)
    lwz 8,12(1)
    addi 8,8,-4
    stw 8,\out(31)
.endm
.macro random
    mullw 6,6,7
    addi 6,6,12345
.endm
.macro position limit,target
    random
    rlwinm 8,6,16,17,31
    stw 8,12(1)
    lfd 10,8(1)
    fsubs 11,\limit,9
    fsub 10,10,12
    fmuls 10,10,13
    fmadds \target,10,11,9
.endm
.macro speed offset,target
    random
    lfs \target,\offset(30)
    andis. 8,6,0x4000
    bne .Lpositive\@
    fneg \target,\target
.Lpositive\@:
.endm
.macro bounce pos,vel,high
    fcmpu 0,\pos,9
    blt .Llow\@
    fcmpu 0,\pos,\high
    ble .Linside\@
    fadds 10,\high,\high
    b .Lreflect\@
.Llow\@:
    fadds 10,9,9
.Lreflect\@:
    fsubs \pos,10,\pos
    fneg \vel,\vel
    li 6,1
.Linside\@:
.endm
.globl ag_calm_step
.type ag_calm_step,@function
ag_calm_step:
    /* r3 Calm*, f1 elapsed seconds, r4 input. */
    stwu 1,-48(1)
    mflr 0
    stw 0,52(1)
    stmw 29,36(1)
    stfd 30,16(1)
    stfd 31,24(1)
    mr 31,3
    mr 29,4
    lis 30,.Lparams@ha
    addi 30,30,.Lparams@l
    lfs 0,0(30)
    lfs 31,8(30)
    lfd 2,0(31)
    fcmpu 0,1,0
    blt .Ltime
    fcmpu 0,1,31
    bgt .Ltime
    fmr 31,1
.Ltime:
    fadd 2,2,31
    lfs 3,12(30)
    stfd 2,0(31)
    frsp 2,2
    fmuls 30,2,3
    drift 16,16
    drift 20,20
    lfs 2,24(30)
    fdivs 1,30,2
    bl cosf
    lfs 2,36(30)
    lfs 3,40(30)
    fmadds 1,1,3,2
    stfs 1,24(31)
    lfs 0,0(30)
    lfs 1,8(31)
    lfs 2,68(31)
    lfs 3,12(31)
    fcmpu 1,1,2
    li 3,0
    cmpwi 29,0
    beq .Lidle
    fmr 1,0
    blt 1,.Ltimer
    li 3,1
    b .Ltimer
.Lidle:
    fadds 1,1,31
.Ltimer:
    fcmpu 0,1,2
    stfs 1,8(31)
    bge .Lrest
    fcmpu 0,3,0
    ble .Ldone
    lfs 4,44(30)
    fdivs 4,31,4
    fsubs 3,3,4
    fcmpu 0,3,0
    bgt .Lwake
    stfs 0,12(31)
    b .Ldone
.Lwake:
    stfs 3,12(31)
    b .Lmove
.Lrest:
    /* Preserve the entry condition across the fade and turn calculations. */
    fcmpu 5,3,0
    lfs 4,4(30)
    lfs 5,64(30)
    fadds 3,3,31
    fadds 6,2,5
    fcmpu 0,3,4
    ble .Ldark
    fmr 3,4
.Ldark:
    stfs 3,12(31)
.Lwrap:
    fcmpu 0,1,6
    blt .Lturn
    fsubs 1,1,5
    stfs 1,8(31)
    b .Lwrap
.Lturn:
    fsubs 1,1,2
    lfs 5,60(30)
    lwz 7,72(31)
    li 6,0
    fcmpu 0,1,5
    blt .Lmode
    fsubs 1,1,5
    li 6,1
.Lmode:
    cmpwi 7,0
    beq .Lboth
    xori 6,7,2
    cntlzw 6,6
    srwi 6,6,5
    lfs 7,32(31)
    fcmpu 0,7,4
    bge .Lshow
    fcmpu 0,1,4
    bge .Lshow
    fmr 4,1
    b .Lshow
.Lboth:
    fcmpu 0,1,4
    bge .LfadeOut
    fmr 4,1
    b .Lshow
.LfadeOut:
    lfs 7,68(30)
    fcmpu 0,1,7
    ble .Lshow
    fsubs 4,5,1
.Lshow:
    stb 6,28(31)
    stfs 4,32(31)
    bge 1,.LcheckDark
    bgt 5,.LcheckDark
    /* First frame after reaching the idle threshold. */
    bl .Llimits
    lwz 6,64(31)
    lis 7,0x41c6
    ori 7,7,0x4e6d
    lis 8,0x4330
    stw 8,8(1)
    lfd 12,80(30)
    lfs 13,88(30)
    position 7,1
    position 8,2
    speed 72,4
    speed 76,5
    stw 6,64(31)
    fcmpu 0,3,0
    bgt .Ladvance
    b .Lstore
.LcheckDark:
    fcmpu 0,3,0
    ble .Ldone
.Lmove:
    bl .Llimits
    lfs 1,36(31)
    lfs 2,40(31)
    lfs 4,44(31)
    lfs 5,48(31)
.Ladvance:
    fmadds 1,4,31,1
    fmadds 2,5,31,2
    li 6,0
    bounce 1,4,7
    bounce 2,5,8
    cmpwi 6,0
    beq .Lstore
    lwz 6,60(31)
    addi 6,6,1
    cmpwi 6,6
    blt .Lcolor
    li 6,0
.Lcolor:
    stw 6,60(31)
.Lstore:
    stfs 1,36(31)
    stfs 2,40(31)
    stfs 4,44(31)
    stfs 5,48(31)
.Ldone:
    lfd 30,16(1)
    lfd 31,24(1)
    lmw 29,36(1)
    lwz 0,52(1)
    mtlr 0
    addi 1,1,48
    blr
.Llimits:
    lfs 7,48(30)
    lfs 8,52(30)
    lfs 9,56(30)
    lfs 10,52(31)
    lfs 11,56(31)
    fsubs 7,7,10
    fsubs 8,8,11
    blr
.size ag_calm_step,.-ag_calm_step
