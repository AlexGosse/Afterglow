/* GPLv2. Game options INI scanner. First matching section, last matching key.
 * Retain libc case folding. Never read past the terminating NUL. */
    .text
    .balign 4
    .globl ag_ini_line
    .type ag_ini_line,@function
ag_ini_line:
    addi 4,3,-1
.Lline:
    lbzu 5,1(4)
    cmpwi 5,0
    beq .Llength
    cmpwi 5,10
    bne .Lline
    addi 4,4,1
.Llength:
    subf 3,3,4
    blr
    .size ag_ini_line,.-ag_ini_line

    /* End first, so a whitespace-only value points to its initial byte. */
    .macro trim start,end
.Ltail\@:
    cmplw \start,\end
    beq .Ltrimmed\@
    lbz 6,-1(\end)
    cmpwi 6,32
    beq .Lshorten\@
    addi 6,6,-9
    cmplwi 6,4
    bgt .Lhead\@
.Lshorten\@:
    addi \end,\end,-1
    b .Ltail\@
.Lhead\@:
    lbz 6,0(\start)
    cmpwi 6,32
    beq .Ladvance\@
    addi 6,6,-9
    cmplwi 6,4
    bgt .Ltrimmed\@
.Ladvance\@:
    addi \start,\start,1
    b .Lhead\@
.Ltrimmed\@:
    .endm

    .globl ag_ini_section
    .type ag_ini_section,@function
ag_ini_section:
    li 5,0
    b .Lenter
    .size ag_ini_section,.-ag_ini_section
    .globl ag_ini_key
    .type ag_ini_key,@function
ag_ini_key:
    cmpwi 3,0
    beqlr
.Lenter:
    stwu 1,-64(1)
    mflr 0
    stw 0,68(1)
    stmw 24,32(1)
    mr 31,3
    mr 30,4
    mr 29,5
    li 28,0
    mr 3,4
    bl strlen
    mr 27,3
.Lstart:
    lbz 6,0(31)
    cmpwi 6,0
    beq .Ldone
    cmpwi 6,91
    bne .Lordinary
    mr 26,31
.Lheading:
    lbzu 6,1(26)
    cmpwi 6,93
    beq .Lbracket
    cmpwi 6,0
    beq .Lmalformed
    cmpwi 6,10
    bne .Lheading
.Lmalformed:
    cmpwi 29,0
    bne .Lkey
    b .Lnext
.Lbracket:
    addi 3,31,1
    subf 5,3,26
    cmpwi 5,0
    beq .Lmalformed
    cmpwi 29,0
    bne .Ldone
    cmpw 5,27
    bne .Lskip
    mr 4,30
    bl strncasecmp
    cmpwi 3,0
    bne .Lskip
    /* Return immediately after the heading's line. */
    mr 3,26
    bl ag_ini_line
    add 28,26,3
    b .Ldone
.Lordinary:
    mr 26,31
    cmpwi 29,0
    beq .Lskip
    cmpwi 6,35
    beq .Lskip
.Lkey:
    addi 26,31,-1
.Lseek:
    lbzu 6,1(26)
    cmpwi 6,61
    beq .Lequals
    cmpwi 6,0
    beq .Ldone
    cmpwi 6,10
    bne .Lseek
    b .Lnext
.Lequals:
    mr 3,31
    mr 4,26
    trim 3,4
    subf 5,3,4
    cmpw 5,27
    bne .Lskip
    mr 4,30
    bl strncasecmp
    cmpwi 3,0
    bne .Lskip
    mr 28,31
    addi 25,26,1
.Lvalue:
    lbzu 6,1(26)
    cmpwi 6,0
    beq .Lstore
    cmpwi 6,10
    bne .Lvalue
.Lstore:
    mr 24,26
    trim 25,24
    subf 24,25,24
    stw 25,0(29)
    stw 24,4(29)
    b .Lnext
.Lskip:
    lbz 6,0(26)
    cmpwi 6,10
    beq .Lnext
.Lmore:
    lbzu 6,1(26)
    cmpwi 6,0
    beq .Ldone
    cmpwi 6,10
    bne .Lmore
.Lnext:
    lbz 6,0(26)
    cmpwi 6,0
    beq .Ldone
    addi 31,26,1
    b .Lstart
.Ldone:
    mr 3,28
    lmw 24,32(1)
    lwz 0,68(1)
    mtlr 0
    addi 1,1,64
    blr
    .size ag_ini_key,.-ag_ini_key
