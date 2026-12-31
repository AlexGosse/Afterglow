/* GPLv2. Decode homebrew arguments. r3 NUL-terminated metadata, r4 output,
 * r5 capacity. Find each closing tag before writing any of its argument.
 * Leave malformed trailing elements untouched, as in the launcher. */
    .text
    .balign 4
    .globl ag_meta_args
    .type ag_meta_args,@function
ag_meta_args:
    li 6,0
    addi 3,3,-1
.Lseek:
    lbzu 7,1(3)
    cmpwi 7,0
    beq .Ldone
    cmpwi 7,60
    bne .Lseek
    .macro match offset,letter,miss
    lbz 7,\offset(3)
    cmpwi 7,\letter
    bne \miss
    .endm
    match 1,97,.Lseek
    match 2,114,.Lseek
    match 3,103,.Lseek
    match 4,62,.Lseek
    addi 8,3,5
    addi 3,3,4
.Lend:
    lbzu 7,1(3)
    cmpwi 7,0
    beq .Ldone
    cmpwi 7,60
    bne .Lend
    match 1,47,.Lend
    match 2,97,.Lend
    match 3,114,.Lend
    match 4,103,.Lend
    match 5,62,.Lend
    mr 9,3
    mr 3,8
.Ldecode:
    cmplw 6,5
    bge .Lfull
    cmplw 3,9
    beq .Lterminate
    addi 10,6,1
    cmplw 10,5
    bge .Lfull
    lbz 11,0(3)
    cmpwi 11,38
    bne .Lput
    lbz 7,1(3)
    cmpwi 7,97
    beq .La
    cmpwi 7,113
    beq .Lquot
    cmpwi 7,108
    beq .Llt
    cmpwi 7,103
    bne .Lput
    li 12,62
    b .Langle
.Llt:
    li 12,60
.Langle:
    match 2,116,.Lput
    match 3,59,.Lput
    mr 11,12
    addi 3,3,3
    b .Lput
.La:
    lbz 7,2(3)
    cmpwi 7,112
    beq .Lapos
    cmpwi 7,109
    bne .Lput
    match 3,112,.Lput
    match 4,59,.Lput
    addi 3,3,4
    b .Lput
.Lapos:
    match 3,111,.Lput
    match 4,115,.Lput
    match 5,59,.Lput
    li 11,39
    addi 3,3,5
    b .Lput
.Lquot:
    match 2,117,.Lput
    match 3,111,.Lput
    match 4,116,.Lput
    match 5,59,.Lput
    li 11,34
    addi 3,3,5
.Lput:
    stbx 11,4,6
    mr 6,10
    addi 3,3,1
    b .Ldecode
.Lterminate:
    li 7,0
    stbx 7,4,6
    addi 6,6,1
    addi 3,9,5
    b .Lseek
.Lfull:
    li 6,0
.Ldone:
    mr 3,6
    blr
    .size ag_meta_args,.-ag_meta_args
