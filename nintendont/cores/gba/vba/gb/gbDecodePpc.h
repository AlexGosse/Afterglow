/* SPDX-License-Identifier: GPL-2.0-or-later */
#pragma once
// One read supplies timing and the separate (HL) read cycle. CB BIT
// instructions read (HL) only at execution and do not stage a write.
struct GbDecodeTable {
    u8 timing[512];
    constexpr GbDecodeTable() : timing{} {
        for (int op = 0; op < 256; ++op) {
            timing[op] = (gbCycles[op] << 1) | (op == 0x34 || op == 0x35);
            timing[256+op] = (gbCyclesCB[op] << 1) |
                             ((op & 7) == 6 && (op & 0xc0) != 0x40);
        }
    }
};
static constexpr GbDecodeTable gbDecodeTable{};

static inline __attribute__((always_inline)) void gbDecodePpc(
    int& opcode, int& first, int& second, int& rmwStage)
{
    opcode = first = second = gbLoadPpc<true>(PC.W++);
    // HALT bug suppresses only the first increment. A CB prefix must
    // then read the same address again, including a second bus callback.
    if (IFF & 2) {
        PC.W--;
        IFF &= ~2;
    }
    u32 index = first;
    if (first == 0xcb) {
        clockTicks = gbCycles[0xcb];
        opcode = second = gbLoadPpc<true>(PC.W++);
        index = 256 + second;
    }
    u32 ticks, stage;
    __asm__("lbzx %0,%2,%3\n\t"
            "clrlwi %1,%0,31\n\t"
            "srwi %0,%0,1"
            : "=&r"(ticks), "=r"(stage)
            : "b"(gbDecodeTable.timing), "r"(index), "m"(gbDecodeTable.timing));
    clockTicks = ticks;
    rmwStage = stage;
    gbOldClockTicks = clockTicks - 1 - rmwStage;
    gbIntBreak = 1;
}
