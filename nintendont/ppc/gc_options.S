/* GPLv2. Apply WiiFlow GameCube options to a Nintendont config.
 * Private helpers share this frame. r31 ID, r30 cable, r29 config bytes,
 * r28 accessors, r27 flags, r26 preserved video bits, r25 mode,
 * r24 game and r23 global section, r22 option, r21 scope, r20 limit.
 * Stack 16..39 holds the same 24-byte scratch as the portable reader. */
    .section .rodata
.Lyes:   .asciz "yes"
.Ltrue:  .asciz "true"
.Ly:     .asciz "y"
.Lone:   .asciz "1"
.Lno:    .asciz "no"
.Lfalse: .asciz "false"
.Ln:     .asciz "n"
.Lzero:  .asciz "0"
.Loff:   .asciz "off"
    .text
    .balign 4
    .macro readword reg,at
    lbz \reg,\at(29)
    .irp k,1,2,3
    lbz 8,\at+\k(29)
    slwi \reg,\reg,8
    or \reg,\reg,8
    .endr
    .endm
    .macro writeword reg,at
    stb \reg,\at+3(29)
    srwi 8,\reg,8
    stb 8,\at+2(29)
    srwi 8,\reg,16
    stb 8,\at+1(29)
    srwi 8,\reg,24
    stb 8,\at(29)
    .endm
    .macro flag option,mask,high=0
    li 22,\option
    bl .Lboolean
    cmpwi 3,0
    beq .Lskip\@
    .if \high
    oris 27,27,\mask
    .else
    ori 27,27,\mask
    .endif
.Lskip\@:
    .endm

    .globl ag_gc_options
    .type ag_gc_options,@function
ag_gc_options:
    stwu 1,-128(1)
    mflr 0
    stw 0,132(1)
    stmw 20,80(1)
    mr 31,3
    mr 30,4
    mr 29,5
    mr 28,6
    readword 27,8
    readword 26,12
    lis 8,4
    ori 8,8,32
    and 26,26,8
    cmpwi 7,0
    bne .Lknown
    andi. 8,27,64
    beq .Ldone
    li 25,5
    b .Lvideo
.Lknown:
    /* Both files are immutable while launching. All six global keys use
     * the GAMECUBE section. Avoid rescanning the whole file for each key. */
    lwz 8,12(28)
    lwz 3,4(8)
    mr 4,31
    bl ag_ini_section
    mr 24,3
    lwz 8,12(28)
    lwz 3,0(8)
    lwz 8,8(28)
    lwz 4,0(8)
    bl ag_ini_section
    mr 23,3
    lis 8,2
    ori 8,8,0x6068
    andc 27,27,8
    flag 0,32
    flag 4,0x4000
    flag 5,2,1
    li 22,3
    li 20,4
    li 6,1
    bl .Linforce
    li 8,2
    cmpwi 3,0
    beq .Lcard
    ori 27,27,8
    cmpwi 3,1
    beq .Lcard
    ori 27,27,0x2000
    li 8,4
.Lcard:
    stb 8,540(29)
    li 22,2
    li 20,127
    mr 21,31
    li 6,127
    bl .Lnumber
    cmpwi 3,127
    bne .Lwidth
    li 21,0
    li 6,0
    bl .Lnumber
.Lwidth:
    stb 3,541(29)
    li 22,1
    li 20,6
    li 6,0
    bl .Linforce
    mr 25,3
.Lvideo:
    /* Progressive output requires the component cable. */
    cmpwi 25,5
    bne .Lmode
    cmpwi 30,0
    bne .Lmode
    li 25,0
.Lmode:
    li 8,64
    andc 27,27,8
    cmpwi 25,0
    bne .Lforce
    cmpwi 26,0
    beq .Lwrite
    lbz 8,3(31)
    li 25,3
    cmpwi 8,69
    beq .Lforce
    cmpwi 8,74
    beq .Lforce
    bl CONF_GetEuRGB60
    cmpwi 3,0
    bgt .Lforce
    li 25,1
.Lforce:
    oris 26,26,1
    cmpwi 25,5
    bne .Lregion
    ori 27,27,64
.Lregion:
    addi 8,25,-1
    li 9,1
    slw 9,9,8
    or 26,26,9
.Lwrite:
    writeword 27,8
    writeword 26,12
.Ldone:
    lmw 20,80(1)
    lwz 0,132(1)
    mtlr 0
    addi 1,1,128
    blr

    /* Per-game numeric values are one-based. Zero inherits the global. */
.Linforce:
    mflr 0
    stw 0,48(1)
    stw 6,52(1)
    mr 21,31
    li 6,0
    bl .Lnumber
    cmpwi 3,0
    beq .Linherit
    addi 3,3,-1
    b .Lresolved
.Linherit:
    li 21,0
    addi 20,20,-1
    lwz 6,52(1)
    bl .Lnumber
.Lresolved:
    lwz 0,48(1)
    mtlr 0
    blr
.Lnumber:
    mflr 0
    stw 0,56(1)
    stw 6,60(1)
    bl .Ltext
    lbz 8,16(1)
    lwz 3,60(1)
    cmpwi 8,0
    beq .Lnumdone
    addi 3,1,16
    li 4,0
    li 5,10
    bl strtol
    cmplw 3,20
    ble .Lnumdone
    mr 3,20
.Lnumdone:
    lwz 0,56(1)
    mtlr 0
    blr

    .macro match word,branch,func=strcasecmp
    addi 3,1,16
    lis 4,\word@ha
    addi 4,4,\word@l
    bl \func
    cmpwi 3,0
    beq \branch
    .endm
.Lboolean:
    mflr 0
    stw 0,56(1)
    mr 21,31
.Ltry:
    bl .Ltext
    lbz 8,16(1)
    cmpwi 8,0
    beq .Lfallback
    match .Lyes,.Lon
    match .Ltrue,.Lon
    match .Ly,.Lon
    match .Lone,.Lon,strcmp
    cmpwi 21,0
    beq .Ldisabled
    cmpwi 22,0
    bne .Lnegative
    /* Widescreen only treats exact lowercase "off" as an override. */
    match .Loff,.Ldisabled,strcmp
    b .Lfallback
.Lnegative:
    match .Lno,.Ldisabled
    match .Lfalse,.Ldisabled
    match .Ln,.Ldisabled
    match .Lzero,.Ldisabled,strcmp
.Lfallback:
    cmpwi 21,0
    beq .Ldisabled
    li 21,0
    b .Ltry
.Lon:
    li 3,1
    b .Lbooldone
.Ldisabled:
    li 3,0
.Lbooldone:
    lwz 0,56(1)
    mtlr 0
    blr

.Ltext:
    mflr 0
    stw 0,64(1)
    mr 3,21
    mr 4,22
    mr 5,28
    bl ag_option_find
    lwz 7,8(28)
    mulli 8,22,84
    add 7,7,8
    lwz 8,4(28)
    lwz 8,0(8)
    cmpw 3,8
    bge .Lfromfile
    mulli 8,3,12
    lwz 9,0(28)
    add 9,9,8
    lbz 8,9(9)
    slwi 8,8,2
    add 7,7,8
    cmpwi 21,0
    beq .Lglobal
    lwz 9,48(7)
    b .Lliteral
.Lglobal:
    lwz 9,8(7)
.Lliteral:
    li 10,23
    b .Lcopy
.Lfromfile:
    cmpwi 21,0
    beq .Lall
    mr 3,24
    lwz 4,44(7)
    b .Lkey
.Lall:
    mr 3,23
    lwz 4,4(7)
.Lkey:
    addi 5,1,40
    bl ag_ini_key
    li 10,0
    cmpwi 3,0
    beq .Lcopy
    lwz 9,40(1)
    lwz 10,44(1)
    cmplwi 10,23
    ble .Lcopy
    li 10,23
.Lcopy:
    li 8,0
    addi 7,1,16
    cmpwi 10,0
    beq .Lend
    mtctr 10
.Lbyte:
    lbzx 11,9,8
    cmpwi 11,0
    beq .Lend
    stbx 11,7,8
    addi 8,8,1
    bdnz .Lbyte
.Lend:
    li 11,0
    stbx 11,7,8
    lwz 0,64(1)
    mtlr 0
    blr
    .size ag_gc_options,.-ag_gc_options
