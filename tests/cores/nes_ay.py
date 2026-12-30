"""Sunsoft 5B mapper 69 high-quality tone generation, tested on PPC."""
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from nes_engine import DELTA, DST, NES, SRC, build, invoke, words


def source():
    board = (NES / "fceultra/boards/69.cpp").read_text()
    tone = board[board.index("#if NES_BROADWAY\nextern"):board.index("static void AYSound(int Count) {")]
    render = board[board.index("static void AYSoundHQ(void) {"):board.index("static void AYHiSync(")]
    return """
#include "kernels.h"
using int32 = int32_t;
using uint32 = uint32_t;
static uint32 SOUNDTS;
static int32 *WaveHi, *vcount, *dcount, *CAYBC;
static const uint8_t *sreg;
""" + tone + render + """
extern "C" void mix(int32 *buf, int32 *state, const uint8_t *regs, uint32 end) {
    WaveHi=buf;
    vcount=state;
    dcount=state+3;
    CAYBC=state+6;
    sreg=regs;
    SOUNDTS=end;
    AYSoundHQ();
}
"""


def main():
    with TemporaryDirectory() as tmp:
        kernels = [build(Path(tmp), portable, source, "mix", "sound_fast.S", "nes_ay_tone")
                   for portable in (True, False)]
    rng = Random(69)

    def compare(n, timer, mask, frequency=None):
        regs = bytearray(rng.randbytes(14))
        regs[7] = mask
        if frequency is not None:
            for ch in range(3):
                regs[2*ch:2*ch+2] = frequency.to_bytes(2, "little")
                regs[8+ch] = 15
        else:
            regs[8+mask%3] = 0  # Muted tones still advance when enabled.
        state = [timer, 0, 1, 1, 0, 1, 0, rng.randrange(n+1), rng.randrange(n+1)]
        if frequency is not None:
            state[-2:] = [0, 0]
        data = {DST: rng.randbytes(4*n), DELTA: words(state), SRC: bytes(regs)}
        args = [DST, DELTA, SRC, n]
        ref, asm = [invoke(k, "mix", args, data, frequency is not None) for k in kernels]
        assert ref[0] == asm[0], (args, state, regs, ref[0][DELTA], asm[0][DELTA])
        if frequency is not None:
            print(f"Sunsoft 5B, 3 tones, period {(frequency+1)*16}, {n} cycles, "
                  f"PPC instructions: C++ {ref[1]}, assembly {asm[1]}")

    for n in (0, 1, 2, 7, 8, 15, 16, 17, 31, 32, 33, 127, 2048):
        for timer in (-1, 0, 1, n-1, n, n+1, 65536):
            for mask in range(8):
                compare(n, timer, mask)
    for frequency in (0, 1, 15, 4095):
        compare(30000, 0, 0, frequency)
    print("PASS Sunsoft 5B tone samples, timers, output phases, cursors, guards and registers")


if __name__ == "__main__":
    main()
