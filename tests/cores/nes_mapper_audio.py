"""Compare MMC5 and VRC6 pulse timers, phase and in-place audio on Broadway."""
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from nes_engine import NES, DST, DELTA, build, invoke, words


def source():
    boards = NES / "fceultra/boards"
    m = (boards / "mmc5.cpp").read_text()
    v = (boards / "vrc6.cpp").read_text()
    return """
#include "kernels.h"
typedef int32_t int32;
typedef uint32_t uint32;
typedef uint16_t uint16;
typedef uint8_t uint8;
#define INLINE inline
static int32 *WaveHi;
static uint32 SOUNDTS;
static int32 cvbc[3], vcount[3], dcount[2];
static uint8 vpsg1[8], vpsg2[3];
""" + m[m.rindex("typedef struct", 0, m.index("} MMC5APU;")):m.index("static void Do5PCM() {")] + m[
        m.index("static void Do5PCMHQ() {"):m.index("static DECLFW(Mapper5_SW) {")] + m[
        m.index("static void Do5SQHQ(int P) {"):m.index("void MMC5RunSoundHQ(void) {")] + v[
        v.index("static INLINE void DoSQVHQ(int x) {"):v.index("static void DoSQV1HQ(void) {")] + v[
        v.index("static void DoSawVHQ(void) {"):v.index("void VRC6Sound(int Count) {")].replace(
        "static uint8 b3 = 0;", "uint8 b3 = state[2];").replace(
        "static int32 phaseacc = 0;", "int32 phaseacc = state[3];").replace(
        "DoSawVHQ(void)", "DoSawVHQ(int32 *state)").replace(
        "cvbc[2] = SOUNDTS;", "state[2] = b3; state[3] = phaseacc; cvbc[2] = SOUNDTS;") + """
extern "C" void render(int32 *out, int32 *state, int end, int mode, int reg, int period) {
    WaveHi = out;
    SOUNDTS = end;
    if (mode == 0) {
        MMC5Sound.BC[0] = state[0];
        MMC5Sound.vcount[0] = state[1];
        MMC5Sound.dcount[0] = state[2];
        MMC5Sound.env[0] = reg;
        MMC5Sound.wl[0] = period - 1;
        MMC5Sound.running = 1;
        Do5SQHQ(0);
        state[0] = MMC5Sound.BC[0];
        state[1] = MMC5Sound.vcount[0];
        state[2] = MMC5Sound.dcount[0];
    } else if (mode == 1) {
        cvbc[1] = state[0]; vcount[1] = state[1]; dcount[1] = state[2];
        vpsg1[4] = reg; vpsg1[5] = period - 1; vpsg1[6] = 128 | ((period - 1) >> 8);
        DoSQVHQ(1);
        state[0] = cvbc[1]; state[1] = vcount[1]; state[2] = dcount[1];
    } else if (mode == 2) {
        MMC5Sound.BC[2] = state[0];
        MMC5Sound.raw = reg;
        MMC5Sound.rawcontrol = period;
        Do5PCMHQ();
        state[0] = MMC5Sound.BC[2];
    } else {
        cvbc[2] = state[0]; vcount[2] = state[1];
        vpsg2[0] = reg; vpsg2[1] = period - 1; vpsg2[2] = 128 | ((period - 1) >> 8);
        DoSawVHQ(state);
        state[0] = cvbc[2]; state[1] = vcount[2];
    }
}
"""


def main():
    with TemporaryDirectory() as tmp:
        kernels = [build(Path(tmp), portable, source, "render", "kernels.S", "nes_mmc5_pulse")
                   for portable in (True, False)]
    rng = Random(105)
    for mode in range(4):
        for i in range(515):
            measure = i >= 512
            period = (8 if mode == 0 else 4, 16, 173)[i-512] if measure else rng.choice(
                (1, 2, 3, 4, 7, 8, 16, 64, 4096))
            reg = 0x4f if measure else rng.randrange(256)
            start = rng.randrange(9)
            end = 30000 if measure else rng.randrange(257)
            state = words((start, rng.randint(-2, 20), rng.randrange((8, 16, 1, 7)[mode]),
                           rng.randrange(379)))
            buffers = {DST: rng.randbytes(4 * end), DELTA: state}
            args = [DST, DELTA, end, mode, reg, period]
            c, asm = [invoke(k, "render", args, buffers, measure) for k in kernels]
            assert c[0] == asm[0], (args, state)
            if measure:
                assert asm[1] < c[1]
                print(f"Mapper audio {mode} period {period} C++ {c[1]} PPC {asm[1]}")
    print("PASS 2060 mapper pulse, saw and PCM cases")


if __name__ == "__main__":
    main()
