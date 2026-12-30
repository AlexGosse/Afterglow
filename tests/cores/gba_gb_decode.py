"""Exercise the timing, HALT bug, read overrides and staged (HL) logic of GB fetch."""
import random
from pathlib import Path
from tempfile import TemporaryDirectory

from unicorn import UC_HOOK_BLOCK
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_PC, UC_PPC_REG_LR
from gba_gb_render import GBA, GUARD, INPUT, OUT, STACK, STOP, VRAM, build_renderer


def build(folder):
    gb = (GBA / "vba/gb/GB.cpp").read_text()
    start = gb.index("#ifdef AG_VBA_PPC\n\t\t\tgbDecodePpc(")
    end = gb.index("\n\t\t}\n\n\t\tif (!emulating)", start)
    code = """
#include "broadway.h"
#include "vba/gb/gb.h"
namespace PREF {
gbRegister PC, AF;
u16 IFF;
u16 DAATable[2048];
u8 register_IE, register_IF;
int clockTicks, gbOldClockTicks, gbIntBreak;
static u32 trace;
static u8* gbMemoryMap[16];
#define gbCheatMap ((bool*)0x400000)
#define gbMemory ((u8*)0x500000)
static u8 gbReadMemory(u16 address) { return gbMemory[address]; }
static void gbWriteMemory(u16 address, u8 value) { gbMemory[address] = value; }
static __attribute__((noinline)) u8 gbReadOpcode(u16 address) {
    u8 value = gbMemoryMap[address>>12][address&4095];
    if (address >= 0x8000 || gbCheatMap[address]) {
        trace = trace*987 + PC.W + (u32(IFF)<<16) + clockTicks;
        value ^= gbCheatMap[address] ? 0x80 : 0;
    }
    return value;
}
""" + gb[gb.index("static constexpr u8 gbCycles[]"):gb.index("u16 DAATable[]")] + """
#ifdef AG_VBA_PPC
#include "vba/gb/gbBasePpc.h"
#include "vba/gb/gbDecodePpc.h"
#endif
extern "C" void PREF_draw(u32 n, u32 pc, u32 halt, u32 pitch) {
    u32* out = (u32*)0x300000;
    for (unsigned i=0; i<16; ++i)
        gbMemoryMap[i] = gbMemory + (15-i)*8192;
    for (unsigned i=0; i<n; ++i) {
        PC.W = pc + i*pitch;
        IFF = (i & 0xfffd) | halt;
        trace = 0;
        clockTicks = 19;
        gbOldClockTicks = gbIntBreak = 23;
        int opcode = 0, opcode1 = 0, opcode2 = 0, rmwStage = 0;
""" + gb[start:end] + """
        *out++ = (u32(IFF)<<16) | PC.W;
        *out++ = (u32(opcode)<<24) | (opcode1<<16) | (opcode2<<8) | rmwStage;
        *out++ = (clockTicks<<24) | (gbIntBreak<<16) | (gbOldClockTicks & 65535);
        *out++ = trace;
    }
}
}
"""
    return build_renderer(folder, code, None)


def main():
    rng = random.Random(0x35902)
    with TemporaryDirectory() as tmp:
        cpu, symbols = build(Path(tmp))
    cases = 0

    def compare(n, pc, halt, pitch, label=""):
        nonlocal cases
        results, counts = [], []
        for variant in ("ref_draw", "ppc_draw"):
            cpu.mem_write(OUT-32, GUARD + bytes(n*16) + GUARD)
            cpu.reg_write(UC_PPC_REG_0+1, STACK)
            cpu.reg_write(UC_PPC_REG_LR, STOP)
            for reg, arg in enumerate((n, pc, halt, pitch), 3):
                cpu.reg_write(UC_PPC_REG_0+reg, arg)
            total = 0

            def block(_cpu, _pc, length, _user):
                nonlocal total
                total += length//4

            if label:
                hook = cpu.hook_add(UC_HOOK_BLOCK, block)
                cpu.ctl_flush_tb()
            cpu.emu_start(symbols[variant], STOP, count=300*n+500)
            if label:
                cpu.hook_del(hook)
                cpu.ctl_flush_tb()
                counts.append(total)
            assert cpu.reg_read(UC_PPC_REG_PC) == STOP
            assert cpu.mem_read(OUT-32, 32) == cpu.mem_read(OUT+n*16, 32) == GUARD
            results.append(cpu.mem_read(OUT, n*16))
        if results[0] != results[1]:
            pos = next(i for i, (a, b) in enumerate(zip(*results)) if a != b) & ~15
            raise AssertionError((pc, halt, pos//16, *(r[pos:pos+16].hex() for r in results)))
        cases += n
        if counts:
            print(f"GB {n} {label} fetches, C++ {counts[0]} -> PPC {counts[1]} instructions")

    for page in range(16):
        start = VRAM + (15-page)*8192
        data = bytearray(rng.randbytes(4096))
        data[:256] = bytes(range(256))
        data[256:768:2] = b"\xcb"*256
        data[257:768:2] = bytes(range(256))
        data[-1] = 0xcb
        cpu.mem_write(start, bytes(data))
    compare(256, 0, 0, 1, "base")
    compare(256, 256, 0, 2, "CB")
    compare(8192, 0x4000, 0, 1, "banked ROM")
    for cheats in (False, True):
        if cheats:
            cpu.mem_write(INPUT, bytes(rng.randrange(4) == 0 for _ in range(65536)))
        for halt in (0, 2):
            for pc in (0, 32768):
                compare(32768, pc, halt, 1)
    print(f"PASS {cases} opcode fetches, prefix timing, staged (HL), HALT, overrides and PC wrap")


if __name__ == "__main__":
    main()
