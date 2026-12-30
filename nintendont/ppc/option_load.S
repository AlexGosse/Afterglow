/* GPLv2. Page_ReadFile guarantees an extra zero byte after the file.
 * A zero inside the payload or a length over FILE_MAX invalidates the file. */
    .section .rodata
.Lgeneral: .asciz "GENERAL"
.Lkey:     .asciz "dir_settings"
.Lsd:      .asciz "sd:/"
    .text
    .balign 4
    .globl ag_option_read
    .type ag_option_read,@function
ag_option_read:
    stwu 1,-32(1)
    mflr 0
    stw 0,36(1)
    stw 31,28(1)
    addi 4,1,16
    bl Page_ReadFile
    mr. 31,3
    beq .Lreturn
    lwz 5,16(1)
    lis 6,8
    cmplw 5,6
    bgt .Lbad
    li 4,0
    bl memchr
    cmpwi 3,0
    beq .Lreturn
.Lbad:
    mr 3,31
    bl free
    li 31,0
.Lreturn:
    mr 3,31
    lwz 31,28(1)
    lwz 0,36(1)
    mtlr 0
    addi 1,1,32
    blr
    .size ag_option_read,.-ag_option_read

    /* r3 file pointers, r4 path buffer, r5 main file, r6/r7 default
     * directory and byte count, r8 slash-prefixed game filename. */
    .globl ag_option_load
    .type ag_option_load,@function
ag_option_load:
    stwu 1,-48(1)
    mflr 0
    stw 0,52(1)
    stmw 28,32(1)
    mr 31,3
    mr 30,4
    mr 29,8
    stw 6,16(1)
    stw 7,20(1)
    mr 3,5
    bl ag_option_read
    stw 3,0(31)
    cmpwi 3,0
    beq .Lfailed
    lis 4,.Lgeneral@ha
    addi 4,4,.Lgeneral@l
    bl ag_ini_section
    lis 4,.Lkey@ha
    addi 4,4,.Lkey@l
    addi 5,1,16
    bl ag_ini_key
    lwz 28,20(1)
    addi 6,28,-1
    cmplwi 6,99
    bgt .Lfailed
    lwz 3,16(1)
    lis 4,.Lsd@ha
    addi 4,4,.Lsd@l
    li 5,4
    bl strncasecmp
    cmpwi 3,0
    bne .Lfailed
    mr 3,30
    lwz 4,16(1)
    mr 5,28
    bl memcpy
    add 3,30,28
    mr 4,29
    bl strcpy
    mr 3,30
    bl ag_option_read
    stw 3,4(31)
    cmpwi 3,0
    bne .Lready
    mr 3,30
    bl Page_FileExists
    cmpwi 3,0
    bne .Lfailed
    li 3,1
    li 4,1
    bl calloc
    stw 3,4(31)
    cmpwi 3,0
    beq .Lfailed
.Lready:
    li 3,1
    b .Lout
.Lfailed:
    li 3,0
.Lout:
    lmw 28,32(1)
    lwz 0,52(1)
    mtlr 0
    addi 1,1,48
    blr
    .size ag_option_load,.-ag_option_load
