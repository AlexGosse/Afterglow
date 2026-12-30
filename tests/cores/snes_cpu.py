"""Compare 65C816 MVN/MVP through all five real instruction dispatchers."""
from itertools import product
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from snes_color import SNES, build_ppu, run

WRAPPERS = """
#include "ag.h"
#include "move.c"
void *inputs[] = { &C };
static U8 *ram;
static U32 slowRead(U32 at) { C.left -= 12; return ram[at & 65535]; }
static void slowWrite(U32 at, U32 v) { C.left -= 8; ram[at & 65535] = v; }
void execute(U8 *out, U32 flags, U32 n, U32 x, U32 y, I32 left, U32 slow)
{
    ram = out;
    C.r = (Regs){n, x, y, 0x1ff, 0, 0, 0, 256, flags & 255, flags >> 8};
    C.left = left;
    C.stp = 0;
    C.rd[0] = ram;
    C.cost[0] = 6;
    C.rdSlow = slowRead;
    C.wrSlow = slowWrite;
    for (int i = 0; i < 8; i++) {
        C.rd[8+i] = slow & 1 ? NULL : ram + i*8192;
        C.wr[16+i] = slow & 2 ? NULL : ram + i*8192;
        C.cost[8+i] = i & 1 ? 6 : 8;
        C.cost[16+i] = i & 1 ? 12 : 8;
    }
    cpu_run(&C);
    U32 *state = (U32 *)(out + 65536);
    state[0] = C.left;
    state[1] = C.stp;
    for (unsigned i = 0; i < sizeof(Regs); i++)
        out[65544+i] = ((const U8 *)&C.r)[i];
}
"""


def isolate(tmp):
    # Keep the actual dispatcher and width specializations. Unrelated opcode
    # handlers make LLVM optimize five very large indirect branch graphs.
    ops = (SNES / "cpuops.h").read_text()
    table = ops.index("static const void *const tab")
    ops = (ops[:table] + "static const void *const tab[256] = { [0x44] = &&L44,"
           " [0x54] = &&L54, [0xdb] = &&LDB };\n" + ops[ops.index("Regs *const r"):])
    ops = (ops[:ops.index("ALU(ORA,")] + "\n" +
           ops[ops.index("#ifdef PPC_BLOCK_MOVE"):ops.index("OP(00)")] + ops[ops.index("OP(DB)"):])
    (tmp / "cpuops.h").write_text(ops)
    sys = (SNES / "sys.c").read_text()
    cpu = (SNES / "cpu.c").read_text()
    (tmp / "move.c").write_text(sys[:sys.index("COLD U32 decimal")] +
                                cpu[:cpu.index("static void cpu_go")])


def main():
    with TemporaryDirectory() as tmp:
        isolate(Path(tmp))
        kernels = [build_ppu(Path(tmp), portable, WRAPPERS, "cpu_fast.S",
                             ("execute",), "ag_snes_move") for portable in (True, False)]
    rng = Random(816)
    data = bytearray(rng.randbytes(65536) + bytes(48))
    cases = 0
    for flags, op in product((0, 16, 32, 48, 304), (0x54, 0x44)):
        flags |= 0xc7
        mask = 255 if flags & 16 else 65535
        data[256:260] = bytes((op, 2, 1, 0xdb))
        for x, y, n, left, slow in (
                (80, 160, 63, 64*46, 0), (80, 100, 0, 1, 0),
                (80, 160, 255, 46, 0), (80, 160, 65535, 47, 0),
                (80, 81, 12, 800, 0), (81, 80, 12, 800, 0),
                (8190, 16385, 17, 500, 0), (8193, 16382, 17, 500, 0),
                (0, 65535, 300, 10000, 0), (65535, 0, 300, 10000, 0),
                (12, 80, 7, 300, 1), (12, 80, 7, 300, 2), (12, 80, 7, 300, 3),
                (32, 256, 5, 300, 0)):
            data[32] = 0xdb  # STP if a move overwrites its own opcode.
            args = flags, n, x & mask, y & mask, left, slow
            measure = flags == 0xc7 and n == 63
            ref, asm = [run(k, "execute", args, bytes(data), (), measure) for k in kernels]
            assert ref[0] == asm[0], (op, args, ref[0][-48:], asm[0][-48:])
            if measure:
                print(f"SNES opcode {op:02x}, 64 bytes: C {ref[1]}, PPC {asm[1]} instructions")
                assert asm[1] < ref[1]
            cases += 1
    print(f"PASS {cases} SNES block moves, memory, registers, clocks and ABI")


if __name__ == "__main__":
    main()
