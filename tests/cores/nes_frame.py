"""Compare FCEUX APU frame sequencer state on big-endian PPC."""
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from nes_engine import DST, NES, build, invoke, words


def source():
    header = (NES / "fceultra/sound.h").read_text()
    env = header[header.rindex("typedef struct {"):header.index("} ENVUNIT;")+10]
    sound = (NES / "fceultra/sound.cpp").read_text()
    frame = sound[sound.index("#if NES_BROADWAY\nstatic_assert(sizeof(ENVUNIT)"):
                  sound.index("void FrameSoundUpdate(void)")]
    return """
#include "kernels.h"
using int32 = int32_t;
using uint8 = uint8_t;
""" + env + """
struct State {
    uint8 regs[16];
    ENVUNIT envelopes[3];
    int32 lengths[4], frequencies[2];
    uint8 enabled[2], counts[2], reload[2], mode, linear;
};
static State *s;
#define PSG s->regs
#define EnvUnits s->envelopes
#define lengthcount s->lengths
#define curfreq s->frequencies
#define sweepon s->enabled
#define SweepCount s->counts
#define SweepReload s->reload
#define TriMode s->mode
#define TriCount s->linear
static void DoSQ1() {}
static void DoSQ2() {}
static void DoNoise() {}
static void DoTriangle() {}
""" + frame + """
extern "C" void tick(State *state, int first, int n) {
    s=state;
    for(int i=0;i<n;++i) FrameSoundStuff((first+i)&3);
}
"""


def main():
    with TemporaryDirectory() as tmp:
        kernels = [build(Path(tmp), portable, source, "tick", "sound_fast.S", "nes_frame_tick")
                   for portable in (True, False)]
    rng = Random(59)
    for i in range(1026):
        regs = bytearray(rng.randbytes(16))
        regs[1] = regs[5] = i & 255
        env = b"".join(bytes([rng.randrange(16), rng.randrange(4), rng.choice([0,1,2,16]),
                              rng.choice([0,1,15])]) + words([rng.randrange(2)]) for _ in range(3))
        lengths = words([rng.choice([-1, 0, 1, 254]) for _ in range(4)])
        freqs = words([rng.choice([7, 8, 1024, 2047, rng.randrange(2048)]) for _ in range(2)])
        flags = bytes([128, (i&1)<<7, i>>8, rng.randrange(9), (i>>5)&1, (i>>6)&1, i&1, rng.randrange(128)])
        if i == 1025:
            # A second long run exercises active positive and negative sweeps.
            regs[1], regs[5] = 0x93, 0xAB
            freqs = words([128, 1500])
            flags = bytes([128, 128, 1, 1, 1, 1, 1, 0])
        data = {DST: bytes(regs) + env + lengths + freqs + flags}
        n = 240 if i >= 1024 else 1 if i < 512 else 17
        args = [DST, i>>9, n]
        ref, asm = [invoke(k, "tick", args, data, n==240) for k in kernels]
        assert ref[0] == asm[0], (i, data, ref[0], asm[0])
        if n == 240:
            print(f"NES {n} frame ticks, PPC instructions: C++ {ref[1]}, assembly {asm[1]}")
    print("PASS NES envelope decay and reload, linear and length counters, sweeps, guards and registers")


if __name__ == "__main__":
    main()
