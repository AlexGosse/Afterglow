"""PPC differential checks for the SNES background/sprite scanline compositor."""
from itertools import product
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from snes_color import build_ppu, run

WRAPPERS = """
#include <string.h>
#define memcpy __builtin_memcpy
#define memset __builtin_memset
#include "engine.c"
#undef memcpy
#undef memset

void *memset(void *out, int c, size_t n)
{
    U8 *d=out;
    while (n--) *d++=c;
    return out;
}

/* Clang may lower the portable wide-mode structure assignments to memcpy. */
void *memcpy(void *out, const void *in, size_t n)
{
    U8 *d=out;
    const U8 *s=in;
    while (n--) *d++=*s++;
    return out;
}

void *inputs[] = {
    V.tile[2].c, V.tile[2].m, V.tile[2].prio, V.win[2].w, V.pix[0].w, V.lay.w,
    V.flatC[0][2].w, V.flatP[0][2].w, V.flatC[1][2].w, V.flatP[1][2].w,
    P.oam, V.count, V.list, V.tooMany
};
void find_test(U8 *out, int size, int first, int shift)
{
    R(01) = size << 5;
    R(03) = first == 0 ? 0 : 128;
    R(33) = shift << 1;
    P.oamReload = first << 2;
    V.sprites = true;
    findSprites();
    *out = V.sprites;
}
void tile_test(U8 *out, U32 flags, int fine, U32 prio)
{
    V.tile[2].first = -fine;
    hide = (flags & 1) ? (const U32*)AT(V.win[2]) : NULL;
    switch (flags) {
        case 0: tiles00(2,prio,0); break;
        case 1: tiles01(2,prio,0); break;
        case 2: tiles10(2,prio,0); break;
        default: tiles11(2,prio,0);
    }
}
void flat_test(U8 *out, U32 flags, U32 prio, int from, int to, U32 tag)
{
    hide = (flags & 1) ? (const U32*)AT(V.win[2]) : NULL;
    flatPaint(&V.flatC[0][2],&V.flatP[0][2],prio,0,from,to,tag,!!(flags & 2),!!(flags & 1));
}
void blocks(U8 *out, int kind, int fine, U32 size)
{
    V.tile[2].first = -fine;
    V.kind[2] = kind;
    mosaic(2,size);
    *out = V.kind[2];
}
"""


def main():
    with TemporaryDirectory() as tmp:
        kernels = [build_ppu(Path(tmp), portable, WRAPPERS, "tiles.S",
                             ("tile_test", "flat_test", "blocks", "find_test"), "ag_snes_tiles")
                   for portable in (True, False)]
    rng = Random(39)
    tests = 0

    def compare(name, args, measure=False):
        nonlocal tests
        mutable = (6, 7, 8, 9) if name == "blocks" else (4, 5)
        if name == "find_test":
            mutable = (11, 12, 13)
        calls = [run(k, name, args, b"\0", inputs, measure, mutable) for k in kernels]
        a, b = calls[0][0], calls[1][0]
        if a != b:
            i = next(i for i in range(len(a)) if a[i] != b[i])
            raise AssertionError((name, args, i, a[i:i+8], b[i:i+8]))
        if measure:
            print(f"{name} {args} PPC instructions: C {calls[0][1]}, asm {calls[1][1]}")
        tests += 1

    # Empty, opaque, partly visible and irregular bit masks, plus window clipping.
    inputs = [rng.randbytes(272), bytes(272), bytes(i % 3 for i in range(34)),
              bytes(rng.choice((0, 255)) for _ in range(288))] + [rng.randbytes(288) for _ in range(6)]
    masks = (bytes(272), b"\xff"*272, b"\0\xff"*136, rng.randbytes(272),
             (bytes(4) + b"\xff"*4)*34, (b"\xff"*4 + bytes(4))*34)
    for flags, fine, prio, mask in product(range(4), range(8), range(2), masks):
        inputs[1] = mask
        compare("tile_test", (flags, fine, prio), flags == 3 and fine == 7 and prio == 1 and mask == masks[2])
    # Isolate each position in the three-tile unroll, including the
    # last slot, with unrelated values in all of the skipped slots.
    original = inputs[2]
    for slot, flags in product(range(33), range(4)):
        inputs[2] = bytes(1 if i == slot else 2 for i in range(34))
        inputs[1] = masks[3]
        compare("tile_test", (flags, slot & 7, 1))
    inputs[2] = original
    for kind, fine, size in product((1, 2, 3), range(8), range(2, 17)):
        compare("blocks", (kind, fine, size), kind == 1 and fine == 4 and size == 7)

    # Object tags depend on palette bit 6. Include zero, high-bit, every
    # priority and the transparent sprite priority 0x40 in varied lanes.
    inputs[6] = bytes(range(256)) + rng.randbytes(32)
    inputs[7] = bytes(rng.choice((0, 1, 2, 3, 64)) for _ in range(288))
    spans = ((0, 0), (0, 256), (4, 4), (4, 9), (12, 250), (252, 255), (256, 0))
    for flags, prio, tag, (start, end) in product(range(4), range(4), (0, 0x04040404), spans):
        compare("flat_test", (flags, prio, start, end, tag),
                flags == 3 and prio == 2 and tag == 0 and (start, end) == (0, 256))
    for value in (0, 0x40, 0xff):
        inputs[6] = bytes([value]) * 288
        inputs[7] = bytes(288)
        for flags in range(4):
            compare("flat_test", (flags, 0, 0, 256, 0))
    # Wrap at line 256; X=-256 and right edge; 32-object overflow; all sizes.
    inputs.extend([bytes(544), b"\xff"*240, rng.randbytes(240*32), b"\xff"*240])
    for size, first, shift in product(range(8), (0, 63, 127), (0, 1)):
        for oam in (rng.randbytes(544), bytes(544), bytes([0, 250, 0, 0])*128 + b"\xff"*32):
            inputs[10] = oam
            compare("find_test", (size, first, shift),
                    size == 3 and first == 63 and shift == 0 and oam[0] != 0)
    print(f"PASS: {tests} SNES compositor comparisons including padded pixels and ABI checks.")


if __name__ == "__main__":
    main()
