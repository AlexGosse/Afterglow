"""Exercise A/X/Y counter loops at instruction and event boundaries and through wrap."""
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from snes_color import SNES, build_ppu, run

WRAPPER = """
#include "ag.h"
#include "index.c"
void *inputs[] = { &C };
void execute(U32 *out, U32 flags, U32 x, U32 y, I32 left, U32 pc, U32 fs)
{
    C.r = (Regs){flags >> 16, x, y, 0x1ff, 0, 0, 0, pc, flags & 255, flags >> 8 & 1};
    C.left = left;
    C.stp = 0;
    C.rd[0] = (U8 *)out;
    C.cost[0] = fs;
    cpu_run(&C);
    out[0] = C.left;
    out[1] = C.stp;
    out[2] = C.r.x;
    out[3] = C.r.y;
    out[4] = C.r.pc;
    out[5] = C.r.p;
    out[6] = C.r.a;
}
"""


def main():
    with TemporaryDirectory() as folder:
        tmp = Path(folder)
        ops = (SNES / "cpuops.h").read_text()
        targets = ", ".join(f"[0x{op}] = &&L{op}" for op in "CA 88 E8 C8 1A 3A D0 10 30 DB EA 54 44 E0 C0".split())
        start = ops.index("{ A16(0)")
        (tmp / "cpuops.h").write_text(ops[:start] + "{ " + targets + " }" + ops[ops.index(";", start):])
        sys = (SNES / "sys.c").read_text()
        cpu = (SNES / "cpu.c").read_text()
        (tmp / "index.c").write_text(sys[:sys.index("/* ----", sys.index("COLD void setFlags"))] +
                                     cpu[:cpu.index("static void cpu_go")])
        kernels = [build_ppu(tmp, portable, WRAPPER, "cpu_fast.S", ("execute",), "ag_snes_move")
                   for portable in (True, False)]
    cases = 0
    # Two index steps may wrap before CPX/CPY. Stop on both sides of
    # every instruction, with and without a compare or countdown.
    for mode, op, fs in product((0, 16, 32, 48, 304), (0xca, 0x88, 0xe8, 0xc8), (6, 8)):
        width = 1 if mode & 16 else 2
        mask = (1 << (8*width)) - 1
        step = fs + 6
        compare = 0xe0 if op in (0xca, 0xe8) else 0xc0
        for value, count in product((0, 1, mask, mask-1, mask//2), (1, 2)):
            for tail in (b"", bytes([compare]) + value.to_bytes(width, "little"),
                         bytes([compare]) + bytes(width) + bytes([0xd0, 253-count-width])):
                data = bytes(253) + bytes([op])*count + tail + bytes([0xdb]) + bytes(16)
                for stop in (step, step * 2, step * count + (width+1)*fs):
                    for left in (stop-1, stop, stop+1, 536):
                        args = mode | 0xc5, value, value, left, 253, fs
                        ref, fast = [run(k, "execute", args, data, (), False) for k in kernels]
                        assert ref[0] == fast[0], (op, args, tail, ref[0][:28], fast[0][:28])
                        cases += 1
    for flags, op, pc, fs in product((0, 16, 32, 48, 304), (0xca, 0x88, 0xe8, 0xc8), (252, 253), (6, 8)):
        data = bytearray(512)
        data[pc:pc+4] = bytes((op, 0xd0, 0xfd, 0xdb))
        mask = 255 if flags & 16 else 65535
        step = fs + 6
        pair = step + fs*2 + 6 + (6 if pc == 253 and flags == 304 else 0)
        for loops in (0, 1, 2, 3, 31, 128):
            value = (loops if op in (0xca, 0x88) else -loops) & mask
            x, y = (value, 83) if op in (0xca, 0xe8) else (83, value)
            end = (loops or 256)*pair - (pair - step - fs*2)
            for left in (step, pair, pair+1, pair+step, pair+step+1, 2*pair, 2*pair+1,
                         end-1, end, end+1):
                args = flags | 0x45, x, y, left, pc, fs
                measure = not flags and pc == 252 and fs == 6 and loops == 31 and left == end
                ref, fast = [run(k, "execute", args, bytes(data), (), measure) for k in kernels]
                assert ref[0] == fast[0], (op, args, ref[0][:28], fast[0][:28])
                if measure:
                    print(f"SNES {op:02x}/BNE 31 iterations, C {ref[1]}, PPC {fast[1]} instructions")
                    assert fast[1] < ref[1]
                cases += 1
    # Resume at the branch with Z clear or set. A NOP at the target also
    # exercises BNE -3 without triggering the register-only path.
    for flags, op, z in product((0, 16, 32, 48, 304), (0xca, 0x88, 0xe8, 0xc8, 0xea), (0, 2)):
        data = bytearray(512)
        data[255:259] = bytes((op, 0xd0, 0xfd, 0xdb))
        args = flags | 0xc5 | z, 3, 4, 536, 256, 8
        ref, fast = [run(k, "execute", args, bytes(data), (), False) for k in kernels]
        assert ref[0] == fast[0], (op, args)
        cases += 1
    counters = (0xca, 0x88, 0xe8, 0xc8, 0x1a, 0x3a)
    for flags, op, branch in product((0, 16, 32, 48, 304), counters, (0x10, 0x30, 0xd0)):
        data = bytearray(512)
        narrow = flags & (32 if op in (0x1a, 0x3a) else 16)
        mask = 255 if narrow else 65535
        dec = op in (0xca, 0x88, 0x3a)
        # The first value failing the branch when walking towards the sign/zero boundary.
        boundary = (0 if branch == 0xd0 else
                    ((mask + 1)//2 if (branch == 0x10) != dec else 0) - dec)
        for pc, fs in ((252, 6), (255, 8)):
            data[pc:pc+4] = bytes((op, branch, 0xfd, 0xdb))
            step = fs + 6
            pair = step + fs*2 + 6 + (6 if pc == 255 and flags == 304 else 0)
            for loops in (1, 2, 32, 33, 64, 128):
                value = (boundary + (loops if dec else -loops)) & mask
                a = (value | (0xa500 if narrow else 0)) if op in (0x1a, 0x3a) else 0x7654
                x = value if op in (0xca, 0xe8) else 0x55
                y = value if op in (0x88, 0xc8) else 0x27
                end = (loops-1)*pair + step + fs*2
                for left in (pair+1, 32*pair, 32*pair+1, 32*pair+step, 32*pair+step+1,
                             end-1, end, end+1):
                    args = flags | 0x45 | (a << 16), x, y, left, pc, fs
                    measure = not flags and pc == 252 and loops == 128 and left == end
                    ref, fast = [run(k, "execute", args, bytes(data), (), measure) for k in kernels]
                    assert ref[0] == fast[0], (op, branch, args, ref[0][:28], fast[0][:28])
                    if measure:
                        print(f"SNES {op:02x}/{branch:02x} 128 pairs, C {ref[1]}, PPC {fast[1]}")
                        assert fast[1] < ref[1]
                    cases += 1
            # Resume directly at the branch, including inconsistent incoming N and Z.
            for status, value in product((0, 2, 128, 130), (0, mask, mask >> 1, (mask+1)//2)):
                args = flags | status | (value << 16), value & 255, value & 255, 523, pc+1, fs
                ref, fast = [run(k, "execute", args, bytes(data), (), False) for k in kernels]
                assert ref[0] == fast[0], (op, branch, args, ref[0][:28], fast[0][:28])
                cases += 1
    print(f"PASS {cases} SNES counter loop comparisons")


if __name__ == "__main__":
    main()
