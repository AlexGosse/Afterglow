"""Check Game Boy CB opcodes and base shifts, steps, adds and loads."""
from pathlib import Path
import random
from tempfile import TemporaryDirectory

from unicorn import UC_HOOK_BLOCK
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_PC, UC_PPC_REG_LR
from gba_gb_render import GBA, GUARD, STACK, STOP, OUT, INPUT, build_renderer


STEPS = [4+8*i+j for i in range(8) for j in (0, 1)]
ADDS = [9+16*i for i in range(4)] + [0xe8, 0xf8]
ROTATES = [7+8*i for i in range(4)]
LOADS = [op for op in range(0x40, 0x80) if op != 0x76]


def build(folder, regular=False):
    if regular:
        src = (GBA / "vba/gb/gbCodes.h").read_text()
        cases = []
        for op in STEPS + ADDS + ROTATES:
            start = src.index(f" case 0x{op:02x}:")
            cases.append(src[start:src.index("   break;", start)] + "   break;\n")
        ops = "".join(cases)
        if regular in ("loads", "combined"):
            ops = (ops if regular == "combined" else "") + src[
                src.index("#ifdef AG_VBA_PPC\n// Register-to-register"):
                src.index("#ifdef AG_VBA_PPC\n// The low")]
            # HALT is checked with the interrupt cases in gba_gb_base.py.
            ops = ops[:ops.index(" case 0x76:")] + ops[ops.index("#ifndef AG_VBA_PPC\n case 0x77:"):]
    else:
        src = (GBA / "vba/gb/gbCodesCB.h").read_text()
        ops = src[:src.index(" default:")]
    code = """
#include "broadway.h"
#include "vba/gb/gb.h"
namespace PREF {
gbRegister AF, BC, DE, HL, SP, PC;
u16 IFF;
u8 register_IE, register_IF;
u8 ZeroTable[256] = { 0x80 };
static u8 memory;
static u32 event;
static u8 gbReadMemory(u16 addr) {
    event += 0x10000 + addr;
    return memory;
}
static u8 gbReadOpcode(u16 addr) { return gbReadMemory(addr); }
static void gbWriteMemory(u16 addr, u8 v) {
    event += (u32(addr) << 16) | (AF.B.B0 << 8) | v;
    memory = v;
}
#ifdef AG_VBA_PPC
#include "vba/gb/gbAluPpc.h"
#endif
// Keep synthetic input initialization and output tracing outside dispatch.
static __attribute__((noinline)) void execute(u8 op, u8 rmwValue) {
    gbRegister tempRegister;
    u8 tempValue;
    s8 offset;
    switch(op) {
""" + ops + """
    }
}
extern "C" void PREF_draw(u32 n, u32 stream, u32 first) {
    u32* out = (u32*)0x300000;
    const u8* src = (u8*)0x400000;
    AF.W = 0x7f10;
    BC.W = 0xabcd;
    DE.W = 0x3152;
    HL.W = 0x8f00;
    SP.W = 0xffcb;
    PC.W = 0xfffe;
    memory = 0xe7;
    for (u32 i = 0; i < n; ++i) {
        event = 0;
        u8 op = stream ? src[i] : first + (i >> 9);
        u8 rmwValue = memory;
        if (!stream) {
            u8 v = i;
            AF.W = (v << 8) | (i & 256 ? 0xff : 0xe0);
            // Different offsets exercise all byte values independently.
            BC.W = (v << 8) | (v ^ 0xab);
            DE.W = ((v ^ 0x45) << 8) | (v ^ 0xf3);
            HL.W = ((v ^ 0x37) << 8) | (v ^ 0xed);
            memory = v;
            rmwValue = v ^ 0x72;
#ifdef REGULAR
            op = first;
            SP.W = i;
            HL.W = i*31;
            memory = i >> 8;
#endif
        }
        execute(op, rmwValue);
        *out++ = (u32(AF.W) << 16) | BC.W;
        *out++ = (u32(DE.W) << 16) | HL.W;
        *out++ = event;
        *out++ = memory;
#ifdef REGULAR
        *out++ = (u32(PC.W) << 16) | SP.W;
#endif
    }
}
}
"""
    if regular:
        code = "#define REGULAR\n" + code
    return build_renderer(folder, code, None)


def check(regular):
    with TemporaryDirectory() as tmp:
        cpu, symbols = build(Path(tmp), regular)
    rng = random.Random(0xcb)
    stride = 20 if regular else 16

    def compare(n, first=0, stream=b"", label=""):
        if stream:
            cpu.mem_write(INPUT, stream)
        size = n*stride
        results, counts = [], []
        for variant in ("ref_draw", "ppc_draw"):
            cpu.mem_write(OUT-32, GUARD + bytes(size) + GUARD)
            cpu.reg_write(UC_PPC_REG_0+1, STACK)
            cpu.reg_write(UC_PPC_REG_LR, STOP)
            for reg, val in enumerate((n, int(bool(stream)), first), 3):
                cpu.reg_write(UC_PPC_REG_0+reg, val)
            total = 0

            def block(_cpu, _pc, length, _user):
                nonlocal total
                total += length//4

            if label:
                hook = cpu.hook_add(UC_HOOK_BLOCK, block)
                cpu.ctl_flush_tb()
            cpu.emu_start(symbols[variant], STOP, count=150*n+500)
            if label:
                cpu.hook_del(hook)
                cpu.ctl_flush_tb()
                counts.append(total)
            assert cpu.reg_read(UC_PPC_REG_PC) == STOP
            assert cpu.mem_read(OUT-32, 32) == cpu.mem_read(OUT+size, 32) == GUARD
            results.append(cpu.mem_read(OUT, size))
        if results[0] != results[1]:
            i = next(j for j, (a, b) in enumerate(zip(*results)) if a != b)
            i -= i % stride
            op = stream[i//stride] if stream else first if regular else first + i//8192
            raise AssertionError((hex(op), i//stride, results[0][i:i+stride].hex(), results[1][i:i+stride].hex()))
        if counts:
            print(f"GB {n} {label} operations, C++ {counts[0]} -> PPC {counts[1]} instructions")

    if regular == "combined":
        compare(2048, stream=bytes(rng.choices(LOADS + STEPS + ADDS + ROTATES, k=2048)), label="combined")
        return
    if regular == "loads":
        for op in LOADS:
            compare(512, op)
        for label, group in (("register LD", [op for op in LOADS if op & 7 != 6 and op >> 3 != 14]),
                             ("(HL) LD", [op for op in LOADS if op & 7 == 6 or op >> 3 == 14]),
                             ("all LD", LOADS)):
            compare(2048, stream=bytes(rng.choices(group, k=2048)), label=label)
        print("PASS 63 LD opcodes, 32256 input cases and 6144 chained operations")
        return
    if regular:
        for op in STEPS + ADDS + ROTATES:
            compare(65536 if op in ADDS else 512, op)
        for label, group in (("INC/DEC", STEPS), ("16-bit ADD", ADDS), ("rotate A", ROTATES),
                             ("mixed", STEPS + ADDS + ROTATES)):
            compare(2048, stream=bytes(rng.choices(group, k=2048)), label=label)
        print("PASS 26 base opcodes, 403456 input cases and 8192 chained operations")
        return
    for first in range(0, 256, 32):
        compare(32*512, first)
    for label, start, stop in (("rotate", 0, 64), ("test", 64, 128),
                               ("modify", 128, 256), ("mixed", 0, 256)):
        compare(2048, stream=bytes(rng.choices(range(start, stop), k=2048)), label="CB "+label)
    print("PASS all 256 CB opcodes, 131072 byte/flag cases, 8192 chained operations and bus events")


def main():
    check(False)
    check(True)
    check("loads")
    check("combined")


if __name__ == "__main__":
    main()
