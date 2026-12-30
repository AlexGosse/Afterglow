"""Compare the mapper 19 high-quality expansion mixer with FCEUX on PPC."""
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from nes_engine import DELTA, DST, NES, SRC, build, invoke, words


def source():
    board = (NES / "fceultra/boards/n106.cpp").read_text()
    mixer = board[board.index("#define TOINDEX"):
                  board.index("static void DoNamcoSound(int32 *Wave, int Count) {")]
    return """
#include "kernels.h"
using int32 = int32_t;
using uint32 = uint32_t;
using uint8 = uint8_t;
#define INLINE inline
static int32 *WaveHi, *vcount, CVBC;
static uint32 SOUNDTS, *PlayIndex, *FreqCache, *EnvCache, *LengthCache;
static uint8 *IRAM;
""" + mixer + """
extern "C" void render(int32 *wave, uint32 *state, uint8 *ram, uint32 end) {
    WaveHi=wave;
    PlayIndex=state;
    vcount=(int32 *)(state+8);
    CVBC=state[16];
    IRAM=ram;
    FreqCache=(uint32 *)(ram+128);
    EnvCache=FreqCache+8;
    LengthCache=EnvCache+8;
    SOUNDTS=end;
    DoNamcoSoundHQ();
    state[16]=CVBC;
}
"""


def main():
    with TemporaryDirectory() as tmp:
        kernels = [build(Path(tmp), portable, source, "render", "sound_fast.S", "nes_n163")
                   for portable in (True, False)]
    rng = Random(163)

    def compare(channels, n, timer, enabled=255, measure=False):
        ram = bytearray(rng.randbytes(128))
        freq, env, length, phase = [], [], [], []
        for i in range(8):
            base = 64 + 8*i
            if enabled & (1 << i):
                ram[base+4] |= 0x20
                ram[base+7] |= 1
            elif i & 1:
                ram[base+7] &= 0xf0
            else:
                ram[base+4] &= 0x1f
            if i == 7:
                ram[base+7] = ((channels-1) << 4) | (ram[base+7] & 15)
                ram[base+6] = 255
                ram[base+4] |= 0xfc
            freq.append(ram[base] | (ram[base+2] << 8) | ((ram[base+4] & 3) << 16))
            env.append((ram[base+7] & 15) * 576716)
            length.append(256 - (ram[base+4] & 252))
            # A register write can shorten a waveform without resetting phase.
            phase.append(rng.randrange(256 << 17))
        start = rng.randrange(8)
        timers = [timer]*8 if timer is not None else [rng.randrange(120) for _ in range(8)]
        state = phase + timers + [start]
        data = {DST: rng.randbytes(4*(start+n)), DELTA: words(state),
                SRC: bytes(ram) + words(freq + env + length)}
        args = [DST, DELTA, SRC, start+n]
        ref, asm = [invoke(k, "render", args, data, measure) for k in kernels]
        assert ref[0] == asm[0], (channels, n, timer, enabled, ref[0][DELTA], asm[0][DELTA])
        if measure:
            print(f"Namco 163 channels={channels}, {n} cycles, PPC instructions: "
                  f"C++ {ref[1]}, assembly {asm[1]}")

    for channels in range(1, 9):
        for n in (0, 1, 2, 7, 8, 15, 16, 59, 60, 61, 130):
            for timer in (0, 1, 2, 2*n-1, 2*n, 2*n+1, 15*channels-1):
                compare(channels, n, timer)
        for _ in range(32):
            compare(channels, rng.randrange(512), None, rng.randrange(256))
        compare(channels, 257, 0, 0)
        if channels in (1, 4, 8):
            compare(channels, 30000 // channels, 0, measure=True)
    print("PASS Namco 163 samples, phase, timers, cursor, bounds and registers")


if __name__ == "__main__":
    main()
