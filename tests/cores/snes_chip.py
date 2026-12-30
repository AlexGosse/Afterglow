"""Check DSP-1 normalization and 3D projection against the portable implementation."""
from pathlib import Path
from random import Random
from struct import pack
from tempfile import TemporaryDirectory

from snes_color import build_ppu, run

WRAPPERS = """
#include "engine.c"
static I32 values[2048];
void *inputs[] = {values, &D};
void normalize(short *out, U32 count)
{
    for (U32 j = 0; j < count; ++j, out += 4) {
        out[1] = values[j] >> 16;
        DSP1_Normalize(values[j], out, out + 1);
        DSP1_NormalizeDouble(values[j], out + 2, out + 3);
    }
}
void project(short *out, U32 count)
{
    for (U32 j = 0; j < count; ++j, out += 3)
        DSP1_Project(values[3*j], values[3*j+1], values[3*j+2], out, out+1, out+2);
}
void raster(short *out, U32 count)
{
    for (U32 j = 0; j < count; ++j, out += 4)
        DSP1_Raster((int)j - 112, out, out+1, out+2, out+3);
}
"""


def main():
    with TemporaryDirectory() as tmp:
        kernels = [build_ppu(Path(tmp), portable, WRAPPERS, "chip.S",
                             ("normalize", "project", "raster"), "ag_dsp1_norm_double")
                   for portable in (True, False)]
    rng = Random(1988)
    # Every 16-bit coefficient, signed 31-bit transitions (including the
    # discarded high bit), and the exceptional ROM scale at shift four.
    words = [rng.getrandbits(16) << 16 | n for n in range(65536)]
    words += [(high ^ ((sign * (1 << bit) + delta) & 0xffffffff))
              for high in (0, 1 << 31) for sign in (-1, 1) for bit in range(31)
              for delta in (-1, 0, 1, 0x7fff)]
    for start in range(0, len(words), 2048):
        batch = words[start:start + 2048]
        data = pack(f">{len(batch)}I", *batch)
        ref, asm = [run(k, "normalize", (len(batch),), b"\xcc" * (8 * len(batch)),
                        (data,), False) for k in kernels]
        assert ref[0] == asm[0], start
    print(f"PASS {len(words)} DSP-1 normalization pairs")
    for n in range(12):
        # Keep the camera exponents near zero to exercise unsaturated outputs.
        camera = bytearray(rng.randbytes(48))
        for index in (4, 12, 14, 22):
            camera[2*index:2*index+2] = pack(">h", rng.randint(-4, 4))
        inputs = (rng.randbytes(128 * 12), bytes(camera))
        ref, asm = [run(k, "project", (128,), b"\xcc" * (128 * 6), inputs, n == 0)
                    for k in kernels]
        assert ref[0] == asm[0], n
        if n == 0:
            print(f"DSP-1 projection, 128 points, C {ref[1]}, PPC {asm[1]} instructions")
        ref, asm = [run(k, "raster", (224,), b"\xcc" * (224 * 8), inputs, n == 0)
                    for k in kernels]
        assert ref[0] == asm[0], n
        if n == 0:
            print(f"DSP-1 raster, 224 lines, C {ref[1]}, PPC {asm[1]} instructions")
    print("PASS 1536 DSP-1 projections and 2688 raster lines")


if __name__ == "__main__":
    main()
