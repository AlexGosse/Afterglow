/* GPL-2.0-only. Looks through a game's file while the rest of it is still being read: CRC-32 and the names that the
 * libraries for saving leave in a Game Boy Advance game. Broadway EABI. */
#ifndef AFTERGLOW_PORTABLE
    .text
    .balign 4
    .globl ag_rom_tables
    .type ag_rom_tables,@function
/* r3: 8 tables of 256 words, as in "slicing by 8" */
ag_rom_tables:
    lis 9,0xedb8
    ori 9,9,0x8320
    addi 4,3,-4
    li 5,0
.Lentry:
    mr 6,5
    li 7,8
    mtctr 7
.Lbit:
    srwi 8,6,1
    clrlwi 7,6,31
    neg 7,7
    and 7,7,9
    xor 6,8,7
    bdnz .Lbit
    stwu 6,4(4)
    addi 5,5,1
    cmpwi 5,256
    blt .Lentry
    li 7,1792
    mtctr 7
    addi 5,3,-4
.Lmore:                             /* table n + 1 from table n */
    lwzu 6,4(5)
    rlwinm 7,6,2,22,29
    lwzx 7,3,7
    srwi 6,6,8
    xor 6,6,7
    stwu 6,4(4)
    bdnz .Lmore
    blr
    .size ag_rom_tables,.-ag_rom_tables

    .globl ag_rom_look
    .type ag_rom_look,@function
/* r3 the tables with the CRC behind them (as zlib has it), r4 aligned to 4, r5 bytes, a multiple of 8, r6 looks for names.
 * Returns how many bytes are in the CRC. Less than r5: one of the next two words may be the start of a name. */
ag_rom_look:
    stwu 1,-48(1)
    stmw 22,8(1)
    srwi. 0,5,3
    li 31,0
    beq .Lnothing
    mtctr 0
    lwz 31,8192(3)
    addi 7,3,1024
    addi 8,3,2048
    addi 9,3,3072
    addi 10,3,4096
    addi 11,3,5120
    addi 12,3,6144
    addi 30,3,7168
    not 31,31
    lis 29,0x5250               /* the names as lwbrx gives them: EEPR */
    ori 29,29,0x4545
    lis 28,0x4d41               /* SRAM */
    ori 28,28,0x5253
    lis 27,0x5341               /* FLAS */
    ori 27,27,0x4c46
    cmpwi 7,6,0
    addi 4,4,-4
    li 0,4
    li 6,8
.Leight:
    lwbrx 26,4,0
    lwbrx 25,4,6
    beq 7,.Lcrc
    cmpw 0,26,29
    cmpw 1,26,28
    cmpw 5,26,27
    cmpw 6,25,29
    beq- 0,.Lfound
    cmpw 0,25,28
    beq- 1,.Lfound
    cmpw 1,25,27
    beq- 5,.Lfound
    beq- 6,.Lfound
    beq- 0,.Lfound
    beq- 1,.Lfound
.Lcrc:
    xor 31,31,26
    addi 4,4,8
    rlwinm 24,31,2,22,29
    rlwinm 23,31,26,22,29
    lwzx 24,30,24
    rlwinm 22,31,18,22,29
    lwzx 23,12,23
    rlwinm 26,31,10,22,29
    lwzx 22,11,22
    rlwinm 31,25,2,22,29
    lwzx 26,10,26
    xor 24,24,23
    rlwinm 23,25,26,22,29
    lwzx 31,9,31
    xor 24,24,22
    rlwinm 22,25,18,22,29
    lwzx 23,8,23
    xor 24,24,26
    rlwinm 26,25,10,22,29
    lwzx 22,7,22
    xor 24,24,31
    lwzx 26,3,26
    xor 24,24,23
    xor 24,24,22
    xor 31,24,26
    bdnz .Leight
.Lfound:
    mfctr 0
    not 31,31
    stw 31,8192(3)
.Lnothing:
    slwi 0,0,3
    subf 3,0,5
    lmw 22,8(1)
    addi 1,1,48
    blr
    .size ag_rom_look,.-ag_rom_look
#endif
