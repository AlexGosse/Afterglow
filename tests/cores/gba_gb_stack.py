"""Game Boy stack, call, return and jump differential checks on PPC."""
from pathlib import Path
from tempfile import TemporaryDirectory
import random

from unicorn import UC_HOOK_BLOCK
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_PC, UC_PPC_REG_LR
from gba_gb_render import GBA, GUARD, INPUT, OUT, STACK, STOP, VRAM, build_renderer


def build(folder):
    gb = (GBA / "vba/gb/GB.cpp").read_text()
    ops = (GBA / "vba/gb/gbCodes.h").read_text()
    groups = [0x18, 0x20, 0x28, 0x30, 0x38, 0xc2, 0xc3, 0xca, 0xd2, 0xda,
              0xc4, 0xcc, 0xcd, 0xd4, 0xdc, 0xc0, 0xc8, 0xc9, 0xd0, 0xd8, 0xd9,
              *range(0xc7, 0x100, 8), *range(0xc1, 0x100, 16), *range(0xc5, 0x100, 16)]
    cases = ""
    for op in groups:
        start = ops.index(f"case 0x{op:02x}:")
        cases += ops[start:ops.index("break;", start)] + "break;\n"
    code = """
#include "broadway.h"
#include "vba/gb/gb.h"
namespace PREF {
gbRegister AF, BC, DE, HL, SP, PC;
u16 IFF;
static int clockTicks;
static u32 trace;
static u8* gbMemoryMap[16];
#define gbCheatMap ((bool*)0x400000)
#define gbMemory ((u8*)0x500000)
enum { GB_OAM_BUG_WRITE = 1, GB_OAM_BUG_READ_INC, GB_OAM_BUG_READ };
static void gbOamBugAccess(u16 address, int type, int cycle) {
    trace = trace*257 + (u32(address)<<8) + type*4 + cycle;
}
static void bus(u16 address, u8 data) {
    // Include intermediate register contents observed by a mapper.
    trace = trace*37 + address + (u32(PC.W)<<16);
    trace = trace*37 + data + AF.W + BC.W + DE.W + HL.W + SP.W;
}
static __attribute__((noinline)) u8 gbReadOpcode(u16 address) {
    if (gbCheatMap[address] || address >= 0x8000) bus(address, 0x81);
    return gbMemoryMap[address>>12][address&4095] ^ (gbCheatMap[address] ? 0xac : 0);
}
static bool ordinary(u16 a) {
    return (a >= 0xc000 && a < 0xe000) || (a >= 0xff80 && a < 0xffff);
}
static __attribute__((noinline)) u8 gbReadMemory(u16 a) {
    if (gbCheatMap[a] || !ordinary(a)) bus(a, 0x89);
    return gbMemoryMap[a>>12][a&4095] ^ (gbCheatMap[a] ? 0x74 : 0);
}
static __attribute__((noinline)) void gbWriteMemory(u16 a, u8 v) {
    if (!ordinary(a)) bus(a, v);
    gbMemoryMap[a>>12][a&4095] = v;
}
#ifdef AG_VBA_PPC
""" + gb[gb.index("#ifdef AG_VBA_PPC\nstatic inline u16 gbReadPairPpc"):gb.index('#ifdef AG_VBA_PPC\n#include "gbBasePpc.h"')] + """
#else
// Original byte-at-a-time ordering, independent of the new helper bodies.
static void gbPushPair(const gbRegister& r) {
    gbWriteMemory(--SP.W, r.B.B1);
    gbWriteMemory(--SP.W, r.B.B0);
}
static void gbPopPair(gbRegister& r, bool af=false) {
    r.B.B0 = gbReadMemory(SP.W++);
    if (af) r.B.B0 &= 0xf0;
    r.B.B1 = gbReadMemory(SP.W++);
}
static void gbFetchWord(gbRegister& r, bool jump=false) {
    r.B.B0 = gbReadOpcode(PC.W++);
    if (jump) r.B.B1 = gbReadOpcode(PC.W);
    else r.B.B1 = gbReadOpcode(PC.W++);
}
static void gbRelativeJump() { PC.W += (s8)gbReadOpcode(PC.W)+1; }
#endif
extern "C" void PREF_draw(u32 op, unsigned start, int n, int pitch, int odd) {
    gbRegister tempRegister;
    u32* out = (u32*)0x300000;
    for (unsigned i = 0; i < 16; ++i)
        gbMemoryMap[i] = gbMemory + (i==15 ? 0xf000 : 0x10000 + odd + (15-i)*8192);
    for (int i = 0; i < n; ++i) {
        PC.W = 0x4000 + i*pitch;
        SP.W = start+i;
        AF.W = i*73;
        BC.W = 0xabcd ^ i;
        DE.W = 0xcdef + i;
        HL.W = 0xffff - i;
        IFF = i*19;
        trace = 0;
        clockTicks = 0;
        switch(op) {
""" + cases + """
        }
        *out++ = (u32(PC.W)<<16) | SP.W;
        *out++ = (u32(AF.W)<<16) | BC.W;
        *out++ = (u32(DE.W)<<16) | HL.W;
        *out++ = trace;
        *out++ = (u32(IFF)<<16) | clockTicks;
    }
}
}
"""
    return build_renderer(folder, code, None), groups


def main():
    with TemporaryDirectory() as tmp:
        (cpu, symbols), groups = build(Path(tmp))
    rng = random.Random(0x777)
    memory = rng.randbytes(0x30000)
    cases = 0

    def compare(op, start, n, pitch, odd, label=""):
        nonlocal cases
        results, counts = [], []
        for variant in ("ref_draw", "ppc_draw"):
            cpu.mem_write(VRAM, memory)
            cpu.mem_write(OUT-32, GUARD + bytes(n*20) + GUARD)
            cpu.reg_write(UC_PPC_REG_0+1, STACK)
            cpu.reg_write(UC_PPC_REG_LR, STOP)
            for reg, val in enumerate((op, start, n, pitch, odd), 3):
                cpu.reg_write(UC_PPC_REG_0+reg, val)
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
            assert cpu.mem_read(OUT-32, 32) == cpu.mem_read(OUT+n*20, 32) == GUARD
            results.append((cpu.mem_read(OUT, n*20), cpu.mem_read(VRAM, len(memory))))
        assert results[0] == results[1], (hex(op), hex(start), odd)
        cases += n
        if counts:
            print(f"GB {n} {label} C++ {counts[0]} -> PPC {counts[1]} instructions")

    for op, label in ((0xc5, "PUSH"), (0xf1, "POP AF"), (0xcd, "CALL"),
                      (0xc9, "RET"), (0xc3, "JP"), (0x18, "JR")):
        compare(op, 0xff82, 120, 1, 0, label)
    for odd in (0, 1):
        cpu.mem_write(INPUT, bytes(rng.randrange(4) == 0 for _ in range(65536)) if odd else bytes(65536))
        for op in groups:
            for start in (0, 0x8000):
                compare(op, start, 32768, 37, odd)
    print(f"PASS {cases} stack and branch cases, all SP addresses, bus events, RAM and cycle charges")


if __name__ == "__main__":
    main()
