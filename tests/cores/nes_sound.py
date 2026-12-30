"""Check FCEUX's in-place nonlinear APU mixer on big-endian PowerPC."""
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from nes_engine import COEF, DST, NES, SRC, build, invoke, words


def source():
    sound = (NES / "fceultra/sound.cpp").read_text()
    decl = sound[sound.index("#if NES_BROADWAY\nextern \"C\" void nes_mix_apu"):
                 sound.index("int FlushEmulateSound(void)")]
    mix = sound[sound.index("#if NES_BROADWAY\n   nes_mix_apu"):
                sound.index("   end=NeoFilterSound(")]
    return """
#include "kernels.h"
typedef int32_t int32;
typedef uint32_t uint32;
""" + decl + """
extern "C" void mix(int32 *tmpo, uint32 soundtimestamp,
                    const uint32 *wlookup1, const uint32 *wlookup2) {
    int x;
""" + mix + """
}
"""


def main():
    with TemporaryDirectory() as tmp:
        kernels = [build(Path(tmp), portable, source, "mix", "sound_fast.S", "nes_mix_apu")
                   for portable in (True, False)]
    rng = Random(37)
    pulse = [rng.getrandbits(32) for _ in range(32)]
    tnd = [rng.getrandbits(32) for _ in range(203)]

    def compare(samples, offset=0, label=""):
        args = [DST + offset, len(samples), SRC, COEF]
        buffers = {DST + offset: words(samples), SRC: words(pulse), COEF: words(tnd)}
        ref, asm = [invoke(k, "mix", args, buffers, bool(label)) for k in kernels]
        assert ref[0] == asm[0], (len(samples), offset)
        if label:
            print(f"NES APU {label}, {len(samples)} cycles, PPC instructions: "
                  f"C++ {ref[1]}, assembly {asm[1]}")

    for n in range(33):
        for value in (0, 0x1fcaffff):
            compare([value] * n, (n % 4) * 4)
        for pos in range(n):
            compare([0] * pos + [0x1fcaffff] * (n - pos))
    for span in (1, 17, 30000):
        samples = []
        while len(samples) < 30000:
            value = rng.randrange(32) << 24 | rng.randrange(203) << 16 | rng.getrandbits(16)
            samples.extend([value] * span)
        compare(samples[:30000], label=f"run length {span}")
    print("PASS NES APU mixer, bounds, tables and nonvolatile registers")


if __name__ == "__main__":
    main()
