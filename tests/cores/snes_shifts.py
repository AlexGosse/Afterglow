"""Differential 65C816 shifts and read-modify-write opcodes, bus ordering and event cuts."""
from itertools import product
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from snes_color import SNES, build_ppu, run

ACC = (0x0a, 0x2a, 0x4a, 0x6a)
# ASL, ROL, LSR, ROR, DEC and INC across direct, absolute and indexed modes.
MEM = tuple(base + mode for base in (0, 32, 64, 96, 192, 224) for mode in (6, 14, 22, 30))
WRAPPER = """
#include "ag.h"
#include "dispatch.c"
static U8 program[8192];
#ifdef TARGET_FEATURE
U32 fastEnabled;
void *inputs[] = {program, &fastEnabled};
#else
void *inputs[] = {program};
#endif
static U8 *ram;
static U32 *trace;
static U32 readSlow(U32 at) {
    *trace++ = at; *trace++ = C.left;
    C.left -= 12;
    return ram[at & 65535];
}
static void writeSlow(U32 at, U32 val) {
    *trace++ = at | val << 24; *trace++ = C.left;
    C.left -= 8;
    ram[at & 65535] = val;
}
void execute(U8 *out, U32 flags, U32 a, U32 x, U32 d, I32 left, U32 slow)
{
    ram = out;
    trace = (U32 *)(out + 65536);
    C.r = (Regs){a, x, x ^ 0x45, 0x1ff, d, 0, 0x10000, 0, flags & 255, flags >> 8};
    C.left = left;
    C.stp = 0;
    C.low = ram;
    C.lowSize = slow ? 0 : 8192;
    C.rdSlow = readSlow;
    C.wrSlow = writeSlow;
    for (int i = 0; i < 8; i++) {
        C.rd[i] = slow & 1 ? NULL : ram + i*8192;
        C.wr[i] = slow & 2 ? NULL : ram + i*8192;
        C.cost[i] = 8;
    }
    C.rd[8] = program;
    C.cost[8] = 6;
    cpu_run(&C);
    *trace++ = C.left;
    *trace++ = C.stp;
    for (unsigned i = 0; i < sizeof(C.r); ++i)
        ((U8 *)trace)[i] = ((const U8 *)&C.r)[i];
}
"""


def build_dispatch(opcodes, feature, wrapper=WRAPPER):
    with TemporaryDirectory() as folder:
        tmp = Path(folder)
        ops = (SNES / "cpuops.h").read_text()
        start = ops.index("{ A16(0)")
        targets = ", ".join(f"[0x{op:02X}] = &&L{op:02X}" for op in (*opcodes, 0xdb))
        (tmp / "cpuops.h").write_text(ops[:start] + "{ " + targets + " }" + ops[ops.index(";", start):])
        sys = (SNES / "sys.c").read_text()
        cpu = (SNES / "cpu.c").read_text()
        (tmp / "dispatch.c").write_text(sys[:sys.index("/* ----", sys.index("COLD void setFlags"))] +
                                      cpu[:cpu.index("static void cpu_go")])
        wrapper = wrapper.replace("TARGET_FEATURE", feature)
        # Branch handlers in reduced opcode tables still call the production idle poller.
        return [build_ppu(tmp, portable, wrapper, "cpu_fast.S", ("execute",), "fastEnabled")
                for portable in (True, False)]


def main():
    kernels = build_dispatch(ACC + MEM, "PPC_SHIFT")
    rng = Random(65816)
    data = rng.randbytes(65536) + bytes(128)
    cases = 0

    def compare(program, flags, a, x=0, d=0, left=10000, slow=0, measure=False):
        nonlocal cases
        args = flags, a, x, d, left, slow
        ref, fast = [run(k, "execute", args, data, (program + b"\xdb",), measure) for k in kernels]
        assert ref[0] == fast[0], (args, program[:12], ref[0][-128:], fast[0][-128:])
        cases += 1
        if measure:
            width = next((i for i, op in enumerate(program) if op != program[0]), len(program))
            print(f"{program[0]:02x} flags {flags:02x}, {len(program)} shifts in runs of {width}: "
                  f"{ref[1]} -> {fast[1]}")
            assert fast[1] < ref[1]

    for width, carry in product((0, 16, 32, 48, 304), (0, 1)):
        flags = width | 0xcc | carry
        if not carry and not width & 16:
            for repeats in (1, 2, 4):
                chain = b"".join(bytes([op])*repeats for op in ACC)*(128//repeats)
                compare(chain, flags, 0x95a5, measure=True)
        for op in ACC:
            for a in (0, 1, 0x7f, 0x80, 0x7fff, 0x8000, 0xff00, 0xffff, 0xa55a):
                for left in (1, 12, 13, 24, 25, 97, 204, 205, 256):
                    compare(bytes([op])*17 + bytes(ACC), flags, a, left=left)
            if not carry and not width & 16:
                compare(bytes([op])*512, flags, 0x95a5, measure=True)
        for op in MEM:
            for at, x, slow in product((0, 0x1fff, 0x7fff, 0xffff), (0, 0xfd), range(4)):
                code = bytes([op, at & 255]) + (bytes([at >> 8]) if op & 8 else b"")
                compare(code, flags, 0xabcd, x, at & 0xff00, slow=slow)
        for _ in range(40):
            code = bytes(rng.choice(ACC) for _ in range(128))
            compare(code, flags, rng.getrandbits(16), left=rng.randrange(1, 1537))
            # Leave the accumulator loop through a memory rotate that consumes its carry.
            at = rng.randrange(0, 8192)
            code = code[:3] + bytes([0x6e, at & 255, at >> 8]) + code[3:7]
            compare(code, flags, rng.getrandbits(16), slow=rng.randrange(4))
    print(f"PASS {cases} SNES shifts, rotates, INC/DEC, flags, memory, bus trace and clocks")


if __name__ == "__main__":
    main()
