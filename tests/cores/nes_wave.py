"""Run FCEUX high-quality pulse, noise and triangle synthesis against C++."""
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from nes_engine import DELTA, DST, build, invoke, NES, words


def source():
    sound = (NES / "fceultra/sound.cpp").read_text()

    def section(start, end):
        return sound[sound.index(start):sound.index(end, sound.index(start))]

    return """
#include "kernels.h"
using int32 = int32_t;
using uint32 = uint32_t;
using uint16 = uint16_t;
using uint8 = uint8_t;
#define INLINE inline
static uint32 ChannelBC[5], SOUNDTS;
static int32 *WaveHi, wlcount[4], lengthcount[4];
static uint8 PSG[16], PAL;
static uint8 TriCount;
static int32 tristep;
static struct { int Square1Volume, Square2Volume, NoiseVolume, TriangleVolume; } FSettings;
static struct { uint8 Speed, Mode, decvolume; } EnvUnits[3];
""" + section("static const int RectDuties", "static uint8 fcnt") + \
        section("extern const uint32 NoiseFreqTableNTSC", "static const uint32 NTSCDMCTable") + \
        section("int CheckFreq(", "static void SQReload(") + \
        section("static INLINE void AddRun(", "void RDoPCM(") + \
        section("#if NES_BROADWAY\n/* Counter", "static void RDoSQ1(") + \
        section("static void RDoTriangle(", "static void RDoTriangleNoisePCMLQ(") + \
        section("static void RDoNoise(", "DECLFW(Write_IRQFM)") + """
extern "C" void render(int32 *buf, int32 *s, int ch, uint32 end, int freq,
                       int mode, int volume, int level) {
    WaveHi=buf;
    SOUNDTS=end;
    wlcount[ch]=s[0];
    ChannelBC[ch]=s[2];
    lengthcount[ch]=s[3];
    unsigned unit=ch==3 ? 2 : ch;
    EnvUnits[unit].Speed=EnvUnits[unit].decvolume=level;
    EnvUnits[unit].Mode=mode&1;
    if(ch==3) {
        nreg=s[1];
        PSG[14]=freq | (mode&128);
        PAL=mode&1;
        FSettings.NoiseVolume=volume;
        RDoNoise();
        s[1]=nreg;
    } else if(ch==2) {
        tristep=s[1];
        TriCount=mode;
        PSG[10]=freq;
        PSG[11]=freq>>8;
        FSettings.TriangleVolume=volume;
        RDoTriangle();
        s[1]=tristep;
    } else {
        RectDutyCount[ch]=s[1];
        PSG[ch*4]=mode;
        PSG[ch*4+1]=8;
        curfreq[ch]=freq;
        FSettings.Square1Volume=FSettings.Square2Volume=volume;
        RDoSQ(ch);
        s[1]=RectDutyCount[ch];
    }
    s[0]=wlcount[ch];
    s[2]=ChannelBC[ch];
}
"""


def main():
    with TemporaryDirectory() as tmp:
        asm = Path(tmp) / "wave.S"
        asm.write_text('#include "kernels.S"\n#include "sound_fast.S"\n')
        kernels = [build(Path(tmp), portable, source, "render", asm, "nes_pulse")
                   for portable in (True, False)]
    rng = Random(41)

    def compare(ch, n, timer, phase, freq, mode, volume=256, level=15, enabled=1, label=""):
        start = rng.randrange(8)
        args = [DST, DELTA, ch, start+n, freq, mode, volume, level]
        state = [timer, phase, start, enabled]
        data = {DST: rng.randbytes(4*(start+n)), DELTA: words(state)}
        ref, asm = [invoke(k, "render", args, data, bool(label)) for k in kernels]
        assert ref[0] == asm[0], (args, state, ref[0][DELTA], asm[0][DELTA])
        if label:
            print(f"NES {label}, {n} cycles, PPC instructions: C++ {ref[1]}, assembly {asm[1]}")

    for ch in (0, 1, 3):
        for mode in ((0, 1, 128, 129) if ch == 3 else (0, 64, 128, 192)):
            for n in range(35):
                for t in (-1, 0, 1, n, n+1):
                    compare(ch, n, t, 0x4123 if ch == 3 else n % 8, 0 if ch == 3 else 8, mode)
        for _ in range(250):
            compare(ch, rng.randrange(2049), rng.randrange(1, 130),
                    rng.randrange(65536 if ch == 3 else 8), rng.randrange(16 if ch == 3 else 2048),
                    rng.randrange(256), rng.randrange(257), rng.randrange(16), rng.randrange(2))
    for period in (1, 2, 3, 4, 5, 6, 7, 8, 9, 27, 2048):
        for step in range(32):
            for timer in (-1, 0, 1, 131, 132):
                compare(2, 131, timer, 0x7fffffe0 + step, period-1, 1, rng.randrange(257))
        for n in (0, 1, 7, 8, 13, 256):
            compare(2, n, 1, 15, period-1, 0)
            compare(2, n, 1, 16, period-1, 1, enabled=0)
        compare(2, 30000, 1, 0, period-1, 1, label=f"triangle period {period}")
    for freq in (8, 95, 2047):
        compare(1, 30000, 5, 1, freq, 128, label=f"pulse period {(freq+1)*2}")
    for freq in (0, 1, 5, 15):
        compare(3, 30000, 5, 1, freq, 0, label=f"NTSC noise index {freq}")
    print("PASS NES waveform samples, counters, phase, LFSR, bounds and registers")


if __name__ == "__main__":
    main()
