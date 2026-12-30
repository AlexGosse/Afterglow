"""Fixed-scroll SNES tile fetches, including stale blank colour/mask slots."""
from itertools import product
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from snes_color import build_ppu, run

WRAPPERS = """
#include "engine.c"
void *inputs[] = { P.vram, V.tile, V.kind };
_Static_assert(sizeof(V.tile) == 4*588, "test reads all tile slots");
void init(U8 *out) { ppu_tables(); }
void render(U8 *out, U32 n, U32 depth, U32 mode, U32 screen, U32 base, U32 x, U32 y)
{
    R(05) = mode;
    P.reg[7 + n] = screen;
    P.reg[11 + (n >> 1)] = base;
    P.hofs[n] = x;
    P.vofs[n] = y;
    if (depth == 2) bg2(n, 129);
    else if (depth == 4) bg4(n, 129);
    else bg8(n, 129);
}
"""


def main():
    with TemporaryDirectory() as tmp:
        kernels = [build_ppu(Path(tmp), portable, WRAPPERS, "backgrounds.S",
                             ("render", "init"), "ag_snes_bg") for portable in (True, False)]
    for k in kernels:
        run(k, "init", (), b"\0", (), False)
    rng = Random(61)
    cases = 0
    for depth, size, screen, layer in product((2, 4, 8), (0, 1), range(4), range(4)):
        mode = (size << (4+layer)) | (0 if depth == 2 else 1 if depth == 4 else 3)
        for i, pos in enumerate((0, 7, 248, 255, 504, 511, 1023, 65535, rng.randrange(65536))):
            control = mode | 1 if depth == 2 and i % 2 == 0 else mode
            args = layer, depth, control, 252 | screen, rng.randrange(256), pos, (pos-129) & 65535
            if i == 0:
                vram = bytes(65536)
            elif i == 1:
                vram = b"\xff"*65536
            elif i == 2:
                vram = b"".join(rng.randbytes(64) if rng.randrange(2) else bytes(64)
                                for _ in range(1024))
            else:
                vram = rng.randbytes(65536)
            inputs = vram, rng.randbytes(4*588), rng.randbytes(4)
            measure = layer == 0 and screen == 3 and i == 3
            ref, asm = [run(k, "render", args, bytes(1), inputs, measure, (1, 2)) for k in kernels]
            if ref[0] != asm[0]:
                pos = next(j for j, (a, b) in enumerate(zip(ref[0], asm[0])) if a != b)
                raise AssertionError((args, pos, ref[0][pos:pos+8], asm[0][pos:pos+8]))
            if measure:
                print(f"SNES {depth} bpp {8 << size}px tiles, C {ref[1]}, PPC {asm[1]} instructions")
            cases += 1
    print(f"PASS {cases} SNES background tile lines")


if __name__ == "__main__":
    main()
