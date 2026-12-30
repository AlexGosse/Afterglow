/* GPLv2. Game option overrides and text lookup. IDs are not necessarily
 * aligned. Existing entries have a terminated six-byte ID or an empty ID. */
    .text
    .balign 4
    .globl ag_option_find
    .type ag_option_find,@function
ag_option_find:
    lwz 7,0(5)
    lwz 8,4(5)
    mr 9,3
    li 3,0
.Lcheck:
    lwz 10,0(8)
    cmpw 3,10
    bgelr
    lbz 10,8(7)
    extsb 10,10
    cmpw 10,4
    bne .Lnext
    lbz 10,0(7)
    cmpwi 9,0
    beq .Lglobal
    lbz 11,0(9)
    cmpw 10,11
    bne .Lnext
    cmpwi 10,0
    beqlr
    li 12,1
.Lid:
    lbzx 10,7,12
    lbzx 11,9,12
    cmpw 10,11
    bne .Lnext
    addi 12,12,1
.Lglobal:
    cmpwi 10,0
    beqlr
    cmpwi 9,0
    bne .Lid
.Lnext:
    addi 7,7,12
    addi 3,3,1
    b .Lcheck
    .size ag_option_find,.-ag_option_find

    .macro enter
    stwu 1,-64(1)
    mflr 0
    stw 0,68(1)
    stmw 26,40(1)
    mr 31,3
    mr 30,4
    mr 29,5
    mr 28,6
    bl ag_option_find
    lwz 7,0(29)
    mulli 8,3,12
    add 27,7,8
    .endm
    .macro leave
    lmw 26,40(1)
    lwz 0,68(1)
    mtlr 0
    addi 1,1,64
    blr
    .endm
    .globl ag_option_get
    .type ag_option_get,@function
ag_option_get:
    enter
    lwz 8,4(29)
    lwz 8,0(8)
    cmpw 3,8
    bge .Lfile
    lbz 3,9(27)
    extsb 3,3
    b .Lreturn
.Lfile:
    lwz 8,8(29)
    mulli 9,30,84
    add 27,8,9
    lwz 10,12(29)
    cmpwi 31,0
    beq .Lall
    lwz 3,4(10)
    mr 4,31
    lwz 26,44(27)
    addi 27,27,48
    b .Llookup
.Lall:
    lwz 3,0(10)
    lwz 4,0(27)
    lwz 26,4(27)
    addi 27,27,8
.Llookup:
    bl ag_ini_section
    cmpwi 3,0
    beq .Ldefault
    mr 4,26
    addi 5,1,16
    bl ag_ini_key
    cmpwi 3,0
    beq .Ldefault
    lwz 30,20(1)
    cmpwi 30,0
    beq .Ldefault
    lwz 31,16(1)
    li 28,0
.Lchoice:
    lwz 26,0(27)
    cmpwi 26,0
    beq .Lmore
    mr 3,26
    bl strlen
    cmpw 3,30
    bne .Lmore
    mr 3,31
    mr 4,26
    mr 5,30
    bl strncasecmp
    cmpwi 3,0
    beq .Lmatch
.Lmore:
    addi 28,28,1
    addi 27,27,4
    cmpwi 28,9
    blt .Lchoice
    li 3,-1
    b .Lreturn
.Lmatch:
    mr 3,28
    b .Lreturn
.Ldefault:
    li 3,0
.Lreturn:
    leave
    .size ag_option_get,.-ag_option_get

    .globl ag_option_set
    .type ag_option_set,@function
ag_option_set:
    enter
    mr 26,3
    cmpwi 26,200
    beq .Lerror
    cmpwi 31,0
    beq .Lwrite
    mr 3,31
    bl strlen
    cmpwi 3,6
    bne .Lerror
.Lwrite:
    stb 28,9(27)
    li 7,0
    stb 7,10(27)
    lwz 8,4(29)
    lwz 9,0(8)
    cmpw 9,26
    bne .Lpublish
    cmpwi 31,0
    beq .Lempty
    li 9,0
.Lcopy:
    lbzx 10,31,9
    stbx 10,27,9
    addi 9,9,1
    cmpwi 9,7
    blt .Lcopy
    b .Lnew
.Lempty:
    stb 7,0(27)
.Lnew:
    stb 30,8(27)
    addi 26,26,1
    sync
    stw 26,0(8)
.Lpublish:
    lwz 12,28(29)
    mtctr 12
    bctrl
    lwz 8,16(29)
    stw 3,0(8)
    sync
    lwz 8,24(29)
    b .Lflag
.Lerror:
    lwz 8,20(29)
.Lflag:
    li 7,1
    stb 7,0(8)
    leave
    .size ag_option_set,.-ag_option_set
