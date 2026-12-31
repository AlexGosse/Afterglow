/* WiiFlow cover fallback. Input is a 63-byte, NUL-terminated title.
 * r3 glyph table, r4 title, r5 limit in 26.6, r6 output strings,
 * r7 widths, r8 byte lengths with zero sentinel. Count all spaces for
 * vertical centering, including runs that strtok_r used to collapse. */
.text
.balign 4
.globl ag_game_words
.type ag_game_words,@function
ag_game_words:
    stwu 1,-32(1)
    stmw 27,12(1)
    addi 3,3,6
    lha 27,112(3)
    mulli 27,27,3
    subf 28,27,5
    li 29,1
    li 30,0
    li 31,0
    li 0,0
    li 10,64
    mtctr 10
.Lnext:
    lbz 9,0(4)
    addi 4,4,1
    cmpwi 9,32
    beq .Lbreak
    cmpwi 9,0
    beq .Lbreak
    stbx 9,6,30
    addi 9,9,-32
    cmplwi 9,96
    ble .Lknown
    li 9,31
.Lknown:
    slwi 9,9,3
    lhax 10,3,9
    addi 30,30,1
    add 31,31,10
    /* Always keep the first byte, even when only the dots would fit. */
    cmpwi 30,1
    beq .Lprefix
    cmpw 31,28
    bgt .Lcontinue
.Lprefix:
    mr 11,30
    mr 12,31
.Lcontinue:
    bdnz .Lnext
    /* Stop even if a malformed record lacks its terminating byte. */
    li 9,0
.Lbreak:
    cmpwi 30,0
    beq .Lseparator
    cmpw 31,5
    ble .Lwrite
    add 10,6,11
    addi 30,11,3
    add 31,12,27
    li 11,46
    stb 11,0(10)
    stb 11,1(10)
    stb 11,2(10)
.Lwrite:
    stbx 0,6,30
    stb 30,0(8)
    stw 31,0(7)
    add 6,6,30
    addi 6,6,1
    addi 8,8,1
    addi 7,7,4
    li 30,0
    li 31,0
.Lseparator:
    cmpwi 9,0
    beq .Ldone
    addi 29,29,1
    bdnz .Lnext
.Ldone:
    stb 0,0(8)
    mr 3,29
    lmw 27,12(1)
    addi 1,1,32
    blr
.size ag_game_words,.-ag_game_words
