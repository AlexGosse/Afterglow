"""Compare S-DSP BRR decoding, including both copies of the sample history."""
from itertools import product
from pathlib import Path
from random import Random
from struct import pack_into
from tempfile import TemporaryDirectory

from snes_color import build_ppu, run

WRAPPERS = """
#include "engine.c"
void *inputs[] = { A.ram };
void unpack_brr(Voice *v, U32 h, U32 pos, U32 block)
{
    _Static_assert(sizeof(Voice) == 66, "test voice layout");
    v->block = block;
    v->at = 1;
    v->header = h;
    v->bufAt = pos;
    decode(v);
}
"""


def main():
    with TemporaryDirectory() as tmp:
        kernels = [build_ppu(Path(tmp), portable, WRAPPERS, "audio.S",
                             ("unpack_brr",), "ag_snes_brr") for portable in (True, False)]
    rng = Random(45)
    cases = 0
    for h, pos in product(range(256), (0, 4, 8)):
        for block, data, first, second in (
                (65534, b"\x87\xf0", -32768, 32767),
                (65535, b"\x78\x0f", 32767, -32768),
                (0, rng.randbytes(2), rng.randrange(-32768, 32768), rng.randrange(-32768, 32768)),
                (1, b"\x12\x34", 1024, 2048)):
            ram = bytearray(65536)
            ram[(block + 1) & 65535], ram[(block + 2) & 65535] = data
            history = bytearray(rng.randbytes(24))
            pack_into(">hh", history, (pos - 2) % 12 * 2, first, second)
            voice = rng.randbytes(18) + bytes(history) * 2
            args = (h, pos, block)
            measure = pos == 0 and block == 1 and h in (96, 100, 104, 108)
            ref, asm = [run(k, "unpack_brr", args, voice, (bytes(ram),), measure)
                        for k in kernels]
            assert ref[0] == asm[0], (args, data, first, second)
            if measure:
                print(f"BRR filter {h >> 2 & 3}, four samples: C {ref[1]}, PPC {asm[1]} instructions")
            cases += 1
    print(f"PASS {cases} SNES BRR groups, RAM wraparound, ring guards and ABI")


if __name__ == "__main__":
    main()
