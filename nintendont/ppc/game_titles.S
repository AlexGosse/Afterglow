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

/* Find a favorite after sorting by system. Return index * 4 + rank or -1.
 * r3 items, r4 count, r5 stride, r6 Fav, r7 sys offset, r8 type offset,
 * r9 GC/Wii type bytes, r10 libc strcasecmp for filesystem paths. */
.globl ag_game_favorite
.type ag_game_favorite,@function
ag_game_favorite:
    stwu 1,-80(1)
    mflr 0
    stw 0,84(1)
    stmw 19,28(1)
    mr 19,10
    srwi 20,9,8
    clrlwi 21,9,24
    mr 22,8
    mr 23,7
    mr 24,6
    mr 25,5
    mr 26,4
    lbz 27,1160(24)
    li 28,0
    li 29,-1
    mr 30,3
    li 31,0
    /* Lower bound on system. All callers operate on sorted shelves. */
.Lbounds:
    cmplw 28,4
    bge .Lstart
    add 5,28,4
    srwi 5,5,1
    mullw 6,5,25
    add 6,6,23
    lbzx 7,30,6
    cmplw 7,27
    blt .Lhigher
    mr 4,5
    b .Lbounds
.Lhigher:
    addi 28,5,1
    b .Lbounds
.Lstart:
    mullw 5,28,25
    add 30,30,5
.Lrecord:
    cmplw 28,26
    bge .Ldone
    lbzx 5,30,23
    cmpw 5,27
    bne .Ldone
    lbz 5,0(24)
    cmpwi 5,0
    beq .Lid
    mr 3,24
    addi 4,30,7
    mtctr 19
    bctrl
    cmpwi 3,0
    bne .Lid
    /* Same path can name both Brawl and Project M. */
    add 5,30,23
    addi 6,24,255
.Ltitle:
    lbzu 7,1(5)
    lbzu 8,1(6)
    cmpw 7,8
    bne .Lpath
    cmpwi 7,0
    bne .Ltitle
    slwi 29,28,2
    ori 29,29,3
    b .Ldone
.Lpath:
    cmpwi 31,2
    beq .LadvanceItem
    li 31,2
    b .Lremember
.Lid:
    cmpwi 31,0
    bne .LadvanceItem
    lbz 5,320(24)
    cmpwi 5,0
    beq .LadvanceItem
    lbzx 6,30,22
    cmpw 6,20
    beq .LcheckId
    cmpw 6,21
    bne .LadvanceItem
.LcheckId:
    li 7,6
    mtctr 7
    addi 8,30,-1
    addi 9,24,319
.LidByte:
    lbzu 5,1(8)
    lbzu 6,1(9)
    cmpw 5,6
    bne .LadvanceItem
    bdnz .LidByte
    li 31,1
.Lremember:
    slwi 29,28,2
    or 29,29,31
.LadvanceItem:
    add 30,30,25
    addi 28,28,1
    b .Lrecord
.Ldone:
    mr 3,29
    lmw 19,28(1)
    lwz 0,84(1)
    mtlr 0
    addi 1,1,80
    blr
.size ag_game_favorite,.-ag_game_favorite

/* r3 first path, r4 count, r5 stride, r6 previous path, r7 requested path,
 * r8 current index, r9 strcasecmp. Last requested match takes priority,
 * then last byte-exact previous match, then the existing selection. */
.globl ag_game_restore
.type ag_game_restore,@function
ag_game_restore:
    stwu 1,-64(1)
    mflr 0
    stw 0,68(1)
    stmw 24,32(1)
    mr 24,3
    mr 25,4
    mr 26,5
    mr 27,6
    mr 28,7
    mr 29,8
    mr 30,9
    mullw 3,4,5
    add 24,24,3
    lbz 31,0(27)
    lbz 3,0(28)
    cmpwi 3,0
    bne .Lreverse
    li 28,0
    cmpwi 31,0
    beq .Lrestored
.Lreverse:
    addic. 25,25,-1
    blt .Lrestored
    subf 24,26,24
    cmpwi 28,0
    beq .Lprevious
    mr 3,24
    mr 4,28
    mtctr 30
    bctrl
    cmpwi 3,0
    beq .Lselected
.Lprevious:
    cmpwi 31,0
    beq .Lreverse
    addi 5,24,-1
    addi 6,27,-1
.Lexact:
    lbzu 7,1(5)
    lbzu 8,1(6)
    cmpw 7,8
    bne .Lreverse
    cmpwi 7,0
    bne .Lexact
    cmpwi 28,0
    beq .Lselected
    mr 29,25
    li 31,0
    b .Lreverse
.Lselected:
    mr 29,25
.Lrestored:
    mr 3,29
    lmw 24,32(1)
    lwz 0,68(1)
    mtlr 0
    addi 1,1,64
    blr
.size ag_game_restore,.-ag_game_restore

/* Sorted system bytes. Find both boundaries of the extras run, even if a
 * future system sorts after extras. r3 first sys, r4 size, r5 stride, r6 key. */
.globl ag_game_count
.type ag_game_count,@function
ag_game_count:
    li 7,0
    mr 8,4
    li 12,2
    mtctr 12
.Lbound:
    cmplw 7,8
    beq .Lfound
    add 9,7,8
    srwi 9,9,1
    mullw 10,9,5
    lbzx 10,3,10
    cmplw 10,6
    blt .Lbelow
    mr 8,9
    b .Lbound
.Lbelow:
    addi 7,9,1
    b .Lbound
.Lfound:
    mr 0,11
    mr 11,7
    mr 8,4
    addi 6,6,1
    bdnz .Lbound
    subf 7,0,7
    subf 3,7,4
    blr
.size ag_game_count,.-ag_game_count
