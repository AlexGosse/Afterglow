/* WiiFlow game labels. The wide input is in a packed disc header at
 * byte offset 263. Read bytes so all four alignments work on Broadway. */
.text
.balign 4
.globl ag_game_title
.type ag_game_title,@function
ag_game_title:
    /* r3 output, r4 packed big-endian wchar_t[64], r5 plugin */
    li 6,64
    mtctr 6
    mr 6,3
    addi 7,3,63
.Lnext:
    lbz 8,0(4)
    lbz 9,1(4)
    lbz 10,2(4)
    lbz 11,3(4)
    or 8,8,9
    or. 9,8,10
    addi 4,4,4
    bne .Lwide
    addi 12,11,-32
    cmplwi 12,94
    bgt .Lother
.Lput:
    stb 11,0(6)
    addi 6,6,1
    cmplw 6,7
    beq .Lend
.Lskip:
    bdnz .Lnext
.Lend:
    li 0,0
    stb 0,0(6)
    cmpwi 5,0
    beqlr
    /* Start at index one as the original does. Keep the same tail bytes. */
    subf 7,3,6
    cmpwi 7,2
    blelr
    addi 7,7,-2
    mtctr 7
.Lsuffix:
    lbzu 8,1(3)
    cmpwi 8,32
    bne .Ladvance
    lbz 9,1(3)
    cmpwi 9,40
    beq .Lcut
    cmpwi 9,91
    beq .Lcut
.Ladvance:
    bdnz .Lsuffix
    blr
.Lcut:
    stb 0,0(3)
    blr
.Lother:
    cmpwi 11,0
    beq .Lend
    ori 11,11,32
    cmpwi 11,233
    bne .Lskip
    li 11,127
    b .Lput
.Lwide:
    cmpwi 8,0
    bne .Lskip
    cmpwi 10,32
    bne .Lskip
    cmpwi 11,25
    beq .Lquote
    addi 11,11,-19
    cmplwi 11,1
    bgt .Lskip
    li 11,45
    b .Lput
.Lquote:
    li 11,39
    b .Lput
.size ag_game_title,.-ag_game_title

.globl ag_game_sooner
.type ag_game_sooner,@function
ag_game_sooner:
    /* r3/r4 point at sys immediately followed by the 64-byte label.
     * The title decoder only emits ASCII and glyph 127. */
    lbz 5,0(3)
    lbz 6,0(4)
    cmpw 5,6
    bne .Lresult
.Lchar:
    lbzu 5,1(3)
    lbzu 6,1(4)
    cmpw 5,6
    bne .Lfold
    cmpwi 5,0
    bne .Lchar
    li 3,0
    blr
.Lfold:
    addi 7,5,-65
    addi 8,6,-65
    cmplwi 7,25
    bgt .Lsecond
    addi 5,5,32
.Lsecond:
    cmplwi 8,25
    bgt .Lcompare
    addi 6,6,32
.Lcompare:
    cmpw 5,6
    beq .Lchar
.Lresult:
    subf 3,6,5
    srwi 3,3,31
    blr
.size ag_game_sooner,.-ag_game_sooner
