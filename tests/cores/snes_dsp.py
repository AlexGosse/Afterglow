"""Check stereo echo feedback, FIR history and final S-DSP output."""
from itertools import product
from pathlib import Path
from random import Random
from struct import pack
from tempfile import TemporaryDirectory

from snes_color import build_ppu, run

WRAPPERS = """
#include "engine.c"
void *inputs[] = { A.ram, A.dsp, &A.echoAt, mix, echo, made };
void render_echo(U32 *out, U32 count, U32 room)
{
    madeN = SOUND_MAX - room;
    echoRun(count);
    *out = madeN;
}
"""


def main():
    with TemporaryDirectory() as tmp:
        kernels = [build_ppu(Path(tmp), portable, WRAPPERS, "audio.S",
                             ("render_echo",), "ag_snes_echo") for portable in (True, False)]
    rng = Random(47)
    cases = 0
    for count, flags, (offset, length), taps in product(
            (0, 1, 2, 7, 31, 32), (0, 32, 64, 96),
            ((0, 0), (2044, 2048), (252, 4096), (254, 4096)), (0, 1, 2, 3)):
        dsp = bytearray(rng.randbytes(128))
        dsp[0x6c] = flags
        dsp[0x6d] = 255
        dsp[0x7d] = (0, 1, 255, 7)[taps]
        if taps != 1:
            dsp[15::16] = bytes([128 if taps == 2 else 0]) * 8
        if taps == 2:
            dsp[0x0d] = 128
        if taps == 3:
            dsp[15] = 127
        state = pack(">HH", offset, length) + rng.randbytes(64) + bytes([rng.randrange(8)])
        mix, echo = (pack(">64i", *(rng.randrange(-32768, 32768) for _ in range(64)))
                     for _ in range(2))
        inputs = (rng.randbytes(65552), bytes(dsp), state, mix, echo, rng.randbytes(8192))
        measure = count == 32 and not flags and offset == 252
        room = 32 if measure else rng.choice((0, 1, 16, 32, 2048))
        ref, asm = [run(k, "render_echo", (count, room), bytes(4), inputs, measure,
                        mutable=(0, 2, 5)) for k in kernels]
        assert ref[0] == asm[0], (count, flags, offset, length, taps, room)
        if measure:
            mode = ("zero", "random", "all -128", "single")[taps]
            print(f"Echo 32 stereo frames, {mode} taps: C {ref[1]}, PPC {asm[1]} instructions")
        cases += 1
    print(f"PASS {cases} SNES echo runs, feedback, mute, RAM rollover, output capacity and ABI")


if __name__ == "__main__":
    main()
