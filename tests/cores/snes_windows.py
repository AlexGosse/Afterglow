"""Compare six SNES window masks, their padding and layer enables."""
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from snes_color import build_ppu, run

WRAPPERS = """
#include "engine.c"
void *inputs[] = { &R(23), V.win };
/* Freestanding stand-in for the C reference's libc fills. */
void *memset(void *out, int c, size_t n)
{
    U8 *p = out;
    const U32 v = REP((U8)c);
    while (n && ((U32)p & 3)) { *p++ = c; --n; }
    while (n >= 16) {
        U32 *d = (U32*)p;
        d[0] = d[1] = d[2] = d[3] = v;
        n -= 16;
        p += 16;
    }
    while (n--) *p++ = c;
    return out;
}
void masks(U8 *out)
{
    V.windows = true;
    makeWindows();
    for (int i = 0; i < 6; ++i)
        out[i] = V.winAny[i];
    out[6] = V.windows;
}
"""


def main():
    with TemporaryDirectory() as tmp:
        kernels = [build_ppu(Path(tmp), portable, WRAPPERS, "windows.S",
                             ("masks",), "ag_snes_dual_window") for portable in (True, False)]
    rng = Random(754)
    cases = 0

    def check(regs, measure=""):
        nonlocal cases
        inputs = regs, rng.randbytes(6 * 288)
        ref, asm = [run(k, "masks", (), b"\xcc" * 7, inputs, measure, (1,)) for k in kernels]
        assert ref[0] == asm[0], regs.hex()
        if measure:
            print(f"SNES {measure} windows, C (test memset) {ref[1]}, PPC {asm[1]} instructions")
        cases += 1

    for sel in range(16):
        for edges in ((0, 255, 0, 255), (0, 0, 255, 255), (1, 3, 4, 5),
                      (255, 0, 10, 12), (30, 20, 9, 8), (6, 29, 6, 29),
                      (1, 200, 32, 190), (35, 193, 99, 214), (16, 17, 0, 23)):
            check(bytes([sel * 17] * 3 + list(edges) + [0xe4, 0x0b]))
    for _ in range(512):
        check(rng.randbytes(9))
    for sel, label in ((0x22, "six single"), (0xfa, "six dual")):
        check(bytes([sel] * 3 + [24, 169, 95, 227, 0xe4, 0x0b]), label)
    print(f"PASS {cases} SNES window configurations")


if __name__ == "__main__":
    main()
