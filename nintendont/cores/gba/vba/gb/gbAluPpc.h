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
