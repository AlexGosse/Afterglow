"""65C816 load/branch waits, mirrored HBlank status, and ordinary memory."""
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from snes_color import SNES, build_ppu, run


WRAPPER = """
#include "ag.h"
#include "poll.c"
static Cpu aux;
static U8 code[8192], values[8192];
void *inputs[] = { code };
static U32 trace;
static U32 readSlow(U32 addr) {
    trace = 31*trace + addr + C.left;
    C.left -= 6;
    return 0;
}
void poll(U32 *out, U32 flags, U32 d, U32 bank, U32 address, U32 len, U32 at, I32 left) {
    Cpu *c = (flags & 1) ? &aux : &C;
    c->rd[address >> 13] = (flags & 2) ? NULL : values;
    c->cost[address >> 13] = (flags & 4) ? 12 : 8;
    c->at = at;
    c->left = left;
    *out = idleLoop(c, code, code + len, d, bank, flags & 8 ? 6 : 8, flags & 32, flags & 16);
}
void execute(U32 *out, U32 flags, U32 at, I32 left, U32 slow) {
    C.r = (Regs){0x4567, 0, 0, 0x1ff, 0, 0, 0x10000, 0, flags & 255, flags >> 8};
    C.at = at; C.left = left; C.stp = 0; trace = 0;
    C.rd[8] = code; C.cost[8] = 6; C.rdSlow = readSlow;
    for (int i=0; i<8; i++) {
        C.rd[i] = slow ? NULL : values;
        C.cost[i] = 8;
    }
    C.low = values;
    C.lowSize = slow ? 0 : 8192;
    cpu_run(&C);
    out[0] = C.left; out[1] = C.stp; out[2] = trace;
    for (unsigned i=0; i<sizeof(C.r); i++)
        ((U8 *)(out+3))[i] = ((const U8 *)&C.r)[i];
}
"""


def main():
    with TemporaryDirectory() as folder:
        tmp = Path(folder)
        ops = (SNES / "cpuops.h").read_text()
        targets = ", ".join(f"[0x{op}] = &&L{op}" for op in "A4 A5 A6 AC AD AE AF 29 F0 80 DB".split())
        start = ops.index("{ A16(0)")
        (tmp / "cpuops.h").write_text(ops[:start] + "{ " + targets + " }" + ops[ops.index(";", start):])
        sys = (SNES / "sys.c").read_text()
        cpu = (SNES / "cpu.c").read_text()
        (tmp / "poll.c").write_text(sys[:sys.index("/* ----", sys.index("COLD void setFlags"))] +
                                    cpu[:cpu.index("static void cpu_go")])
        kernels = [build_ppu(tmp, portable, WRAPPER, "cpu_fast.S", ("poll", "execute"), "ag_snes_poll")
                   for portable in (True, False)]
    cases = 0
    totals = [0, 0]
    for op in (0xa4, 0xa5, 0xa6, 0xac, 0xad, 0xae, 0xaf):
        n = 3 if op == 0xaf else 2 if op & 8 else 1
        for addr, mode in product((0, 0x1ffe, 0x1fff, 0x4212, 0xffff, 0x014212, 0x404212,
                                   0x804212, 0xbf4212, 0xff4212, 0xffffff), range(64)):
            if n == 1 and addr > 65535:
                continue
            d = (addr - 0x81) & 65535 if n == 1 else 0x100
            bank = addr & 0xff0000
            operand = bytes([0x81]) if n == 1 else addr.to_bytes(3, "little")[:n]
            code = bytes([op]) + operand + bytes((0xf0, 253-n))
            for at, left in ((1096, 50), (1104, 8), (1104, 9)) if (addr & 0x40ffff) == 0x4212 else ((536, 20),):
                args = mode, d, bank, addr, len(code), at, left
                ref, fast = [run(k, "poll", args, bytes(4), (code,), False) for k in kernels]
                assert ref[0] == fast[0], (code, args, ref[0], fast[0])
                cases += 1
        for mode, addr, slow in product((0, 16, 32, 48, 304), (0x42, 0x1fff, 0x4212), (0, 1)):
            if n == 1 and addr > 255:
                continue
            for extra in (b"", b"\x29\xff" if mode & 32 else b"\x29\xff\xff"):
                code = bytes([op]) + addr.to_bytes(n, "little") + extra
                code += bytes((0xf0, 254-len(code), 0xdb))
                for left in (1, 30, 42, 50, 79, 100, 536):
                    args = mode, 1104, left, slow
                    measure = left == 536 and not extra
                    ref, fast = [run(k, "execute", args, bytes(52), (code,), measure) for k in kernels]
                    assert ref[0] == fast[0], (code, args, ref[0], fast[0])
                    if measure:
                        totals[0] += ref[1]
                        totals[1] += fast[1]
                    cases += 1
    print(f"PASS {cases} SNES polling cases. Mixed dispatch C {totals[0]}, PPC {totals[1]}")
    assert totals[1] < totals[0]


if __name__ == "__main__":
    main()
