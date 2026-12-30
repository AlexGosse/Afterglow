/* Afterglow NES, GPL v2 or later. Inline to keep the 6502 ALU inside dispatch. */
#ifndef AFTERGLOW_NES_CPU_H
#define AFTERGLOW_NES_CPU_H

#if defined(__powerpc__) && (defined(HW_RVL) || defined(GEKKO)) && !defined(AFTERGLOW_PORTABLE)
#define NES_PPC_ALU 1

/* Index by the nine-bit sum. V is carry into bit 7 XOR carry out.
   Carry into bit 7 = bit 7 of (sum XOR accumulator XOR operand).
   Precompute the sum terms here and fold in the operand signs below. */
static uint8 nesSumFlags[512];

static inline void nesInitSumFlags()
{
    for (unsigned sum = 0; sum < 512; ++sum) {
        const unsigned carry = sum >> 8;
        const unsigned overflow = ((sum >> 7) ^ carry) & 1;
        nesSumFlags[sum] = (sum & N_FLAG) | (overflow << 6) | carry
                         | ((sum & 255) == 0 ? Z_FLAG : 0);
    }
}

static inline void nesAddCarry(uint8 &acc, uint8 &status, unsigned operand)
{
    unsigned sum, carry, signs;
    __asm__(
        "rlwinm %1,%5,0,31,31\n\t"
        "add %0,%3,%4\n\t"
        "xor %2,%3,%4\n\t"
        "add %0,%0,%1"
        : "=&r"(sum), "=&r"(carry), "=r"(signs)
        : "r"((unsigned)acc), "r"(operand), "r"((unsigned)status));
    unsigned flags = nesSumFlags[sum];
    __asm__(
        "rlwinm %1,%1,31,25,25\n\t"
        "rlwimi %0,%2,0,26,29\n\t"  /* retain U, B, D, I */
        "xor %0,%0,%1"
        : "+r"(flags), "+&r"(signs)
        : "r"((unsigned)status));
    acc = (uint8)sum;
    status = (uint8)flags;
}

static inline void nesSubCarry(uint8 &acc, uint8 &status, uint8 operand)
{
    /* A - x - !C = A + (x XOR 255) + C. Keep the result zero-extended. */
    unsigned inverted;
    __asm__("xori %0,%1,255" : "=r"(inverted) : "r"((unsigned)operand));
    nesAddCarry(acc, status, inverted);
}
#endif
#endif
