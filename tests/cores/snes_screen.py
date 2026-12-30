"""Compare SNES main/sub draw order, windows and palette math tags."""
from itertools import product
from pathlib import Path
from random import Random
from struct import pack
from tempfile import TemporaryDirectory

from snes_color import build_ppu, run

WRAPPERS = """
#include <string.h>
#define memset __builtin_memset
#include "engine.c"
#undef memset
void *memset(void *out, int c, size_t n)
{
    U8 *p = out;
    while (n--) *p++ = c;
    return out;
}
void *inputs[] = { V.win, V.winAny, V.tile, V.flatC, V.flatP, V.kind,
                   V.objC.w, V.objP.w, V.pix, V.lay.w };
void compose(U8 *out, U32 mode, U32 screenNo, U32 flags, U32 layers, U32 mask, U32 range)
{
    R(05) = mode;
    R(33) = mode & 64;
    P.reg[0x2c + screenNo] = layers;
    P.reg[0x2e + screenNo] = mask;
    V.objFrom = range >> 16;
    V.objTo = range & 65535;
    V.objHas = flags & 15;
    withLay = !!(flags & 16);
    screen(screenNo);
}
"""


def main():
    with TemporaryDirectory() as tmp:
        kernels = [build_ppu(Path(tmp), portable, WRAPPERS, "tiles.S",
                             ("compose",), "ag_snes_screen") for portable in (True, False)]
    rng = Random(69)
    cases = 0
    for mode, sub, tags, window in product((*range(8), 9, 71), range(2), (0, 16), (0, 31)):
        for case in range(9):
            win = bytes(rng.choice((0, 255)) for _ in range(1728))
            active = bytes([1]*6) if case < 3 else bytes(rng.randrange(2) for _ in range(6))
            tiles = bytearray()
            for n in range(4):
                tiles += rng.randbytes(272)
                tiles += bytes(rng.choice((0, 255)) for _ in range(272))
                tiles += bytes(rng.randrange(3) for _ in range(34))
                tiles += pack(">2xiBB2x", -(case % 8), int(case != 6), int(case != 5))
            kinds = bytes([1 if mode < 5 or mode == 9 else 2 if mode & 7 == 7 else 3]*4)
            layers = 31
            if case == 1:
                layers = 16
            elif case == 2:
                layers = 0
            elif case > 2:
                kinds = bytes(rng.randrange(4) for _ in range(4))
                layers = rng.randrange(32)
            spans = (256, 256, 256, 256 << 16, (4 << 16) | 255, 1, (252 << 16) | 256, 129, 64)
            obj = bytes(rng.choice((0, rng.randrange(129, 256))) for _ in range(288))
            prio = bytes(rng.randrange(4) if c else 64 for c in obj)
            inputs = (win, active, bytes(tiles), rng.randbytes(2304), bytes(rng.randrange(3) for _ in range(2304)),
                      kinds, obj, prio, rng.randbytes(576), rng.randbytes(288))
            flags = tags | (15 if case < 3 else rng.randrange(16))
            args = mode, sub, flags, layers, window, spans[case]
            measure = mode in (0, 7) and not sub and tags and window and case < 3
            ref, asm = [run(k, "compose", args, bytes(1), inputs, measure, (8, 9)) for k in kernels]
            if ref[0] != asm[0]:
                i = next(j for j, (a, b) in enumerate(zip(ref[0], asm[0])) if a != b)
                raise AssertionError((args, case, i, ref[0][i:i+8], asm[0][i:i+8]))
            if measure:
                print(f"SNES screen mode {mode} mask {layers}, C {ref[1]}, PPC {asm[1]} instructions")
            cases += 1
    print(f"PASS {cases} SNES main/sub screens")


if __name__ == "__main__":
    main()
