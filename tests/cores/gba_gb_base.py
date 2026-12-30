"""Compare the complete Game Boy opcode switches, including memory and interrupt state."""
import random
from pathlib import Path
from tempfile import TemporaryDirectory

from unicorn import UC_HOOK_BLOCK
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_PC, UC_PPC_REG_LR
from gba_gb_render import GBA, GUARD, INPUT, OUT, STACK, STOP, VRAM, build_renderer


def build(folder):
    gb = (GBA / "vba/gb/GB.cpp").read_text()
    code = """
#include "broadway.h"
#include "vba/gb/gb.h"
namespace PREF {
gbRegister AF, BC, DE, HL, SP, PC;
u16 IFF;
static u8 register_IE, register_IF;
static int clockTicks, gbSpeed, gbCgbMode;
static bool breakpoint, gbSystemMessage;
static u32 trace;
static u8* gbMemoryMap[16];
#define gbCheatMap ((bool*)0x400000)
#define gbMemory ((u8*)0x500000)
#define systemMessage(...) __builtin_trap()
enum { GB_OAM_BUG_WRITE = 1, GB_OAM_BUG_READ_INC, GB_OAM_BUG_READ };
static void gbOamBugAccess(u16 address, int type, int cycle) {
    trace = trace*257 + (u32(address)<<8) + type*4 + cycle;
}
static void gbSpeedSwitch() { ++trace; gbSpeed ^= 1; }
static void bus(u16 address, u8 data) {
    trace = trace*37 + address + (u32(PC.W)<<16);
    trace = trace*37 + data + AF.W + BC.W + DE.W + HL.W + SP.W;
}
static bool ordinary(u16 a) {
    return (a >= 0xc000 && a < 0xe000) || (a >= 0xff80 && a < 0xffff);
}
static __attribute__((noinline)) u8 gbReadOpcode(u16 address) {
    if (gbCheatMap[address] || (address >= 0x8000 && !ordinary(address))) bus(address, 0x81);
    return gbMemoryMap[address>>12][address&4095] ^ (gbCheatMap[address] ? 0xac : 0);
}
static __attribute__((noinline)) u8 gbReadMemory(u16 a) {
    if (gbCheatMap[a] || (a >= 0x8000 && !ordinary(a))) bus(a, 0x89);
    return gbMemoryMap[a>>12][a&4095] ^ (gbCheatMap[a] ? 0x74 : 0);
}
static __attribute__((noinline)) void gbWriteMemory(u16 a, u8 v) {
    if (!ordinary(a)) bus(a, v);
    gbMemoryMap[a>>12][a&4095] = v;
}
static u8 ZeroTable[256] = {128};
""" + gb[gb.index("u16 DAATable[]"):gb.index("u8 ZeroTable[256]")] + """
#ifdef AG_VBA_PPC
#include "vba/gb/gbAluPpc.h"
#include "vba/gb/gbBasePpc.h"
#endif
""" + gb[gb.index("#ifdef AG_VBA_PPC\nstatic inline u16 gbReadPairPpc"):
         gb.index('#ifdef AG_VBA_PPC\n#include "gbBasePpc.h"')] + """
static __attribute__((noinline)) void step(u32& opcode, u8 rmwValue) {
    gbRegister tempRegister;
    u8 tempValue;
    s8 offset;
    switch (opcode & 255) {
        case 0xcb:
            switch(opcode >> 8) {
#include "vba/gb/gbCodesCB.h"
            }
            break;
#include "vba/gb/gbCodes.h"
    }
}
extern "C" void PREF_draw(unsigned n) {
    const u16* in = (u16*)0x600000;
    u32* out = (u32*)0x300000;
    for (unsigned i = 0; i < 16; ++i)
        gbMemoryMap[i] = gbMemory + (i==15 ? 0xf000 : 0x10000 + (15-i)*8192);
    for (unsigned i = 0; i < n; ++i) {
        u32 op = *in++;
        PC.W = *in++;
        SP.W = *in++;
        AF.W = *in++;
        BC.W = *in++;
        DE.W = *in++;
        HL.W = *in++;
        IFF = *in++;
        register_IE = *in++;
        register_IF = *in++;
        gbCgbMode = i & 1;
        gbSpeed = i >> 1 & 1;
        gbMemory[0xff4d] = i >> 2;
        trace = 0;
        clockTicks = 0;
        breakpoint = false;
        step(op, i);
        *out++ = (u32(PC.W)<<16) | SP.W;
        *out++ = (u32(AF.W)<<16) | BC.W;
        *out++ = (u32(DE.W)<<16) | HL.W;
        *out++ = trace;
        *out++ = (u32(IFF)<<16) | clockTicks;
        *out++ = (op<<16) | (gbMemory[0xff4d]<<8) | (gbSpeed<<1) | breakpoint;
    }
}
}
"""
    return build_renderer(folder, code, None)


def main():
    rng = random.Random(45902)
    with TemporaryDirectory() as tmp:
        cpu, symbols = build(Path(tmp))
    memory = rng.randbytes(0x30000)
    total_cases = 0

    def compare(ops, label="", exhaustive=False):
        nonlocal total_cases
        size = 24*len(ops)
        data = bytearray(rng.randbytes(20*len(ops)))
        for i, op in enumerate(ops):
            pos = i*20
            data[pos:pos+2] = op.to_bytes(2, "big")
            if exhaustive:
                data[pos+6:pos+8] = (i<<2).to_bytes(2, "big")
            if label:
                data[pos+2:pos+4] = (0x4000+i).to_bytes(2, "big")
                data[pos+4:pos+6] = (0xff82+i%120).to_bytes(2, "big")
                if label == "WRAM indirect LD":
                    for reg in (8, 10, 12):
                        data[pos+reg:pos+reg+2] = (0xc000+i).to_bytes(2, "big")
        cpu.mem_write(0x600000, bytes(data))
        results, counts = [], []
        for variant in ("ref_draw", "ppc_draw"):
            cpu.mem_write(VRAM, memory)
            cpu.mem_write(OUT-32, GUARD + bytes(size) + GUARD)
            cpu.reg_write(UC_PPC_REG_0+1, STACK)
            cpu.reg_write(UC_PPC_REG_LR, STOP)
            cpu.reg_write(UC_PPC_REG_0+3, len(ops))
            total = 0

            def block(_cpu, _pc, length, _user):
                nonlocal total
                total += length//4

            if label:
                hook = cpu.hook_add(UC_HOOK_BLOCK, block)
                cpu.ctl_flush_tb()
            cpu.emu_start(symbols[variant], STOP, count=400*len(ops)+500)
            if label:
                cpu.hook_del(hook)
                cpu.ctl_flush_tb()
                counts.append(total)
            assert cpu.reg_read(UC_PPC_REG_PC) == STOP
            assert cpu.mem_read(OUT-32, 32) == cpu.mem_read(OUT+size, 32) == GUARD
            results.append((cpu.mem_read(OUT, size), cpu.mem_read(VRAM, len(memory))))
        if results[0][0] != results[1][0]:
            i = next(i for i, (a, b) in enumerate(zip(results[0][0], results[1][0])) if a != b)//24
            raise AssertionError((i, hex(ops[i]), data[i*20:i*20+20].hex(),
                                  *(r[0][i*24:i*24+24].hex() for r in results)))
        assert results[0][1] == results[1][1]
        total_cases += len(ops)
        if counts:
            print(f"GB full switch {label}, C++ {counts[0]} -> PPC {counts[1]} instructions")

    all_ops = list(range(256)) + [0xcb | i<<8 for i in range(256)]
    compare([0x27]*16384, exhaustive=True)
    for label, ops in (("immediate LD", range(6, 64, 8)), ("indirect LD", range(2, 64, 8)),
                       ("WRAM indirect LD", range(2, 64, 8)),
                       ("all LD", [i for i in range(64, 128) if i != 0x76]),
                       ("mixed", all_ops)):
        compare(rng.choices(ops, k=2048), label)
    for masked in (False, True):
        if masked:
            cpu.mem_write(INPUT, bytes(rng.randrange(4) == 0 for _ in range(65536)))
        for _ in range(8):
            stream = all_ops * 32
            rng.shuffle(stream)
            compare(stream)
    print(f"PASS {total_cases} full-switch cases, all base and CB entries, hooks, flags, RAM and clocks")


if __name__ == "__main__":
    main()
