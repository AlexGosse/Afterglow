/* GPLv2. DOL header checks for aligned launch and preload buffers.
 * Relative unsigned comparisons reject both ends of the MEM1 range.
 * Compare lengths with remaining room so additions cannot wrap. */
    .text
    .balign 4
    .globl ag_dol_fits
    .type ag_dol_fits,@function
ag_dol_fits:
    cmplwi 4,256
    ble .Lbad
    lis 5,0x8000
    ori 5,5,0x3000
    lis 6,0x8180
    lwz 7,224(3)
    subf 8,5,6
    subf 7,5,7
    cmplw 7,8
    bge .Lbad
    /* Headers often contain many empty slots. The fixed 18-entry
     * layout allows skipping each one without a loop counter or pointer. */
    .irp slot,0,4,8,12,16,20,24,28,32,36,40,44,48,52,56,60,64,68
    lwz 9,144+\slot(3)
    cmpwi 9,0
    beq 1f
    lwz 10,\slot(3)
    lwz 11,72+\slot(3)
    cmplw 10,4
    bgt .Lbad
    subf 10,10,4
    subf 12,5,11
    cmplw 9,10
    bgt .Lbad
    cmplw 12,8
    bge .Lbad
    subf 11,11,6
    cmplw 9,11
    bgt .Lbad
1:
    .endr
    li 3,1
    blr
.Lbad:
    li 3,0
    blr
    .size ag_dol_fits,.-ag_dol_fits
