"""Compare the full SNES voice loop, from BRR and envelopes to dry/wet mixing."""
from itertools import product
from pathlib import Path
from random import Random
from struct import pack
from tempfile import TemporaryDirectory

from snes_color import build_ppu, run

WRAPPERS = """
#include "engine.c"
void *inputs[] = { A.ram, A.dsp, A.v, noises, voiceOut[0], mix, echo };
void *memset(void *dst, int byte, size_t n) {
    for (size_t i = 0; i < n; i++) ((volatile U8 *)dst)[i] = byte;
    return dst;
}
void render_voice(I16 *out, U32 count, U32 noise, U32 mod)
{
    A.counter = 213;
    A.even = 1;
    voiceRun(0, count, noise, mod ? voiceOut[0] : NULL, out);
}
"""


def main():
    with TemporaryDirectory() as tmp:
        kernels = [build_ppu(Path(tmp), portable, WRAPPERS, "audio.S",
                             ("render_voice",), "ag_snes_gauss") for portable in (True, False)]
    rng = Random(48)
    cases = 0
    modes = ("fixed", "decode", "muted", "key_on", "key_off", "reset", "silent", "adsr")
    for count, wet, noise, mod, mode in product(
            (0, 1, 2, 7, 31, 32), range(2), range(2), range(2), modes):
        dsp = bytearray(rng.randbytes(128))
        dsp[0x4d], dsp[0x5c], dsp[0x6c] = wet, mode == "key_off", 128 if mode == "reset" else 0
        dsp[5], dsp[7] = 255 if mode == "adsr" else 0, 127
        dsp[0:2] = b"\0\0" if mode == "muted" else b"\x80\x7f"
        ram = bytearray(rng.randbytes(65552))
        ram[0:72:9] = b"\x98" * 8
        voice = pack(">5H6Bh", 0 if mode == "fixed" else 4096, 512, 0, 0 if mode == "silent" else 2047,
                     0, 1, 3 if mode == "silent" else 2, 0, 0, mode == "key_on", 0, 0)
        voice += rng.randbytes(24) * 2
        mix, echo = (pack(">64i", *(rng.randrange(-32768, 32768) for _ in range(64)))
                     for _ in range(2))
        inputs = (bytes(ram), bytes(dsp), voice, rng.randbytes(64), rng.randbytes(64), mix, echo)
        measure = count == 32 and not mod and mode in ("fixed", "decode", "muted")
        args = count, noise, mod
        ref, asm = [run(k, "render_voice", args, b"\xcd" * 64, inputs, measure,
                        mutable=(1, 2, 5, 6)) for k in kernels]
        assert ref[0] == asm[0], (count, wet, noise, mod, mode)
        if measure:
            print(f"Voice 32 frames, wet={wet} noise={noise} mode={mode}: C {ref[1]}, PPC {asm[1]} instructions")
        cases += 1
    print(f"PASS {cases} SNES voices, modulation, noise, envelope, saturation and ABI")
    check_gauss(kernels)


def check_gauss(kernels):
    rng = Random(50)
    cases = 0
    for phase, mode in product(range(256), ("direct", "sustain", "release", "loop")):
        dsp = bytearray(128)
        dsp[0:2] = b"\x7f\x80"
        dsp[0x4d] = 1
        dsp[5] = 128 if mode == "sustain" else 0
        dsp[6] = phase % 32
        dsp[7] = rng.randrange(128)
        ram = bytearray(rng.randbytes(65552))
        ram[0:162:9] = b"\x98" * 18
        if mode == "loop":
            ram[0] = 0x9b
            ram[2:4] = b"\0\0"
        if mode == "release":
            ram[9] = 0x99
        pitch = (0, 1, 4096, 8191, 16383, rng.randrange(16384))[phase % 6]
        position = (phase % 8) * 4096 + phase * 16 + rng.randrange(16)
        envelope = (0, 1, 2047, rng.randrange(2048))[phase % 4]
        state = 0 if mode == "direct" else 2
        voice = pack(">5H6Bh", pitch, position, 0, envelope, 0, 7, state,
                     0, 0, 0, phase % 3 * 4, 0)
        history = (b"\x80\x00" * 12, b"\x7f\xff" * 12, rng.randbytes(24))[phase % 3]
        voice += history * 2
        # Extreme signed modulation exercises zero pitch and phase saturation.
        previous = (b"\x80\x00"*32, b"\x7f\xff"*32, rng.randbytes(64),
                    b"\x7f\xff\x80\x00"*16)[phase % 4]
        inputs = (bytes(ram), bytes(dsp), voice, rng.randbytes(64), previous, bytes(256), bytes(256))
        count = 32 if phase & 1 else rng.randint(2, 32)
        measure = mode == "sustain" and phase == 99
        for noise, mod in product((0, 1), repeat=2):
            ref, asm = [run(k, "render_voice", (count, noise, mod), b"\xcd" * 64, inputs, measure,
                            mutable=(1, 2, 5, 6)) for k in kernels]
            assert ref[0] == asm[0], (phase, mode, pitch, count, noise, mod)
            if measure:
                print(f"ADSR sustain 32 frames noise={noise} mod={mod}: C {ref[1]}, PPC {asm[1]} instructions")
            cases += 1
    print(f"PASS {cases} SNES Gaussian and noise runs, all phases, pitch extremes, looping and release")


if __name__ == "__main__":
    main()
