/* SPDX-License-Identifier: GPL-2.0-or-later */
#pragma once
/* Keep the switch's existing fetch and timing logic. Each ALU group
 * specializes at compile time and publishes the packed AF in one store.
 * The top bit of cntlzw's six-bit result is set only for zero. */
static_assert(Z_FLAG == 128 && N_FLAG == 64 && H_FLAG == 32 && C_FLAG == 16,
              "Game Boy AF layout");
template<unsigned op>
static inline __attribute__((always_inline)) void gbAluPpc(u8 operand)
{
    const u32 a = AF.B.B1, v = operand;
    u32 result, zero, af;
    if (op >= 4 && op <= 6) {
        if (op == 4) __asm__("and %0,%1,%2" : "=r"(result) : "r"(a), "r"(v));
        if (op == 5) __asm__("xor %0,%1,%2" : "=r"(result) : "r"(a), "r"(v));
        if (op == 6) __asm__("or %0,%1,%2" : "=r"(result) : "r"(a), "r"(v));
        __asm__("cntlzw %0,%2\n\t"
                "slwi %1,%2,8\n\t"
                "rlwimi %1,%0,2,24,24"
                : "=&r"(zero), "=r"(af) : "r"(result));
        if (op == 4) af |= H_FLAG;
    } else {
        /* ADD/ADC, SUB/SBC, CP. The ninth result bit is the carry
         * or borrow, including the 0-255-1 case. XORing the inputs
         * with the result gives the carry into bit four. */
        u32 rhs = v, half;
        if (op == 1 || op == 3) {
            u32 carry;
            __asm__("rlwinm %0,%2,28,31,31\n\t"
                    "add %1,%0,%3"
                    : "=&r"(carry), "=r"(rhs) : "r"(u32(AF.B.B0)), "r"(v));
        }
        if (op < 2) __asm__("add %0,%1,%2" : "=r"(result) : "r"(a), "r"(rhs));
        else __asm__("subf %0,%2,%1" : "=r"(result) : "r"(a), "r"(rhs));
        __asm__("rlwinm %0,%3,8,16,23\n\t"
                "xor %1,%4,%5\n\t"
                "cntlzw %2,%0\n\t"
                "xor %1,%1,%3\n\t"
                "rlwimi %0,%3,28,27,27\n\t"
                "rlwimi %0,%1,1,26,26\n\t"
                "rlwimi %0,%2,2,24,24"
                : "=&r"(af), "=&r"(half), "=&r"(zero)
                : "r"(result), "r"(a), "r"(v));
        if (op >= 2) af |= N_FLAG;
    }
    if (op == 7) AF.B.B0 = af;
    else AF.W = af;
}

// PowerPC rotate counts wrap at 32. Express shifts using bit positions
// counted from the LSB, even though rlwinm's mask counts from the MSB.
static constexpr unsigned gbRotate(unsigned from, unsigned to)
{
    return (to - from) & 31;
}

// CB prefix, bits 7..3. Read the whole pair to fold high-byte selection
// into the rotate. SET/RES return a pair; shifts return just the selected
// byte so writing A does not undo the simultaneous update of F.
template<unsigned group, unsigned shift>
static inline __attribute__((always_inline)) u16 gbCbPpc(u16 operand)
{
    const u32 v = operand;
    const unsigned bit = (group & 7) + shift;
    u32 value;
    if (group >= 24) { // SET, flags untouched
        __asm__("ori %0,%1,%2" : "=r"(value) : "r"(v), "i"(1u << bit));
    } else if (group >= 16) { // RES: wrap mask around the excluded bit
        __asm__("rlwinm %0,%1,0,%2,%3" : "=r"(value)
                : "r"(v), "i"((32-bit) & 31), "i"(30-bit));
    } else if (group >= 8) { // BIT preserves C and does not write the operand.
        u8 flags;
        __asm__("rlwinm %0,%1,%3,24,24\n\t"
                "rlwimi %0,%2,0,27,27\n\t"
                "xori %0,%0,160"
                : "=&r"(flags) : "r"(v), "r"(AF.W), "i"(gbRotate(bit, 7)));
        AF.B.B0 = flags;
        return operand;
    } else {
        // All shifts truncate to eight bits before evaluating Z.
        if (group == 0 || group == 2 || group == 4) {
            __asm__("rlwinm %0,%1,%2,24,30" : "=r"(value) : "r"(v), "i"(gbRotate(shift, 1)));
            if (group == 0) __asm__("rlwimi %0,%1,%2,31,31" : "+r"(value) : "r"(v), "i"(gbRotate(shift+7, 0)));
            if (group == 2) __asm__("rlwimi %0,%1,28,31,31" : "+r"(value) : "r"(AF.W));
        } else if (group == 6) {
            __asm__("rlwinm %0,%1,%2,24,27\n\t"
                    "rlwimi %0,%1,%3,28,31" : "=&r"(value) : "r"(v), "i"(gbRotate(shift, 4)), "i"(gbRotate(shift+4, 0)));
        } else {
            __asm__("rlwinm %0,%1,%2,25,31" : "=r"(value) : "r"(v), "i"(gbRotate(shift+1, 0)));
            if (group == 1) __asm__("rlwimi %0,%1,%2,24,24" : "+r"(value) : "r"(v), "i"(gbRotate(shift, 7)));
            if (group == 3) __asm__("rlwimi %0,%1,3,24,24" : "+r"(value) : "r"(AF.W));
            if (group == 5) __asm__("rlwimi %0,%1,%2,24,24" : "+r"(value) : "r"(v), "i"(gbRotate(shift+7, 7)));
        }
        u8 flags;
        __asm__("cntlzw %0,%1\n\t"
                "rlwinm %0,%0,2,24,24" : "=r"(flags) : "r"(u32(value)));
        if (group != 6)
            __asm__("rlwimi %0,%1,%2,27,27" : "+r"(flags) : "r"(v), "i"(gbRotate(shift + (group & 1 ? 0 : 7), 4)));
        AF.B.B0 = flags;
    }
    return value;
}
