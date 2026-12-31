"""Check all 65C816 short branches including emulation-mode page clocks."""
from itertools import product

from snes_color import run
from snes_shifts import build_dispatch


WRAPPER = """
#include "ag.h"
#include "dispatch.c"
/* Pad both ends for branch targets outside the 8 KiB fetch page.
   Stop after the branch so the test needs no bank remapping. */
static U8 page[8192 + 256];
#ifdef TARGET_FEATURE
U32 fastEnabled;
void *inputs[] = {page, &fastEnabled};
#else
void *inputs[] = {page};
#endif
void execute(U32 *out, U32 pc, U32 op, U32 flags, I32 left, U32 fs)
{
    U8 *code = page + 128 + (pc & 8191);
    code[0] = op;
    C.rd[pc >> 13] = page + 128;
    C.cost[pc >> 13] = fs;
    for (U32 i=0; i<256; ++i) {
        code[1] = i;
        C.r = (Regs){0x12ab, 5, 7, 0x1ff, 0, 0, 0, pc, flags & 255, flags >> 8};
        C.left = left;
        C.stp = 0;
        cpu_run(&C);
        *out++ = C.left;
        *out++ = C.r.pc;
        *out++ = C.r.p;
        *out++ = C.r.a;
    }
}
"""


def main():
    ops = (0x10, 0x30, 0x50, 0x70, 0x90, 0xb0, 0xd0, 0xf0, 0x80)
    kernels = build_dispatch(ops, "PPC_INDEX_LOOP", WRAPPER)
    cases = 0
    for op, mode, flags, pc, fs in product(ops, (0, 16, 32, 48, 304), (0, 0xcf),
                                           (0, 127, 253, 254, 8191, 65534, 65535), (6, 8)):
        args = pc, op, mode | flags, fs*2, fs
        ref, ppc = [run(k, "execute", args, bytes(4096), (bytes(8192+256),), False, mutable=(0,))
                    for k in kernels]
        assert ref[0] == ppc[0], args
        cases += 256
    print(f"PASS {cases} SNES branches, signed offsets, width modes, PC wrap and clocks")


if __name__ == "__main__":
    main()
