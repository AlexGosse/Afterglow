"""Check 65C816 ADC/SBC results and flags through the actual immediate opcodes."""
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from snes_color import SNES, build_ppu, run

WRAPPER = """
#include "ag.h"
#include "alu.c"
static U8 program[8192];
void *inputs[] = { program };
void chain(U32 *out, U32 flags, U32 length)
{
    C.rd[0] = program;
    C.cost[0] = 6;
    C.r.p = flags;
    C.r.e = 0;
    C.r.a = 0x5a55;
    C.r.pc = 0;
    C.left = length * 6;
    cpu_run(&C);
    out[0] = C.r.a | C.r.p << 16;
    out[1] = C.r.pc;
}
void alu(U32 *out, U32 flags, U32 op, U32 first, U32 n, U32 stride)
{
    C.rd[0] = program;
    C.cost[0] = 6;
    program[0] = op;
    program[flags & F_M ? 2 : 3] = 0xdb;
    for (U32 i = 0; i < n; i++, first += stride) {
        C.r.p = flags & 255;
        C.r.e = flags >> 8;
        C.r.a = first >> 16;
        C.r.pc = 0;
        C.left = flags & F_M ? 12 : 18;
        program[1] = first;
        if (!(flags & F_M))
            program[2] = first >> 8;
        cpu_run(&C);
        out[i] = C.r.a | C.r.p << 16 | C.r.pc << 24;
    }
}
"""


def main():
    with TemporaryDirectory() as folder:
        tmp = Path(folder)
        ops = (SNES / "cpuops.h").read_text()
        start = ops.index("{ A16(0)")
        targets = "{ [0x69] = &&L69, [0xe9] = &&LE9, [0xdb] = &&LDB }"
        (tmp / "cpuops.h").write_text(ops[:start] + targets + ops[ops.index(";", start):])
        sys = (SNES / "sys.c").read_text()
        cpu = (SNES / "cpu.c").read_text()
        (tmp / "alu.c").write_text(sys[:sys.index("/* ----", sys.index("COLD void setFlags"))] +
                                   cpu[:cpu.index("static void cpu_go")])
        kernels = [build_ppu(tmp, portable, WRAPPER, "cpu_fast.S", ("alu", "chain"), "ag_snes_decimal")
                   for portable in (True, False)]
    cases = 0

    def compare(flags, op, first, n, stride, measure=False):
        nonlocal cases
        args = flags, op, first, n, stride
        ref, fast = [run(k, "alu", args, bytes(n*4), (), measure) for k in kernels]
        if ref[0] != fast[0]:
            j = next(i for i, (a, b) in enumerate(zip(ref[0], fast[0])) if a != b) & ~3
            raise AssertionError((args, hex((first + stride*(j//4)) & 0xffffffff),
                                  ref[0][j:j+4].hex(), fast[0][j:j+4].hex()))
        if measure:
            print(f"SNES {op:02x} flags {flags:02x}, {n} operations, C {ref[1]}, PPC {fast[1]} instructions")
            if flags & 8:
                assert fast[1] < ref[1]
        cases += n

    rng = Random(650816)
    for op in (0x69, 0xe9):
        for carry in (0, 1):
            for a in range(256):
                compare(0xec | carry, op, (0x5a00 | a) << 16, 256, 1)
            for width in (0, 16, 32, 48, 304):
                for decimal in (0, 8):
                    flags = width | decimal | carry
                    compare(flags, op, 0, 512, rng.getrandbits(32) | 1, not carry and width in (0, 32))
                    for first in (0x7fff0001, 0x80008000, 0x99990001, 0xffff0000, 0xffffffff):
                        compare(flags, op, first, 256, 0x10001)
    for flags in (0, 8, 32, 40):
        width = 1 if flags & 32 else 2
        code = b"".join(bytes([rng.choice((0x69, 0xe9))]) + rng.randbytes(width) for _ in range(512))
        ref, fast = [run(k, "chain", (flags, len(code)), bytes(8), (code + b"\xdb",), True)
                     for k in kernels]
        assert ref[0] == fast[0] and int.from_bytes(ref[0][4:], "big") == len(code)
        print(f"SNES 512 chained ADC/SBC flags {flags:02x}, C {ref[1]}, PPC {fast[1]} instructions")
    print(f"PASS {cases} SNES ADC/SBC comparisons")


if __name__ == "__main__":
    main()
