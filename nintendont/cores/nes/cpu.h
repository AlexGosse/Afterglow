/* Afterglow NES, GPL v2 or later. Inline to keep the 6502 ALU inside dispatch. */
#ifndef AFTERGLOW_NES_CPU_H
#define AFTERGLOW_NES_CPU_H

#if defined(__powerpc__) && (defined(HW_RVL) || defined(GEKKO)) && !defined(AFTERGLOW_PORTABLE)
#define NES_PPC_ALU 1

/* A resolved, unhooked byte in the 2 KiB CPU RAM. */
static inline uint8 nesReadByte(const uint8 *cell)
{
    unsigned value;
    __asm__("lbz %0,0(%1)" : "=r"(value) : "b"(cell), "m"(*cell));
    return (uint8)value;
}

static inline void nesWriteByte(uint8 *cell, uint8 value)
{
    __asm__ volatile("stb %1,0(%2)" : "=m"(*cell) : "r"((unsigned)value), "b"(cell));
}

/* All eight conditional branches charge one extra cycle when taken
   and one more when the post-operand PC and destination cross a page.
   Bit 8 also toggles for a signed displacement wrapping through $ffff. */
static inline unsigned nesRelative(uint16 &pc, uint8 operand)
{
    unsigned next = pc, target, cost;
    __asm__("addi %0,%0,1\n\t"
            "extsb %1,%3\n\t"
            "add %1,%0,%1\n\t"
            "xor %2,%0,%1\n\t"
            "rlwinm %2,%2,24,31,31\n\t"
            "addi %2,%2,1"
            : "+&b"(next), "=&r"(target), "=&b"(cost)
            : "r"((unsigned)operand));
    pc = (uint16)target;
    return cost;
}

/* The current instruction and the previous one's bus penalties are
   reported together. Only the new base cycles debit the CPU budget. */
static inline int nesChargeOpcode(const uint8 (&cycles)[256], uint8 opcode,
                                 int32 &left, int32 &pending, uint32 &time,
                                 uint32 &audio, bool overclock)
{
    int cost, elapsed, debit;
    __asm__("lbzx %0,%5,%6\n\t"
            "mulli %1,%0,48\n\t"
            "add %2,%0,%7\n\t"
            "add %3,%3,%0\n\t"
            "subf %4,%1,%4"
            : "=&r"(cost), "=&r"(debit), "=&r"(elapsed),
              "+r"(time), "+r"(left)
            : "b"(cycles), "r"((unsigned)opcode), "r"(pending), "m"(cycles));
    pending = 0;
    if (!overclock) audio += cost;
    return elapsed;
}

/* CartBR uses a 32-entry table of pre-biased 2 KiB pages. The word offset
   is (pc >> 11) * 4 and the full 16-bit address indexes the mapped byte. */
static inline uint8 nesCodeByte(uint8 *(&pages)[32], unsigned pc)
{
    const uint8 *base;
    __asm__("rlwinm %0,%1,23,25,29\n\t"
            "lwzx %0,%2,%0"
            : "=&r"(base) : "r"(pc), "b"(pages), "m"(pages));
    return base[pc];
}

/* Same-page CartBR pair. Keep two byte loads for odd operand addresses. */
static inline unsigned nesOperandWord(const uint8 *src, uint8 &bus)
{
    unsigned word, high;
    __asm__("lbz %0,0(%2)\n\t"
            "lbz %1,1(%2)\n\t"
            "rlwimi %0,%1,8,16,23"
            : "=&r"(word), "=r"(high)
            : "b"(src), "m"(src[0]), "m"(src[1]));
    bus = (uint8)high;
    return word;
}

/* The pointer's high byte wraps within zero page, including $ff -> $00.
   Read the two bytes independently so odd addresses never trap. */
static inline unsigned nesPointerWord(const uint8 *ram, unsigned lo, unsigned hi, uint8 &bus)
{
    unsigned word, high;
    __asm__("lbzx %0,%2,%3\n\t"
            "lbzx %1,%2,%4\n\t"
            "rlwimi %0,%1,8,16,23"
            : "=&r"(word), "=r"(high)
            : "b"(ram), "r"(lo), "r"(hi), "m"(ram[lo]), "m"(ram[hi]));
    bus = (uint8)high;
    return word;
}

/* A 6502 return address pushes high then low, in descending stack
   order. With no write hook, the intermediate data bus is unobserved.
   Form the other index in page one even if the stack wraps. */
static inline void nesPushPC(uint8 *ram, uint8 &s, uint16 pc, uint8 &bus)
{
    unsigned high;
    const unsigned successor = (uint8)(s - 1);
    __asm__ volatile("srwi %0,%5,8\n\t"
                     "stbx %0,%3,%4\n\t"
                     "stbx %5,%3,%6"
                     : "=&r"(high), "=m"(ram[256+s]), "=m"(ram[256+successor])
                     : "b"(ram+256), "r"((unsigned)s), "r"((unsigned)pc),
                       "r"(successor));
    bus = (uint8)pc;
    s -= 2;
}

/* The only byte with bit 5 set in its leading-zero count is zero
   itself. Insert Z and N without fetching a separate table byte. */
static inline uint8 nesZN(uint8 flags, uint8 value)
{
    unsigned leading, result = flags;
    __asm__("cntlzw %1,%2\n\t"
            "rlwimi %0,%2,0,24,24\n\t"
            "rlwimi %0,%1,28,30,30"
            : "+r"(result), "=&r"(leading) : "r"((unsigned)value));
    return (uint8)result;
}

/* Indexed stores and read-modify-writes always perform a dummy read
   from the original page with the low byte of the effective address. */
static inline unsigned nesStoreAddress(unsigned base, unsigned index, unsigned &dummy)
{
    unsigned target;
    __asm__("add %0,%1,%2\n\t"
            "rlwimi %1,%0,0,24,31\n\t"
            "clrlwi %0,%0,16"
            : "=&r"(target), "+r"(base) : "r"(index));
    dummy = base;
    return target;
}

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

/* Compare and shift instructions update N/Z/C but leave V unchanged. */
static inline uint8 nesNZC(unsigned result, uint8 status)
{
    unsigned flags = nesSumFlags[result];
    __asm__("rlwimi %0,%1,0,25,29" : "+r"(flags) : "r"((unsigned)status));
    return (uint8)flags;
}

static inline uint8 nesCompare(uint8 lhs, uint8 rhs, uint8 &status)
{
    /* Bias differences [-255,255] so bit 8 means no borrow. */
    int diff;
    __asm__("subf %0,%2,%1" : "=r"(diff) : "r"((unsigned)lhs), "r"((unsigned)rhs));
    status = nesNZC(256 + diff, status);
    return (uint8)diff;
}

template<bool rotate>
static inline void nesShiftLeft(uint8 &value, uint8 &status)
{
    unsigned result;
    __asm__("slwi %0,%1,1" : "=r"(result) : "r"((unsigned)value));
    if (rotate)
        __asm__("rlwimi %0,%1,0,31,31" : "+r"(result) : "r"((unsigned)status));
    status = nesNZC(result, status);
    value = (uint8)result;
}

template<bool rotate>
static inline void nesShiftRight(uint8 &value, uint8 &status)
{
    /* Pack the outgoing low bit above the result for the same flag lookup. */
    unsigned result;
    __asm__("rlwinm %0,%1,8,23,23\n\t"
            "rlwimi %0,%1,31,25,31"
            : "=&r"(result) : "r"((unsigned)value));
    if (rotate)
        __asm__("rlwimi %0,%1,7,24,24" : "+r"(result) : "r"((unsigned)status));
    status = nesNZC(result, status);
    value = (uint8)result;
}

static inline uint8 nesBit(uint8 acc, uint8 operand, unsigned status)
{
    /* cntlzw returns 32 only for zero. Insert its bit 5 into Z. */
    unsigned zeros;
    __asm__("and %0,%2,%3\n\t"
            "cntlzw %0,%0\n\t"
            "rlwimi %1,%3,0,24,25\n\t"
            "rlwimi %1,%0,28,30,30"
            : "=&r"(zeros), "+r"(status)
            : "r"((unsigned)acc), "r"((unsigned)operand));
    return (uint8)status;
}
#endif
#endif
