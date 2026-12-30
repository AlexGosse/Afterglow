/* SPDX-License-Identifier: GPL-2.0-or-later */
#pragma once
// Included after the memory and timing hooks. Direct accesses here cover
// ROM reads, mapped WRAM and HRAM. The 0xffff interrupt register and all
// mapper, echo, VRAM, OAM, sound, I/O and overridden reads retain their
// original handling in gbReadMemory, gbReadOpcode or gbWriteMemory.
template<bool fetch, bool high = false>
static inline __attribute__((always_inline)) u8 gbLoadPpc(u16 addr)
{
    const bool plain = high ? (addr >= 0xff80 && addr != 0xffff) :
                              (addr < 0x8000 || (!fetch && (addr & 0xe000) == 0xc000));
    if (plain && !gbCheatMap[addr]) {
        const u8 *page = gbMemoryMap[addr >> 12];
        u32 value;
        __asm__("lbzx %0,%1,%2" : "=r"(value)
                : "b"(page), "r"(u32(addr & 4095)), "m"(page[addr & 4095]));
        return value;
    }
    return fetch ? gbReadOpcode(addr) : gbReadMemory(addr);
}

template<bool high = false>
static inline __attribute__((always_inline)) void gbWritePpc(u16 addr, u8 value)
{
    if (high ? (addr >= 0xff80 && addr != 0xffff) : (addr & 0xe000) == 0xc000) {
        u8 *dst = high ? gbMemory + addr : gbMemoryMap[addr >> 12] + (addr & 4095);
        __asm__ volatile("stb %1,0(%2)" : "=m"(*dst) : "r"(value), "b"(dst));
    } else {
        gbWriteMemory(addr, value);
    }
}

// The OAM corruption hook runs on the old address. The bus operation
// must see the updated pair, even at 0000/ffff wraparound.
template<int step>
static inline __attribute__((always_inline)) u16 gbPostStepPpc(gbRegister& pair)
{
    const u16 before = pair.W;
    __asm__("addi %0,%1,%2" : "=r"(pair.W) : "b"(before), "i"(step));
    return before;
}

static inline void gbDaaPpc()
{
    // Form a byte offset from the accumulator and C/H/N flags.
    u32 index, value;
    __asm__("rlwinm %0,%2,25,23,30\n\t"
            "rlwimi %0,%2,5,20,22\n\t"
            "lhzx %1,%3,%0"
            : "=&r"(index), "=r"(value)
            : "r"(AF.W), "b"(DAATable), "m"(DAATable));
    AF.W = value;
}

static inline void gbHaltPpc()
{
    // Pending EI takes precedence. Otherwise a pending enabled interrupt
    // with IME off selects the HALT bug instead of entering HALT.
    u32 iff = IFF, pc = PC.W, pending;
    __asm__("andi. %2,%0,64\n\t"
            "beq 1f\n\t"
            "rlwinm %0,%0,0,28,24\n\t"
            "ori %0,%0,1\n\t"
            "addi %1,%1,-1\n\t"
            "b 3f\n"
            "1: and %2,%3,%4\n\t"
            "andi. %2,%2,31\n\t"
            "beq 2f\n\t"
            "andi. %2,%0,1\n\t"
            "bne 2f\n\t"
            "ori %0,%0,2\n\t"
            "b 3f\n"
            "2: ori %0,%0,128\n"
            "3:"
            : "+&r"(iff), "+&b"(pc), "=&r"(pending)
            : "r"(register_IE), "r"(register_IF) : "cr0");
    IFF = iff;
    PC.W = pc;
}
