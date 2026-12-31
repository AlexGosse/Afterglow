/* WiiFlow input. Use SDK masks provided by the build, merging channels
 * before mapping buttons. The stick threshold is applied per channel. */
.text
.balign 4
.globl ag_game_held
.type ag_game_held,@function
ag_game_held:
    /* r3 = action table by device and CLZ, r4 = four snapshots.
     * Return action bits, plus 0x1000 for GC and 0x2000 for Remote. */
    li 7,0
.macro channel off
    lwz 10,\off+8(4)
    lwz 11,\off+12(4)
.if \off
    lwz 8,\off(4)
    lwz 9,\off+4(4)
    or 5,5,8
    or 6,6,9
.else
    lwz 5,0(4)
    lwz 6,4(4)
.endif
    or. 0,10,11
    beq .Lnext\@
    cmpwi 10,-45
    bge .Lright\@
    ori 7,7,0x1004
.Lright\@:
    cmpwi 10,45
    ble .Lup\@
    ori 7,7,0x1008
.Lup\@:
    cmpwi 11,45
    ble .Ldown\@
    ori 7,7,0x1001
.Ldown\@:
    cmpwi 11,-45
    bge .Lnext\@
    ori 7,7,0x1002
.Lnext\@:
.endm
    channel 0
    channel 16
    channel 32
    channel 48
    cmpwi 5,0
    beq .Lremote
.Lpad:
    cntlzw 8,5
    lis 9,0x8000
    srw 9,9,8
    slwi 8,8,1
    lhzx 10,3,8
    or 7,7,10
    /* Clear the bit we just visited, starting with the most significant. */
    andc. 5,5,9
    bne .Lpad
.Lremote:
    cmpwi 6,0
    beq .Lend
    addi 3,3,64
.Lwii:
    cntlzw 8,6
    lis 9,0x8000
    srw 9,9,8
    slwi 8,8,1
    lhzx 10,3,8
    or 7,7,10
    andc. 6,6,9
    bne .Lwii
.Lend:
    mr 3,7
    blr
.size ag_game_held,.-ag_game_held

.section .rodata
.balign 4
.Ltimes:
    .float -1,0,0.5
.text
.balign 4
.globl ag_game_pressed
.type ag_game_pressed,@function
ag_game_pressed:
    /* r3 held, r4 previous word, r5 repeat timer and TWO hold time,
     * r6 lastPad, r7 device flags (GC=1, remote=2), r8 wake, f1 dt. */
    lwz 9,0(4)
    stw 3,0(4)
    cmpwi 8,0
    bne .Lwake
    andc 8,3,9
    cmpwi 7,0
    beq .Lrepeat
    /* GameCube wins when both controllers were used. */
    clrlwi 10,7,31
    xori 10,10,1
    stw 10,0(6)
.Lrepeat:
    li 11,20
    andi. 10,3,0x30f
    beq .Ltimer
    andi. 9,9,0x30f
    cmpw 9,10
    bne .Ltimer
    lwz 11,0(5)
    addic. 11,11,-1
    bgt .Ltimer
    andi. 10,10,15
    or 8,8,10
    li 11,5
.Ltimer:
    stw 11,0(5)
    lis 9,.Ltimes@ha
    addi 9,9,.Ltimes@l
    lfs 2,4(9)
    andi. 10,8,0x800
    bne .Lsave
    lfs 3,4(5)
    fcmpu 0,3,2
    blt .Lreturn
    andi. 10,3,0x800
    beq .Lshort
    lfs 4,8(9)
    fadds 2,3,1
    fcmpu 0,2,4
    blt .Lsave
    ori 8,8,0x400
    b .Lreset
.Lshort:
    ori 8,8,0x80
.Lreset:
    lfs 2,0(9)
.Lsave:
    stfs 2,4(5)
.Lreturn:
    andi. 3,8,0x7ff
    blr
.Lwake:
    li 0,20
    stw 0,0(5)
    li 3,0
    blr
.size ag_game_pressed,.-ag_game_pressed

.section .rodata
.balign 4
.Lir:
    .float 640,480,320,240,0.75,12
.text
.balign 4
.globl ag_game_ir
.type ag_game_ir,@function
ag_game_ir:
    /* r3/r4 hand x/y, r5 last movement, r6 widescreen.
     * f1,f2 IR; f3,f4 virtual resolution; f5 zoom; f6,f7 menu drift.
     * Re-add drift after rounding the stored coordinates, as in pressed(). */
    lis 7,.Lir@ha
    addi 7,7,.Lir@l
    lfs 8,0(7)
    lfs 9,4(7)
    fmuls 1,1,8
    fmuls 2,2,9
    lfs 10,8(7)
    lfs 11,12(7)
    fdivs 1,1,3
    lfs 12,16(7)
    fdivs 2,2,4
    lfs 13,20(7)
    cmpwi 6,0
    beq .Lstandard
    fsubs 1,1,10
    fdivs 1,1,12
    fadds 1,1,10
.Lstandard:
    fsubs 1,1,10
    fsubs 2,2,11
    fdivs 1,1,5
    lfs 8,0(5)
    fdivs 2,2,5
    lfs 9,4(5)
    fadds 1,1,10
    fadds 2,2,11
    fsubs 1,1,6
    fsubs 2,2,7
    stfs 1,0(3)
    stfs 2,0(4)
    fadds 1,1,6
    fadds 2,2,7
    fsubs 8,1,8
    fsubs 9,2,9
    fabs 8,8
    fabs 9,9
    fcmpu 0,8,13
    fcmpu 1,9,13
    li 3,0
    cror 1,1,5
    blelr
    stfs 1,0(5)
    stfs 2,4(5)
    li 3,1
    blr
.size ag_game_ir,.-ag_game_ir
