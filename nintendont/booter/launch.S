/* GPLv2. After Dimok and Segher Boessenkool's app booter, via booter.c.
 * MEM2 holds the DOL and arguments. Validated sections target MEM1.
 * No library, heap, floating point or small-data base is available here.
 * Internal helpers retain r14..r18. Keep cache ordering identical to C. */
    .text
    .balign 4
    .globl booter_main
    .type booter_main,@function
booter_main:
    stwu 1,-48(1)
    mflr 0
    stw 0,52(1)
    stw 14,16(1)
    stw 15,20(1)
    stw 16,24(1)
    stw 17,28(1)
    stw 18,32(1)
    lis 14,0x9100
    mr 15,14
    li 16,18
.Lsection:
    lwz 18,144(15)
    lwz 17,72(15)
    cmpwi 18,0
    beq .Lnext
    cmpwi 17,0
    bge .Lnext
    lwz 4,0(15)
    add 4,4,14
    bl .Lcopy
.Lnext:
    addi 15,15,4
    addic. 16,16,-1
    bne .Lsection

    lwz 17,216(14)
    cmpwi 17,0
    bge .Largs
    lis 6,0x8180
    cmplw 17,6
    bge .Largs
    lwz 18,220(14)
    subf 6,17,6
    /* Clamp before addition, including malformed wrapping lengths. */
    cmplw 18,6
    ble .Lclear
    mr 18,6
.Lclear:
    mr 3,17
    mr 5,18
    li 0,0
    andi. 6,3,3
    bne .LclearBytes
    srwi. 6,5,5
    beq .LclearBytes
    mtctr 6
    andi. 5,5,31
.Lzeros:
    .irp offset,0,4,8,12,16,20,24,28
    stw 0,\offset(3)
    .endr
    addi 3,3,32
    bdnz .Lzeros
.LclearBytes:
    cmpwi 5,0
    beq .LclearSync
    mtctr 5
    addi 3,3,-1
.LbyteZero:
    stbu 0,1(3)
    bdnz .LbyteZero
.LclearSync:
    bl .Lsync
.Largs:
    lis 4,0x9090
    lwz 6,0(4)
    lis 7,0x5f61
    ori 7,7,0x7267
    cmpw 6,7
    bne .Ljump
    lwz 17,224(14)
    addi 17,17,8
    li 18,24
    bl .Lcopy
.Ljump:
    lwz 12,224(14)
    mtctr 12
    lwz 14,16(1)
    lwz 15,20(1)
    lwz 16,24(1)
    lwz 17,28(1)
    lwz 18,32(1)
    lwz 0,52(1)
    mtlr 0
    addi 1,1,48
    bctr

.Lcopy:
    mr 3,17
    mr 5,18
    or 6,3,4
    andi. 6,6,3
    bne .Lbytes
    srwi. 6,5,5
    beq .Lwords
    mtctr 6
    andi. 5,5,31
.Lblock:
    lwz 6,0(4)
    lwz 7,4(4)
    lwz 8,8(4)
    lwz 9,12(4)
    lwz 10,16(4)
    lwz 11,20(4)
    lwz 12,24(4)
    lwz 0,28(4)
    stw 6,0(3)
    stw 7,4(3)
    stw 8,8(3)
    stw 9,12(3)
    stw 10,16(3)
    stw 11,20(3)
    stw 12,24(3)
    stw 0,28(3)
    addi 3,3,32
    addi 4,4,32
    bdnz .Lblock
.Lwords:
    srwi. 6,5,2
    beq .Lbytes
    mtctr 6
    andi. 5,5,3
.Lword:
    lwz 6,0(4)
    addi 4,4,4
    stw 6,0(3)
    addi 3,3,4
    bdnz .Lword
.Lbytes:
    cmpwi 5,0
    beq .Lsync
    mtctr 5
    addi 3,3,-1
    addi 4,4,-1
.Lbyte:
    lbzu 6,1(4)
    stbu 6,1(3)
    bdnz .Lbyte
.Lsync:
    add 6,17,18
    clrrwi 7,17,5
    addi 6,6,31
    clrrwi 6,6,5
    subf. 6,7,6
    beq .Lend
    srwi 6,6,5
    mtctr 6
.Lcache:
    dcbst 0,7
    sync
    icbi 0,7
    addi 7,7,32
    bdnz .Lcache
.Lend:
    sync
    isync
    blr
    .size booter_main,.-booter_main
