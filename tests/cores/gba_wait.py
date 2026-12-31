"""Compare GBA fetch timing and prefetch queue updates across all bus regions."""
from pathlib import Path
from tempfile import TemporaryDirectory

from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_PC, UC_PPC_REG_LR
from gba_gb_render import GBA, GUARD, OUT, STACK, STOP, build_renderer


def main():
    cpu_header = (GBA / "vba/gba/GBAcpu.h").read_text()
    source = """
#include "broadway.h"
#if defined(AFTERGLOW_PORTABLE) == defined(AG_VBA_PPC)
#error Unexpected prefetch implementation selected
#endif
#define UNLIKELY(x) __builtin_expect(!!(x),0)
#define LIKELY(x) __builtin_expect(!!(x),1)
typedef int s32;
typedef unsigned int u32;
typedef unsigned char u8;
namespace PREF {
u32 busPrefetchCount;
bool busPrefetch;
u8 memoryWait[16], memoryWait32[16], memoryWaitSeq[16], memoryWaitSeq32[16];
""" + cpu_header[cpu_header.index("// Waitstates when accessing data"):
                 cpu_header.index("// Emulates the Cheat System")] + """
extern "C" void PREF_draw(u32 high, u32 enabled) {
    for (int i=0; i<16; ++i) {
        memoryWait[i] = i;
        memoryWait32[i] = i + 8;
        memoryWaitSeq[i] = (i ^ 8) & 3;
        memoryWaitSeq32[i] = (i ^ 9) & 7;
    }
    u32 *p = (u32*)0x300000;
    for (u32 region=0; region<16; ++region) {
        u32 address = 0xf03abcde | region<<24;
        for (u32 q=0; q<512; ++q) {
            for (int mode=0; mode<8; ++mode) {
                busPrefetch = enabled;
                busPrefetchCount = high | q;
                *p++ = mode == 0 ? codeTicksAccess16(address) :
                       mode == 1 ? codeTicksAccess32(address) :
                       mode == 2 ? codeTicksAccessSeq16(address) :
                       mode == 3 ? codeTicksAccessSeq32(address) :
                       mode == 4 ? dataTicksAccess16(address) :
                       mode == 5 ? dataTicksAccess32(address) :
                       mode == 6 ? dataTicksAccessSeq16(address) :
                                   dataTicksAccessSeq32(address);
                *p++ = busPrefetch;
                *p++ = busPrefetchCount;
            }
        }
    }
}
}
"""
    with TemporaryDirectory() as tmp:
        cpu, symbols = build_renderer(Path(tmp), source, "")
    length = 16 * 512 * 8 * 12
    for high, enabled in ((0, 0), (0, 1), (0xfffffe00, 1)):
        for variant in ("ref_draw", "ppc_draw"):
            cpu.mem_write(OUT-32, GUARD + bytes(length) + GUARD)
            cpu.reg_write(UC_PPC_REG_0+1, STACK)
            cpu.reg_write(UC_PPC_REG_0+3, high)
            cpu.reg_write(UC_PPC_REG_0+4, enabled)
            cpu.reg_write(UC_PPC_REG_LR, STOP)
            cpu.emu_start(symbols[variant], STOP, timeout=5000000)
            assert cpu.reg_read(UC_PPC_REG_PC) == STOP
            result = cpu.mem_read(OUT-32, length+64)
            assert result[:32] == result[-32:] == GUARD
            if variant == "ref_draw":
                expected = result
            elif result != expected:
                i = (next(i for i, pair in enumerate(zip(expected, result))
                          if pair[0] != pair[1]) - 32) // 12
                raise AssertionError((i >> 12, high | ((i >> 3) & 511), i & 7, enabled))
    print("PASS 196608 ARM and Thumb instruction/data waits and queue updates")


if __name__ == "__main__":
    main()
