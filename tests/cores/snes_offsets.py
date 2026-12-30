"""Check BG3 per-column offsets in modes 2 and 4 across tilemap boundaries."""
from itertools import product
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from snes_color import build_ppu, run

WRAPPERS = """
#include "engine.c"
void *inputs[] = { P.vram };
void prepare(U16 *out, U32 layer, U32 mode, U32 sc, U32 x, U32 y)
{
    R(05) = mode;
    R(09) = sc;
    P.hofs[2] = x;
    P.vofs[2] = y;
    prepareOffsets(out, layer);
}
"""


def main():
    with TemporaryDirectory() as tmp:
        kernels = [build_ppu(Path(tmp), portable, WRAPPERS, "tiles.S",
                             ("prepare",), "ag_snes_offsets") for portable in (True, False)]
    rng = Random(40)
    cases = 0
    for layer, mode, big, size in product(range(2), (2, 4), (0, 64), range(4)):
        for j, pos in enumerate((0, 7, 248, 255, 504, 511, 1023, 65535, rng.randrange(65536))):
            args = layer, mode | big, (rng.randrange(64) << 2 if j & 1 else 252) | size, pos, pos
            inputs = (rng.randbytes(65536),)
            measure = not layer and not big and size == 3 and j == 3
            ref, asm = [run(k, "prepare", args, b"\xcd"*132, inputs, measure) for k in kernels]
            assert ref[0] == asm[0], args
            if measure:
                print(f"BG mode {mode} offsets, C {ref[1]}, PPC {asm[1]} instructions")
            cases += 1
    print(f"PASS {cases} SNES per-column offset maps")


if __name__ == "__main__":
    main()
