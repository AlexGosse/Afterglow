"""Compare SNES sprite scanlines from identical cached OAM lists."""
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from snes_color import build_ppu, run

WRAPPERS = """
#include "engine.c"
void *inputs[] = { P.vram, P.oam, V.list, V.objC.w, V.objP.w };
void *memset(void *out, int c, size_t n)
{
    U32 *d = out;
    while (n >= 4) { *d++ = REP((U8)c); n -= 4; }
    U8 *p = (U8*)d;
    while (n--) *p++ = c;
    return out;
}
void init(U8 *out) { ppu_tables(); }
void render(U32 *out, U32 mode, U32 field, U32 count, U32 flags)
{
    V.sprites = false;
    V.count[0] = count;
    V.tooMany[0] = flags & 1;
    P.over = flags & 0xc0;
    R(01) = mode;
    R(33) = field & 2;
    P.odd = field & 1;
    sprites(0);
    out[0] = V.objFrom;
    out[1] = V.objTo;
    out[2] = V.objHas;
    out[3] = P.over;
}
"""


def main():
    with TemporaryDirectory() as tmp:
        kernels = [build_ppu(Path(tmp), portable, WRAPPERS, "tiles.S",
                             ("render", "init"), "ag_snes_sprites") for portable in (True, False)]
    for k in kernels:
        run(k, "init", (), b"\0", (), False)
    rng = Random(47)
    tests = 0

    def compare(mode, field, objects, vram, flags=0, measure=""):
        nonlocal tests
        oam = bytearray(544)
        order = rng.sample(range(128), len(objects))
        for i, (x, y, tile, attrs, large) in zip(order, objects):
            oam[4*i:4*i+4] = bytes((x & 255, -y & 255, tile, attrs))
            oam[512+i//4] |= ((x < 0) | (large << 1)) << (2*(i % 4))
        inputs = vram, bytes(oam), bytes(order).ljust(32), rng.randbytes(288), rng.randbytes(288)
        args = mode, field, len(order), flags
        ref, asm = [run(k, "render", args, bytes(16), inputs, measure, (3, 4)) for k in kernels]
        if ref[0] != asm[0]:
            pos = next(i for i, (a, b) in enumerate(zip(ref[0], asm[0])) if a != b)
            raise AssertionError((tests, args, pos, ref[0][pos:pos+16], asm[0][pos:pos+16]))
        if measure:
            print(f"SNES {len(order)} {measure} objects, C {ref[1]}, PPC {asm[1]} instructions")
        tests += 1

    ram = rng.randbytes(65536)
    compare(0, 0, [], ram)
    for count in (8, 32):
        objects = [(i*8, i%8, i, i*7, 0) for i in range(count)]
        compare(0, 0, objects, ram, measure="random")
    for label, planes in (("blank", bytes(2)), ("opaque", b"\xff\xff"), ("striped", b"\xaa\xaa")):
        compare(0, 0, objects, planes*32768, measure=label)
    for count in (33, 34, 35):
        compare(0, 0, [(3, 0, 15, 0xC0, 1)] * 16 + [(100, 0, 0, 0, 0)] * (count-32), bytes(65536))
    heights = ((8,16), (8,32), (8,64), (16,32), (16,64), (32,64), (32,64), (32,32))
    for mode in range(256):
        field = mode % 4
        large = (mode >> 2) & 1
        h = heights[mode >> 5][large] >> (field >> 1)
        x = (-256, -8, -7, -1, 0, 5, 249, 255)[mode % 8]
        compare(mode, field, [(x, h-1, 255, mode, large)], ram)
        objects = []
        for j in range(rng.randint(1, 32)):
            large = rng.randrange(2)
            h = heights[mode >> 5][large] >> (field >> 1)
            objects.append((rng.randint(-63, 255), rng.randrange(h), rng.randrange(256),
                            rng.randrange(256), large))
        compare(mode, field, objects, rng.randbytes(65536), rng.randrange(256))
    print(f"PASS {tests} SNES sprite scanlines")


if __name__ == "__main__":
    main()
