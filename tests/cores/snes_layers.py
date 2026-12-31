"""Exercise every main/sub background enable mask through the real SNES scanline."""
from itertools import product
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from snes_color import build_ppu, run

WRAPPER = """
#include "engine.c"
void *memset(void *out, int value, size_t n) {
    for (size_t i = 0; i < n; ++i) ((U8 *)out)[i] = value;
    return out;
}
void *memcpy(void *out, const void *src, size_t n) {
    for (size_t i = 0; i < n; ++i) ((U8 *)out)[i] = ((const U8 *)src)[i];
    return out;
}
void *inputs[] = {P.vram, P.cgram};
void draw(U16 *out, U32 mode, U32 mainMask, U32 subMask, U32 mosaic)
{
    ppu_tables();
    cart.draw = true;
    V.out = out;
    R(00) = 15;
    R(05) = mode;
    R(06) = mosaic;
    R(2C) = mainMask;
    R(2D) = subMask;
    R(30) = 2;
    R(31) = 0x3f;
    P.mosaicFrom = 1;
    for (int i = 0; i < 4; i++) {
        P.reg[7+i] = 4*i + 3;
        P.hofs[i] = 13*i + 1;
        P.vofs[i] = 7*i + 5;
    }
    ppu_line(13);
    for (int i = 0; i < 4; ++i)
        ((U8 *)out)[13*1024+i] = V.kind[i];
}
"""


def main():
    with TemporaryDirectory() as tmp:
        kernels = [build_ppu(Path(tmp), portable, WRAPPER,
                             "color.S tiles.S mode7.S backgrounds.S windows.S",
                             ("draw",), "ag_snes_bg") for portable in (True, False)]
    rng = Random(105)
    inputs = rng.randbytes(65536), rng.randbytes(512)
    cases = 0
    for mode, mask, mosaic in product(range(8), range(16), (0, 0x4f)):
        for main_mask, sub_mask in ((mask, 0), (mask & 5, mask & 10), (0, mask)):
            args = mode, main_mask, sub_mask, mosaic
            ref, ppc = [run(k, "draw", args, bytes(13*1024 + 4), inputs, False)[0] for k in kernels]
            assert ref == ppc, (args, ref[-4:], ppc[-4:])
            cases += 1
    print(f"PASS: {cases} SNES layer combinations, video modes, mosaic and output guards.")


if __name__ == "__main__":
    main()
