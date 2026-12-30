"""Run FCEUX sprite priority, clipping and scanline colour tests on PPC."""
from pathlib import Path
import random
import tempfile

from nes_engine import NES, SRC, DST, DELTA, build, invoke


def source():
    ppu = (NES / "fceultra/ppu.cpp").read_text()
    flags = "\n".join(line for line in ppu.splitlines()
                      if line.startswith(("#define SpriteON", "#define ScreenON")))
    sprites = ppu.split("static void CopySprites(uint8 *target) {")[1].split("void FCEUPPU_SetVideoSystem")[0]
    finish = ppu.split("\t\tCopySprites(target);")[1].split("sphitx = 0x100;")[0]
    return """
#include "kernels.h"
typedef uint8_t uint8;
typedef uint32_t uint32;
""" + flags + """
extern "C" void sprites(uint8 *target, const uint8 *sprlinebuf, uint8 mask) {
    uint8 PPU[] = {0, mask};
    int spork = 1, rendersprites = 1;
""" + sprites + """
extern "C" void finish(uint8 *target, uint8 *dtarget, uint8 control) {
    uint8 PPU[] = {0, control};
""" + finish + """
}
"""


def main():
    rng = random.Random(6502)
    with tempfile.TemporaryDirectory() as tmp:
        builds = [build(Path(tmp), portable, source, "sprites", symbol="nes_copy_sprites")
                  for portable in (True, False)]

        def compare(fn, mask, pixels, addr, data, label=""):
            args = [DST, addr, mask]
            buffers = {DST: pixels, addr: data}
            (ref, c), (asm, ppc) = [invoke(b, fn, args, buffers, bool(label)) for b in builds]
            assert ref == asm, (fn, mask, label)
            if label:
                print(f"NES {fn} {label}, 256 pixels: C++ {c}, PPC {ppc}")

        pixels = bytes(range(256))
        for mask in range(256):
            compare("finish", mask, pixels, DELTA, bytes([0xa5]) * 256,
                    {0x18: "normal", 0x19: "grey", 0x38: "partial", 0xf8: "full"}.get(mask))
        for mask in (0x10, 0x14):
            # Exercise every pair of sprite and background byte values.
            for offset in range(256):
                compare("sprites", mask, pixels, SRC, pixels[offset:] + pixels[:offset])
            for _ in range(32):
                compare("sprites", mask, rng.randbytes(256), SRC, rng.randbytes(256))
        for label, sprite in (("transparent", bytes([128]) * 256),
                              ("sparse", (bytes([128]) * 24 + bytes(range(8))) * 8),
                              ("dense", bytes(range(128)) * 2)):
            compare("sprites", 0x14, pixels, SRC, sprite, label)


if __name__ == "__main__":
    main()
