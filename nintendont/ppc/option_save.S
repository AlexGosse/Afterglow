/* GPLv2. Snapshot pending options, then publish each file independently.
 * The writer can yield to the UI. Never mark a change written after I/O,
 * since a newer edit may already have cleared that flag. */
    .text
    .balign 4
    .globl ag_option_save
    .type ag_option_save,@function
ag_option_save:
    lwz 5,24(3)
    lbz 6,0(5)
    cmpwi 6,0
    bne .Lpending
    li 3,0
    blr
.Lpending:
    stwu 1,-64(1)
    mflr 0
    stw 0,68(1)
    stmw 25,36(1)
    li 6,0
    stb 6,0(5)
    sync
    lwz 7,4(3)
    lwz 31,0(7)
    lwz 30,0(3)
    lwz 29,20(3)
    mr 28,4
    li 27,0
    li 26,0
    cmpwi 31,0
    ble .Lfinish
    mtctr 31
    mr 7,30
    li 8,1
.Lsnapshot:
    lbz 9,10(7)
    xori 9,9,1
    stb 9,11(7)
    cmpwi 9,0
    beq .Ladvance
    stb 8,10(7)
    lbz 10,0(7)
    cmpwi 10,0
    beq .Lwantall
    ori 27,27,2
    b .Ladvance
.Lwantall:
    ori 27,27,1
.Ladvance:
    addi 7,7,12
    bdnz .Lsnapshot
    li 25,0
.Lfile:
    andi. 7,27,1
    beq .Lnextfile
    mtctr 28
    mr 3,25
    mr 4,31
    bctrl
    cmpwi 3,0
    bne .Lnextfile
    li 26,1
    mtctr 31
    mr 7,30
    li 8,0
.Lretry:
    lbz 9,11(7)
    cmpwi 9,0
    beq .LretryNext
    lbz 10,0(7)
    addic 11,10,-1
    subfe 11,11,10
    cmpw 11,25
    bne .LretryNext
    stb 8,10(7)
.LretryNext:
    addi 7,7,12
    bdnz .Lretry
.Lnextfile:
    srwi 27,27,1
    li 25,1
    cmpwi 27,0
    bne .Lfile
.Lfinish:
    stb 26,0(29)
    li 3,1
    lmw 25,36(1)
    lwz 0,68(1)
    mtlr 0
    addi 1,1,64
    blr
    .size ag_option_save,.-ag_option_save

    /* r31 current string, r30 file, r29 remaining, r28 change,
     * r27 options, r26 section, r25 key, r24 value, r23 input end,
     * r22 new allocation, r21 write cursor, r20 preserved suffix,
     * r19 section contents, r18 matched line. */
    .macro literal ch
    li 7,\ch
    stb 7,0(21)
    addi 21,21,1
    .endm
    .macro copy src,len
    mr 3,21
    mr 4,\src
    mr 5,\len
    add 21,21,5
    bl memcpy
    .endm
    .globl ag_ini_apply
    .type ag_ini_apply,@function
ag_ini_apply:
    cmpwi 3,0
    beqlr
    cmpwi 5,0
    blelr
    stwu 1,-96(1)
    mflr 0
    stw 0,100(1)
    stmw 15,28(1)
    mr 31,3
    mr 30,4
    mr 29,5
    lwz 28,0(6)
    lwz 27,8(6)
.Lentry:
    lbz 7,11(28)
    cmpwi 7,0
    beq .Lnext
    lbz 8,0(28)
    addic 9,8,-1
    subfe 9,9,8
    cmpw 9,30
    bne .Lnext
    lbz 7,8(28)
    lbz 8,9(28)
    mulli 7,7,84
    add 7,27,7
    slwi 8,8,2
    add 8,8,7
    cmpwi 30,0
    bne .Lgame
    lwz 26,0(7)
    lwz 25,4(7)
    lwz 24,8(8)
    b .Lallocate
.Lgame:
    mr 26,28
    lwz 25,44(7)
    lwz 24,48(8)
.Lallocate:
    mr 3,31
    bl strlen
    add 23,31,3
    mr 3,26
    bl strlen
    mr 17,3
    mr 3,25
    bl strlen
    mr 16,3
    mr 3,24
    bl strlen
    mr 15,3
    subf 3,31,23
    add 3,3,17
    add 3,3,16
    add 3,3,15
    addi 3,3,16
    bl malloc
    mr 22,3
    cmpwi 3,0
    beq .Lrelease
    mr 21,3
    mr 3,31
    mr 4,26
    bl ag_ini_section
    mr 19,3
    mr 4,25
    addi 5,1,16
    bl ag_ini_key
    mr 18,3
    cmpwi 3,0
    beq .Linsert
    bl ag_ini_line
    add 20,18,3
    subf 5,31,18
    b .Lprefix
.Linsert:
    mr 20,19
    cmpwi 19,0
    bne .Lexisting
    mr 20,23
.Lexisting:
    subf 5,31,20
.Lprefix:
    copy 31,5
    cmpwi 18,0
    bne .Lpair
    cmpw 21,22
    beq .Lheader
    lbz 7,-1(21)
    cmpwi 7,10
    beq .Lheader
    literal 10
.Lheader:
    cmpwi 19,0
    bne .Lpair
    literal 10
    literal 91
    copy 26,17
    literal 93
    literal 10
.Lpair:
    copy 25,16
    literal 61
    copy 24,15
    literal 10
    subf 5,20,23
    addi 5,5,1
    copy 20,5
.Lrelease:
    mr 3,31
    bl free
    mr 31,22
    cmpwi 31,0
    beq .Ldone
.Lnext:
    addi 28,28,12
    addic. 29,29,-1
    bne .Lentry
.Ldone:
    mr 3,31
    lmw 15,28(1)
    lwz 0,100(1)
    mtlr 0
    addi 1,1,96
    blr
    .size ag_ini_apply,.-ag_ini_apply
