"""Check 72 LR35902 opcodes, including (HL) and immediate read side effects."""
from pathlib import Path
import random
from tempfile import TemporaryDirectory

from unicorn import UC_HOOK_BLOCK
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_PC, UC_PPC_REG_LR
from gba_gb_render import GBA, GUARD, STACK, STOP, OUT, INPUT, build_renderer


def build(folder):
    ops = (GBA / "vba/gb/gbCodes.h").read_text()
    cases = ops[ops.index("#ifdef AG_VBA_PPC\n// The low"):ops.index(" case 0xc0:")]
    for op in range(0xc6, 0xff, 8):
        cases += ops[ops.index(f"#ifndef AG_VBA_PPC\n case 0x{op:x}:"):ops.index(f" case 0x{op+1:x}:")]
    code = """
#include "broadway.h"
#include "vba/gb/gb.h"
namespace PREF {
gbRegister AF, BC, DE, HL, PC;
u8 ZeroTable[256] = { 0x80 };
static u8 operand;
static u32 reads;
static u8 gbReadMemory(u16 addr) { reads += 0x10000 + addr; return operand; }
static u8 gbReadOpcode(u16 addr) { reads += 0x20000 + addr; return operand; }
#ifdef AG_VBA_PPC
#include "vba/gb/gbAluPpc.h"
#endif
extern "C" void PREF_draw(u32 n, u32 op, u32 carry, u32 stream) {
    u32* dest = (u32*)0x300000;
    const u8* src = (u8*)0x400000;
    gbRegister tempRegister;
    u8 tempValue;
    reads = 0;
    PC.W = 0xfffe;
    AF.W = 0x7ff0;
    for (u32 i = 0; i < n; ++i) {
        // Vary register sources independently in streams to check decode.
        if (stream) {
            op = *src++;
            BC.W = i;
            DE.W = i*37;
            HL.W = i*113;
            operand = i*7;
        } else {
            AF.W = (i & 0xff00) | 0xe0 | carry;
            BC.W = i << 8;
            operand = i;
        }
        switch(op) {
""" + cases + """
        }
        dest[i] = (u32(AF.W) << 16) | PC.W;
    }
    dest[n] = reads;
}
}
"""
    return build_renderer(folder, code, None)


def main():
    with TemporaryDirectory() as tmp:
        cpu, symbols = build(Path(tmp))
    rng = random.Random(0x35902)

    def compare(n, op, carry, stream=b"", label=""):
        if stream:
            cpu.mem_write(INPUT, stream)
        results, counts = [], []
        size = 4*(n+1)
        for name in ("ref_draw", "ppc_draw"):
            cpu.mem_write(OUT-32, GUARD + bytes(size) + GUARD)
            cpu.reg_write(UC_PPC_REG_0+1, STACK)
            cpu.reg_write(UC_PPC_REG_LR, STOP)
            for reg, arg in enumerate((n, op, carry, int(bool(stream))), 3):
                cpu.reg_write(UC_PPC_REG_0+reg, arg)
            total = 0

            def block(_cpu, _pc, length, _user):
                nonlocal total
                total += length//4

            if label:
                hook = cpu.hook_add(UC_HOOK_BLOCK, block)
                cpu.ctl_flush_tb()
            cpu.emu_start(symbols[name], STOP, count=100*n+500)
            if label:
                cpu.hook_del(hook)
                cpu.ctl_flush_tb()
                counts.append(total)
            assert cpu.reg_read(UC_PPC_REG_PC) == STOP
            assert cpu.mem_read(OUT-32, 32) == cpu.mem_read(OUT+size, 32) == GUARD
            results.append(cpu.mem_read(OUT, size))
        if results[0] != results[1]:
            i = next(j for j, (a, b) in enumerate(zip(*results)) if a != b) & ~3
            raise AssertionError((op, carry, i//4, results[0][i:i+4].hex(), results[1][i:i+4].hex()))
        if counts:
            print(f"GB {n} {label} opcodes, C++ {counts[0]} -> PPC {counts[1]} instructions")

    for op in range(0x80, 0xc0, 8):
        for carry in (0, 16):
            compare(65536, op, carry)
    for label, ops in (("arithmetic", list(range(0x80, 0xa0))),
                       ("logic", list(range(0xa0, 0xb8))),
                       ("mixed", list(range(0x80, 0xc0)) + list(range(0xc6, 0xff, 8)))):
        stream = bytes(ops + rng.choices(ops, k=2048-len(ops)))
        compare(len(stream), 0, 0, stream, label)
    print("PASS 1048576 operand/flag cases and 6144 chained GB ALU opcodes")


if __name__ == "__main__":
    main()
