/* Parse one mutable WiiFlow favorite line. The launch command retains
 * embedded tabs. Do not touch the previous favorite until validation. */
.text
.balign 4
.macro field slot,offset,limit
    lwz 8,\slot(1)
    addi 9,4,\offset
    li 10,\limit
    mtctr 10
.Lcopy\@:
    lbz 11,0(8)
    addi 8,8,1
    stb 11,0(9)
    cmpwi 11,0
    addi 9,9,1
    beq .Ldone\@
    bdnz .Lcopy\@
.Ldone\@:
.endm

.globl ag_game_line
.type ag_game_line,@function
ag_game_line:
    /* r3 line, r4 Fav, r5 array of system strings, r6 count */
    lbz 7,0(3)
    cmpwi 7,35
    beq .Lcomment
    stwu 1,-48(1)
    li 7,0
    li 8,0
    mr 9,3
.Lscan:
    lbz 10,0(9)
    cmpwi 10,0
    beq .Lend
    cmpwi 10,9
    beq .Ltab
    cmpwi 10,10
    beq .Lend
    cmpwi 10,13
    beq .Lend
.Lnext:
    addi 9,9,1
    b .Lscan
.Ltab:
    cmpwi 8,20
    beq .Lnext
    stb 7,0(9)
    addi 10,9,1
    addi 8,8,4
    addi 11,1,8
    stwx 10,11,8
    b .Lnext
.Lend:
    stb 7,0(9)
    cmpwi 8,12
    blt .Linvalid
    lwz 10,20(1)
    lbz 10,0(10)
    cmpwi 10,0
    beq .Linvalid
    li 12,0
.Lsys:
    cmpw 12,6
    bge .Linvalid
    lwz 10,0(5)
    mr 11,3
.Lcheck:
    lbz 0,0(10)
    lbz 7,0(11)
    cmpw 0,7
    bne .Lmiss
    addi 10,10,1
    addi 11,11,1
    cmpwi 7,0
    bne .Lcheck
    b .Lvalid
.Lmiss:
    addi 5,5,4
    addi 12,12,1
    b .Lsys
.Lvalid:
    /* r7 is zero from the system terminator. */
    li 10,73
    mtctr 10
    mr 11,4
.Lzero:
    stw 7,0(11)
    stw 7,4(11)
    stw 7,8(11)
    stw 7,12(11)
    addi 11,11,16
    bdnz .Lzero
    stb 12,1160(4)
    mr 5,8
    mr 6,9
    field 12,320,7
    field 16,256,63
    /* Truncate before compacting UTF-8, including a dangling lead byte. */
    addi 8,4,256
    mr 9,8
.Ltitle:
    lbz 10,0(8)
    addi 8,8,1
    cmpwi 10,195
    bne .Lwrite
    lbz 11,0(8)
    cmpwi 11,169
    bne .Lwrite
    li 10,127
    addi 8,8,1
.Lwrite:
    stb 10,0(9)
    addi 9,9,1
    cmpwi 10,0
    bne .Ltitle
    field 20,0,255
    cmpwi 5,16
    blt .Lok
    field 24,328,63
    cmpwi 5,20
    blt .Lok
    lwz 8,28(1)
    subf 9,8,6
    cmplwi 9,768
    bge .Lok
    field 28,392,767
.Lok:
    li 3,1
    addi 1,1,48
    blr
.Linvalid:
    addi 1,1,48
.Lcomment:
    li 3,0
    blr
.size ag_game_line,.-ag_game_line

.globl ag_game_written
.type ag_game_written,@function
ag_game_written:
    /* r3 internal label, r4 UTF-8 output with twice the space */
    li 6,195
.Lbyte:
    lbz 5,0(3)
    addi 3,3,1
    cmpwi 5,127
    bne .Lstore
    stb 6,0(4)
    addi 4,4,1
    li 5,169
.Lstore:
    stb 5,0(4)
    addi 4,4,1
    cmpwi 5,0
    bne .Lbyte
    blr
.size ag_game_written,.-ag_game_written
