"""Compare affine maps, EXTBG and wide main/sub scanlines on big-endian PPC."""
from itertools import product
from pathlib import Path
from random import Random
from struct import pack
from tempfile import TemporaryDirectory

from snes_color import build_ppu, run

WRAPPERS = """
#include <string.h>
#define memcpy __builtin_memcpy
#define memset __builtin_memset
#include "engine.c"
#undef memset
void *memset(void *out, int c, size_t n)
{
    U8 *p = out;
    while (n--) *p++ = c;
    return out;
}
void *inputs[] = { P.vram, P.m7, &P.m7x, V.flatC, V.flatP, V.kind, P.hofs, P.vofs };
void init(U8 *out) { ppu_tables(); }
void affine(U8 *out, U32 line, U32 sel, U32 ext)
{
    R(1A) = sel;
    R(33) = ext;
    bgMode7(line);
}
void wide(U8 *out, U32 line, U32 mode, U32 size, U32 field, U32 n, U32 depth)
{
    R(05) = mode;
    R(07) = R(08) = size;
    R(09) = size ^ 255;
    R(0B) = 0xf7;
    P.interlace = field >> 1;
    P.odd = field & 1;
    bgWide(n, line, depth, (mode & 7) == 6);
}
"""


def main():
    with TemporaryDirectory() as tmp:
        kernels = [build_ppu(Path(tmp), portable, WRAPPERS, "mode7.S tiles.S",
                             ("affine", "wide", "init"), "ag_snes_mode7")
                   for portable in (True, False)]
    for k in kernels:
        run(k, "init", (), b"\0", (), False)
    rng = Random(52)
    tests = 0

    def compare(name, args, params, measure=False, fine=0, vram=None, scroll=None):
        nonlocal tests
        if scroll is None:
            scroll = pack(">4H", 504+fine, 248+fine, 65535, 0)
        inputs = (rng.randbytes(65536) if vram is None else vram, *params, rng.randbytes(2304), rng.randbytes(2304),
                  rng.randbytes(4), scroll, rng.randbytes(8))
        ref, asm = [run(k, name, args, bytes(1), inputs, measure, (3, 4, 5)) for k in kernels]
        if ref[0] != asm[0]:
            pos = next(i for i, (a, b) in enumerate(zip(ref[0], asm[0])) if a != b)
            raise AssertionError((tests, name, args, pos, ref[0][pos:pos+8], asm[0][pos:pos+8]))
        if measure:
            print(f"SNES {name} {args}, C {ref[1]}, PPC {asm[1]} instructions")
        tests += 1

    for flip, clip, ext in product(range(4), range(4), (0, 64)):
        for index, (matrix, origin) in enumerate((
                (pack(">4h", 256, 0, 0, 256), bytes(8)),
                (pack(">4h", 512, -128, 128, 256), pack(">4h", 0, 0, -64, 0)),
                (pack(">4h", -32768, 32767, 0, -1), pack(">4h", -4096, 4095, 4095, -4096)),
                (pack(">4h", 256, 0, 0, 0), pack(">4h", 0, 0, 1023, 0)),
                *((rng.randbytes(8), rng.randbytes(8)) for _ in range(8)))):
            line = 128 if index < 4 else rng.randrange(1, 240)
            compare("affine", (line, flip | (clip << 6), ext), (matrix, origin),
                    not flip and ((not clip and not index) or (clip >= 2 and index == 1 and not ext)))
    for fine, field, mode, high in product(range(8), range(4), (5, 6), (0, 48)):
        layer = (fine & 1) if mode == 5 else 0
        compare("wide", (222, mode | high, 252 | field, field, layer, 2 if layer else 4),
                (bytes(8), bytes(8)), not (fine or field or high), fine)
    # At FFFF, the second half of tile 1023 wraps to tile zero.
    # Exercise all fine scrolls independently of depth and layer.
    for fine, mode, high, pattern in product(range(8), (5, 6), (0, 48), range(5)):
        for layer in range(2 if mode == 5 else 1):
            depth = 2 if layer else 4
            pos = (0, 248, 504, 65528, rng.randrange(8192) * 8)[pattern] + fine
            scroll = pack(">4H", pos, pos, rng.randrange(65536), 0)
            vram = (bytes(65536), b"\xff"*65536, b"\x20\x00"*32768, b"\x3f\xff"*32768, None)[pattern]
            args = rng.randrange(1, 240), mode | high, rng.randrange(256), fine % 4, layer, depth
            compare("wide", args, (bytes(8), bytes(8)), layer and not fine and not high and pattern == 4,
                    vram=vram, scroll=scroll)
    print(f"PASS {tests} SNES affine and wide lines")


if __name__ == "__main__":
    main()
