"""Check word fetches across mapped pages, overrides, PC wrap and conditional CALL."""
from pathlib import Path
import random
from tempfile import TemporaryDirectory
from unicorn import UC_HOOK_BLOCK
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_PC, UC_PPC_REG_LR
from gba_gb_render import GBA, GUARD, STACK, STOP, OUT, INPUT, VRAM, build_renderer


def build(folder):
    src = (GBA / "vba/gb/GB.cpp").read_text()
    ops = (GBA / "vba/gb/gbCodes.h").read_text()
    groups = [0x01, 0x08, 0x11, 0x21, 0x31, 0xc4, 0xcc, 0xcd, 0xd4, 0xdc, 0xea, 0xfa]
    cases = ""
    for op in groups:
        start = ops.index(f" case 0x{op:02x}:")
        cases += ops[start:ops.index("   break;", start)] + "   break;\n"
    code = """
#include "broadway.h"
#include "vba/gb/gb.h"
namespace PREF {
gbRegister AF, BC, DE, HL, SP, PC;
static int clockTicks;
static u32 trace;
static u8* gbMemoryMap[16];
#define gbCheatMap ((bool*)0x400000)
#define gbMemory ((u8*)0x600000)
static u8 gbReadMemory(u16 address) {
    trace = trace*37 + address + (u32(PC.W)<<16);
    return gbMemoryMap[address >> 12][address & 4095];
}
static void gbWriteMemory(u16 address, u8 value) {
    trace = trace*257 + (u32(address)<<8) + value;
}
static u8 gbCheatRead(u16 address) {
    trace ^= u32(BC.W) + DE.W + HL.W + SP.W;
    return gbReadMemory(address) ^ 0xcc;
}
__attribute__((noinline))
""" + src[src.index("u8 gbReadOpcode(u16 address)"):src.index("if (address < 0xa000)", src.index("u8 gbReadOpcode(u16 address)"))] + """
    return gbReadMemory(address);
}
""" + src[src.index("#ifdef AG_VBA_PPC\nstatic inline u16 gbReadPairPpc"):src.index('#ifdef AG_VBA_PPC\n#include "gbBasePpc.h"')] + """
extern "C" void PREF_draw(u32 op, u32 pc, int n, int odd) {
    gbRegister tempRegister;
    u32* out = (u32*)0x300000;
    for (unsigned i = 0; i < 16; ++i)
        gbMemoryMap[i] = (u8*)(0x500000 + odd + (15-i)*8192);
    for (int i = 0; i < n; ++i) {
        PC.W = pc+i;
        AF.W = i*73;
        SP.W = i;
        BC.W = 0xabcd;
        DE.W = 0xcdef;
        HL.W = 0xf00f;
        trace = 0;
        clockTicks = 0;
        switch(op) {
""" + cases + """
        }
        *out++ = (u32(PC.W)<<16) | SP.W;
        *out++ = (u32(AF.W)<<16) | BC.W;
        *out++ = (u32(DE.W)<<16) | HL.W;
        *out++ = trace;
        *out++ = clockTicks;
    }
}
}
"""
    return build_renderer(folder, code, None), groups


def main():
    with TemporaryDirectory() as tmp:
        (cpu, symbols), groups = build(Path(tmp))
    rng = random.Random(0xc4)
    cpu.mem_write(VRAM, rng.randbytes(16*8192))
    cases = 0

    def compare(op, pc, n, odd=0, measure=False):
        nonlocal cases
        results, counts = [], []
        for variant in ("ref_draw", "ppc_draw"):
            cpu.mem_write(OUT-32, GUARD + bytes(n*20) + GUARD)
            cpu.reg_write(UC_PPC_REG_0+1, STACK)
            cpu.reg_write(UC_PPC_REG_LR, STOP)
            for reg, val in enumerate((op, pc, n, odd), 3):
                cpu.reg_write(UC_PPC_REG_0+reg, val)
            total = 0

            def block(_cpu, _pc, length, _user):
                nonlocal total
                total += length//4

            if measure:
                hook = cpu.hook_add(UC_HOOK_BLOCK, block)
                cpu.ctl_flush_tb()
            cpu.emu_start(symbols[variant], STOP, count=250*n+500)
            if measure:
                cpu.hook_del(hook)
                cpu.ctl_flush_tb()
                counts.append(total)
            assert cpu.reg_read(UC_PPC_REG_PC) == STOP
            assert cpu.mem_read(OUT-32, 32) == cpu.mem_read(OUT+n*20, 32) == GUARD
            results.append(cpu.mem_read(OUT, n*20))
        assert results[0] == results[1], (op, pc, n, odd)
        if counts:
            print(f"GB {n} ROM opcode {op:02x} C++ {counts[0]} -> PPC {counts[1]} instructions")
        cases += n

    for op in groups:
        compare(op, 0x4000, 1024, measure=op in (1, 0xcd, 0xfa))
    for odd in (0, 1):
        overrides = bytes(rng.randrange(4) == 0 for _ in range(65536)) if odd else bytes(65536)
        cpu.mem_write(INPUT, overrides)
        for op in groups:
            for page in range(16):
                compare(op, page*4096+3968, 256, odd)
    print(f"PASS {cases} word loads and calls, mapped boundaries, overrides, writes and clocks")


if __name__ == "__main__":
    main()
