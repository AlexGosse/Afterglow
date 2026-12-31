/* GPL-2.0-only. Built-in emulator ROM selection and preload, Broadway EABI. */
#ifndef AFTERGLOW_PORTABLE
    .section .rodata
    .balign 4
.Lpatches:
    .ascii "ips\0ups\0bps\0msu\0"
    .text
    .balign 4
    .globl ag_rom_path
    .type ag_rom_path,@function
/* r3 NUL-terminated Favorite.path[256], r4 stem[256], r5 existence callback.
 * Return the last slash or NULL for a patched or invalid path. */
ag_rom_path:
    addi 6,3,-1
    li 7,0
    li 8,0
.Lscan:
    lbzu 9,1(6)
    cmpwi 0,9,0
    cmpwi 1,9,47
    cmpwi 5,9,46
    beq 0,.Lend
    bne 1,.Ldot
    mr 7,6
    li 8,0
    b .Lscan
.Ldot:
    bne 5,.Lscan
    mr 8,6
    b .Lscan
.Lend:
    cmpwi 7,0
    beq .Linvalid
    cmpwi 8,0
    bne .Lstem
    mr 8,6
.Lstem:
    subf 6,7,8
    addic. 6,6,-1
    mr 9,7
    beq .Lterm
    mtctr 6
.LcopyName:
    lbzu 10,1(9)
    stb 10,0(4)
    addi 4,4,1
    bdnz .LcopyName
.Lterm:
    li 0,0
    stb 0,0(4)
    subf 6,3,8
    /* snprintf result must be below 255, including dot and suffix. */
    cmplwi 6,250
    bgt .Lplain
    stwu 1,-304(1)
    mflr 0
    stw 0,308(1)
    stmw 27,284(1)
    mr 31,7
    mr 30,5
    addi 29,1,16
    mtctr 6
.LcopyPrefix:
    lbz 9,0(3)
    addi 3,3,1
    stb 9,0(29)
    addi 29,29,1
    bdnz .LcopyPrefix
    li 9,46
    li 10,0
    stb 9,0(29)
    stb 10,4(29)
    lis 28,.Lpatches@ha
    addi 28,28,.Lpatches@l
    li 27,4
.Lprobe:
    lbz 8,0(28)
    lbz 9,1(28)
    lbz 10,2(28)
    mtctr 30
    stb 8,1(29)
    stb 9,2(29)
    stb 10,3(29)
    addi 3,1,16
    bctrl
    cmpwi 3,1
    beq .Lpatched
    addi 28,28,4
    addic. 27,27,-1
    bne .Lprobe
    mr 3,31
    b .LrestorePath
.Lpatched:
    li 3,0
.LrestorePath:
    lwz 0,308(1)
    lmw 27,284(1)
    mtlr 0
    addi 1,1,304
    blr
.Lplain:
    mr 3,7
    blr
.Linvalid:
    li 3,0
    blr
    .size ag_rom_path,.-ag_rom_path

    .balign 4
    .globl ag_rom_preload
    .type ag_rom_preload,@function
/* r3 file, r4 aligned engine arena, r5 size, r6 keep, r7 max,
 * r8 large-game preload, r9 checked read callback (includes watchdog).
 * Return bytes resident or zero on failure. */
ag_rom_preload:
    cmplwi 5,256
    blt .Linvalid
    cmplw 5,7
    bgt .Linvalid
    cmplw 5,6
    ble .Lsize
    mr 5,8
.Lsize:
    stwu 1,-48(1)
    mflr 0
    stw 0,52(1)
    stmw 26,24(1)
    mr 31,3
    mr 30,4
    mr 29,5
    mr 28,9
    li 27,0
.Lread:
    subf 26,27,29
    lis 5,16
    cmplw 26,5
    ble .Lpiece
    mr 26,5
.Lpiece:
    mr 3,31
    add 4,30,27
    mr 5,26
    mtctr 28
    bctrl
    cmpwi 3,0
    beq .Lfail
    cmpwi 27,0
    bne .Lnext
    /* ZIP / 7z are handled by the fallback emulator. Avoid reading the
     * rest of the archive once the first full chunk identifies it. */
    lwz 10,0(30)
    xoris 11,10,0x504b
    cmplwi 11,0x0304
    beq .Lfail
    xoris 11,10,0x377a
    cmplwi 11,0xbcaf
    beq .Lfail
.Lnext:
    add 27,27,26
    cmplw 27,29
    blt .Lread
    mr 3,29
    b .Lfinish
.Lfail:
    li 3,0
.Lfinish:
    lwz 0,52(1)
    lmw 26,24(1)
    mtlr 0
    addi 1,1,48
    blr
    .size ag_rom_preload,.-ag_rom_preload
#endif
