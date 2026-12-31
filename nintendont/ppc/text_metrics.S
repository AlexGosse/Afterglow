/* GPLv2. Menu font supports bytes 32..128. Advances are signed shorts
 * at offset 6 in each eight-byte glyph. Map invalid bytes to '?'. */
    .text
    .balign 4
    .macro advance
    addi 10,9,-32
    cmplwi 10,96
    ble 1f
    li 10,31
1:
    slwi 10,10,3
    lhax 10,3,10
    add 7,7,10
    .endm

    .globl ag_text_measure
    .type ag_text_measure,@function
ag_text_measure:
    addi 3,3,6
    addi 4,4,-1
    li 7,0
    li 8,0
.Lmeasure:
    lbzu 9,1(4)
    cmpwi 9,0
    beq .Lmeasured
    advance
    cmpwi 9,32
    beq .Lmeasure
    addi 8,8,1
    b .Lmeasure
.Lmeasured:
    mr 3,7
    cmpwi 5,0
    beqlr
    stw 8,0(5)
    blr
    .size ag_text_measure,.-ag_text_measure

    /* Copy up to 92 input bytes. Keep the last non-space prefix which
     * fits with the dots. The original keeps one letter even on a narrow
     * line, except that a discarded run of spaces may reach the start. */
    /* WiiFlow strlcpy keeps up to 95 bytes, including titles that fit
     * without ellipses. strlcat then fills only the remaining space. */
    .globl ag_game_text_fit
    .type ag_game_text_fit,@function
ag_game_text_fit:
    li 0,95
    b .Lfit
    .size ag_game_text_fit,.-ag_game_text_fit
    .globl ag_text_fit
    .type ag_text_fit,@function
ag_text_fit:
    li 0,92
.Lfit:
    addi 3,3,6
    lha 11,112(3)
    mulli 11,11,3
    subf 11,11,6
    li 7,0
    li 8,0
    li 12,0
    mtctr 0
.Lcopy:
    lbzx 9,4,8
    cmpwi 9,0
    beq .Lend
    stbx 9,5,8
    addi 8,8,1
    advance
    cmpwi 9,32
    beq .Lnext
    cmpw 7,11
    bgt .Lnext
    mr 12,8
.Lnext:
    bdnz .Lcopy
.Lend:
    li 0,0
    stbx 0,5,8
    cmpw 7,6
    blelr
    cmpwi 12,0
    bne .Ldots
    cmpwi 8,1
    ble .Lshort
    lbz 9,0(5)
    cmpwi 9,32
    beq .Ldots
    li 12,1
    b .Ldots
.Lshort:
    mr 12,8
.Ldots:
    add 5,5,12
    li 9,46
    stb 9,0(5)
    cmpwi 12,94
    beq .Lone
    stb 9,1(5)
    cmpwi 12,93
    beq .Ltwo
    stb 9,2(5)
    stb 0,3(5)
    blr
.Ltwo:
    stb 0,2(5)
    blr
.Lone:
    stb 0,1(5)
    blr
    .size ag_text_fit,.-ag_text_fit
