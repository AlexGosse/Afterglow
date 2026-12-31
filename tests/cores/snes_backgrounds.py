"""Fixed and per-column SNES tile fetches, including stale blank colour/mask slots."""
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
    if ((mode & 7) == 2 || (mode & 7) == 4) {
        R(09) = screen ^ 0x54;
        P.hofs[2] = y;
        P.vofs[2] = x;
        bgOffsets(n, 129, depth);
    }
    else if (depth == 2) bg2(n, 129);
    else if (depth == 4) bg4(n, 129);
    else bg8(n, 129);
}
"""


def main():
    with TemporaryDirectory() as tmp:
        kernels = [build_ppu(Path(tmp), portable, WRAPPERS, "backgrounds.S tiles.S",
                             ("render", "init"), "ag_snes_bg") for portable in (True, False)]
    for k in kernels:
        run(k, "init", (), b"\0", (), False)
    rng = Random(60)
    cases = 0
    # Repeated map entries, including a blank run with stale slot contents.
    # Map base 0x10000 wraps to VRAM byte zero, then scroll into the other screen.
    for depth, x, y in product((2, 4, 8), (0, 8, 248, 256, 504, 512), range(8)):
        vram = bytearray(65536)
        vram[8192:8192+8*depth] = rng.randbytes(8*depth)
        entries = (0, 1, 0x2000, 0x4000, 0x8000, 0x1c00, 0xffff, 0)
        for i in range(64):
            start = (i // 32)*2048 + (i % 32)*2
            vram[start:start+2] = entries[i//8].to_bytes(2, "big")
        mode = {2: 0, 4: 1, 8: 3}[depth]
        args = 0, depth, mode, 0x81, 1, x, (y-129) & 65535
        inputs = bytes(vram), rng.randbytes(4*588), rng.randbytes(4)
        measure = x == 248 and y == 0
        ref, asm = [run(k, "render", args, bytes(1), inputs, measure, (1, 2)) for k in kernels]
        assert ref[0] == asm[0], args
        if measure:
            print(f"SNES {depth} bpp runs, C {ref[1]}, PPC {asm[1]} instructions")
            assert asm[1] < ref[1]
        cases += 1
    # The fixed-scroll loop changes pages once during each 33-tile run.
    # Exercise every starting column with one and two horizontal pages.
    # Reuse a flipped tile on both sides of the seam so the cached
    # register pair must still be in its original, unreversed order.
    for depth, pages, column in product((2, 4, 8), (0, 1), range(64)):
        vram = bytearray(65536)
        vram[8192:8192+8*depth] = rng.randbytes(8*depth)
        for page in range(2):
            for i in range(32):
                entry = 0xe400 if i in (0, 31) else (0x2000 if page else 1)
                start = page*2048 + i*2
                vram[start:start+2] = entry.to_bytes(2, "big")
        # Arrange for line 129 to address the first map row.
        args = 0, depth, {2: 0, 4: 1, 8: 3}[depth], 0x80 | pages, 1, column*8+3, (-129) & 65535
        inputs = bytes(vram), rng.randbytes(4*588), rng.randbytes(4)
        ref, asm = [run(k, "render", args, bytes(1), inputs, False, (1, 2)) for k in kernels]
        assert ref == asm, args
        cases += 1
    rng = Random(61)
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
    for mode, layer, size, bg3, screen in product((2, 4), range(2), range(2), range(2), range(4)):
        depth = 4 if mode == 2 else (2 if layer else 8)
        control = mode | (size << (4+layer)) | (bg3 << 6)
        for pos in (0, 247, 255, 504, 511, 1023, 65535):
            args = layer, depth, control, 252 | screen, rng.randrange(256), pos, (pos-129) & 65535
            vram = bytes(65536) if pos == 0 else rng.randbytes(65536)
            inputs = vram, rng.randbytes(4*588), rng.randbytes(4)
            measure = not size and not bg3 and screen == 3 and pos == 255
            ref, asm = [run(k, "render", args, bytes(1), inputs, measure, (1, 2)) for k in kernels]
            assert ref[0] == asm[0], args
            if measure:
                print(f"SNES mode {mode} layer {layer}, C {ref[1]}, PPC {asm[1]} instructions")
            cases += 1
    print(f"PASS {cases} SNES background tile lines")


if __name__ == "__main__":
    main()
