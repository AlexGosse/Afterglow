"""Check APU clock state and event order at each 6502 instruction boundary."""
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from nes_engine import DELTA, DST, NES, SRC, build, invoke, words


def source():
    sound = (NES / "fceultra/sound.cpp").read_text()
    hook = sound[sound.index("static INLINE void tester("):sound.index("/* Performance note for RDoPCM")]
    return """
#include "kernels.h"
using uint8 = uint8_t;
using uint32 = uint32_t;
using int32 = int32_t;
#define INLINE inline
namespace std { template<class T> T min(T a,T b) { return a<b?a:b; } }
static int32 fhcnt, fhinc, DMCacc, DMCPeriod, DMCSize;
static uint32 DMCAddress, soundtsoffs, timestamp;
static uint8 DMCFormat, DMCDMABuf, DMCShift, DMCBitCount, RawDALatch, SIRQStat;
static char DMCHaveDMA, DMCHaveSample;
static struct { int SndRate; } FSettings;
static uint32 *logptr;
enum { FCEU_IQDPCM=128 };
static __attribute__((noinline)) uint8 event(uint32 id) {
    *logptr++=id;
    *logptr++=fhcnt;
    *logptr++=DMCacc;
    *logptr++=DMCSize;
    *logptr++=soundtsoffs;
    *logptr++=timestamp;
    *logptr++=RawDALatch;
    *logptr++=DMCShift;
    return (id ^ timestamp) & 255;
}
static void FrameSoundUpdate() { event(1); }
static void PrepDPCM() { event(2); DMCAddress=0x4123; DMCSize=17; }
static uint8 X6502_DMR(uint32 addr) { ++timestamp; return event(addr); }
static void X6502_IRQBegin(uint32 irq) { event(irq); }
static void DoPCM() { event(3); }
// Production calls cross the x6502.cpp / sound.cpp translation unit boundary.
void __attribute__((noinline)) FCEU_SoundCPUHook(int);
""" + hook + """
extern "C" void run(uint32 *s, const uint8 *cycles, int n, uint32 *log) {
    fhcnt=s[0]; fhinc=s[1]; DMCacc=s[2]; DMCPeriod=s[3];
    DMCSize=s[4]; DMCAddress=s[5]; DMCFormat=s[6]; DMCHaveDMA=s[7];
    DMCHaveSample=s[8]; DMCDMABuf=s[9]; DMCShift=s[10]; DMCBitCount=s[11];
    RawDALatch=s[12]; soundtsoffs=s[13]; timestamp=s[14]; FSettings.SndRate=s[15];
    SIRQStat=0; logptr=log;
    for(int i=0;i<n;i++) {
        timestamp+=cycles[i];
        FCEU_SoundCPUHook(cycles[i]);
    }
    s[0]=fhcnt; s[2]=DMCacc; s[4]=DMCSize; s[5]=DMCAddress;
    s[7]=DMCHaveDMA; s[8]=DMCHaveSample; s[9]=DMCDMABuf;
    s[10]=DMCShift; s[11]=DMCBitCount; s[12]=RawDALatch;
    s[13]=soundtsoffs; s[14]=timestamp; s[16]=SIRQStat;
    s[17]=logptr-log;
}
"""


def main():
    with TemporaryDirectory() as tmp:
        kernels = [build(Path(tmp), portable, source, "run", "sound_fast.S", "nes_pulse")
                   for portable in (True, False)]
    rng = Random(420)

    def compare(state, cycles, label=""):
        logs = 32768 if label else 2048
        data = {SRC: bytes(cycles), DST: words(state + [0, 0]), DELTA: bytes(logs)}
        args = [DST, SRC, len(cycles), DELTA]
        ref, asm = [invoke(k, "run", args, data, bool(label)) for k in kernels]
        assert ref[0] == asm[0], (state, cycles[:8], ref[0][DST], asm[0][DST])
        if label:
            print(f"NES APU {label} {len(cycles)} calls, PPC instructions: "
                  f"C++ {ref[1]}, assembly {asm[1]}")

    for i in range(1024):
        state = [rng.choice([1, 96, 97, 178980]), 178980, rng.choice([-1, 0, 1, 2, 3, 428]),
                 rng.choice([50, 54, 428]), rng.choice([0, 1, 5]), 0x7fff, i & 192,
                 i & 1, (i >> 1) & 1, rng.randrange(256), rng.randrange(256), (i >> 2) & 7,
                 rng.choice([0, 1, 2, 63, 125, 126, 127]), i & 7, i & 15, i & 32]
        compare(state, [2, 0, 3, 17, 255, 1, 100])
    for size, period, label in ((0, 428, "idle"), (80, 54, "DMC playback")):
        compare([178980, 178980, 1, period, size, 0x5000, 128, 0, 0, 0, 0, 0, 63, 485, 0, 48000],
                [rng.randrange(2, 8) for _ in range(4096)], label)
    print("PASS NES frame clock, DMC latch, DMA reads, IRQ, PCM timing, guards and registers")


if __name__ == "__main__":
    main()
