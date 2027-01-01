"""Trace the GB/GBA stereo mixer through Afterglow's six-piece audio queue."""
from pathlib import Path
import random
import struct
from tempfile import TemporaryDirectory

from unicorn import UC_HOOK_BLOCK
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_LR, UC_PPC_REG_PC, UC_PPC_REG_MSR
from gba_blip import mixer_source
from gba_frame import frame_source
from gba_gb_render import GBA, GUARD, STACK, STOP, build_renderer

OUT, INPUT = 0x380000, 0x540000


def build(folder):
    driver = (GBA / "gba.cpp").read_text()
    sound = (GBA / "vba/gba/Sound.cpp").read_text()
    stereo = (GBA / "stereo.h").read_text()
    # Use the actual collector methods, with a concrete driver in this
    # freestanding fixture. Only the dynamic rate is adjustable for testing.
    collector = driver[driver.index("#define PIECE"):driver.index("static Collect collect;")]
    collector = collector.replace(" : public EmulatorAudioDriver", "").replace("override", "")
    collector = collector.replace("return 1.0;", "return rate;")
    sound = sound.replace("latency buildup.\n\t\t\tbuffer->read", "latency buildup.\n\t\t\tbuffer->drop")
    assert "buffer->drop_samples" in sound
    code = '#include "vba/common/Types.h"\n#include "broadway.h"\n' + mixer_source() + """
#define RATE 32000
static unsigned dropped, resumes;
static bool soundPaused;
static double rate;
static const long soundSampleRate=RATE;
void soundResume() { ++resumes; soundPaused=false; }
""" + stereo[stereo.index("/* VBA supplies"):] + collector + """
static Collect collect;
static Collect *const soundDriver=&collect;
struct Multi_Buffer {
    Stereo_Mixer mixer;
    int total;
    int samples_avail() { return total - 2*mixer.samples_read; }
    void read_samples(blip_sample_t *out, long count) {
        mixer.read_pairs(out, count/2);
    }
    void drop_samples(blip_sample_t *out, long count) {
        ++dropped;
        read_samples(out, count);
    }
};
""" + sound[sound.index("static blip_sample_t temp_buf"):sound.index("static void apply_filtering()")] + """
static Multi_Buffer *running;
static void tick() {
    running->total += 320*2; // 1/100 s of stereo at 32 kHz
    flush_samples(running);
}
extern "C" void PREF_frame(int,int,int,int);
extern "C" void PREF_draw(int active, int frames, int queued, int adjust, int split) {
    Multi_Buffer buffer;
    Buffer channels[3];
    blip_long *state=(blip_long*)0x390000;
    for (int i=0; i<3; ++i) {
        buffer.mixer.bufs[i]=channels+i;
        channels[i].buffer_=(blip_long*)(0x540000+i*32768);
        channels[i].reader_accum_=state[i];
        channels[i].bass_shift_=9;
        channels[i].active=active & (1<<i);
    }
    buffer.mixer.samples_read=0;
    soundPaused=true;
    dropped=resumes=0;
    pieces=queued;
    rate=adjust==0 ? 1.0 : (adjust<0 ? 0.995 : 1.005);
    buffer.total=split*2;
    if (frames<0) {
        running=&buffer;
        PREF_frame(1,1,1,1);
    } else {
        flush_samples(&buffer);
        buffer.total=frames*2;
        flush_samples(&buffer);
    }
    for (int i=0; i<3; ++i) state[i]=channels[i].reader_accum_;
    state[3]=buffer.mixer.samples_read;
    state[4]=pieces; state[5]=dropped; state[6]=resumes; state[7]=soundPaused;
}
}
"""
    # Read the queue directly rather than count the harness's copy loop.
    code = code.replace("static s16 sound[PIECES * PIECE * 2] __attribute__((aligned(32)));",
                        "#define sound ((s16*)0x380000)")
    code = code.replace("namespace PREF {", "namespace PREF_mixer {")
    code += "\n#undef sound\n" + frame_source().replace("PREF_draw", "PREF_frame").replace(
        "void psoundTickfn() { ++sound; }", "void psoundTickfn() { ++sound; PREF_mixer::tick(); }")
    return build_renderer(folder, code, "blip stereo video affine objects")


def main():
    with TemporaryDirectory() as tmp:
        cpu, symbols = build(Path(tmp))
    cpu.reg_write(UC_PPC_REG_MSR, cpu.reg_read(UC_PPC_REG_MSR) | 0x2000)
    rng = random.Random(619)
    for ch in range(3):
        stream = struct.pack(">8192i", *(rng.randint(-900000, 900000) for _ in range(8192)))
        cpu.mem_write(INPUT+ch*32768, stream)
    initial = rng.randbytes(533 * 6 * 4)
    cases = [(0,1066,0,0,533), (3,1066,0,0,533), (3,7*533,0,0,533)]
    for _ in range(128):
        frames = rng.choice((0,1,532,533,534,1066,3200,4264))
        cases.append((rng.randrange(4),frames,rng.randrange(7),rng.choice((-1,0,1)),
                      rng.randrange(frames+1)))
    cases.append((3,-1,0,0,128))
    memory = bytearray(rng.randbytes(0x81000))
    for i in range(128):
        struct.pack_into("<4H", memory, 0x80000+i*8, i*11%160, 0x4000 | (i*13%240), 512+(i*4%480),0)
    cpu.mem_write(0x600000, rng.randbytes(0x20000))
    for index, args in enumerate(cases):
        active_frame = args[1] < 0
        result, counts = [], []

        def block(_cpu, _pc, size, _data):
            nonlocal count
            count += size // 4

        for variant in ("ref_draw", "ppc_draw"):
            count = 0
            if index < 3 or active_frame:
                hook = cpu.hook_add(UC_HOOK_BLOCK, block)
                cpu.ctl_flush_tb()
            if active_frame:
                cpu.mem_write(0x400000, bytes(memory))
                cpu.mem_write(0x300000, bytes(0x32000))
            cpu.mem_write(OUT-32, GUARD+initial+GUARD)
            cpu.mem_write(OUT+65536, struct.pack(">3i", 1000000,-800000,400000))
            cpu.reg_write(UC_PPC_REG_0+1, STACK)
            for reg, val in enumerate(args, 3):
                cpu.reg_write(UC_PPC_REG_0+reg, val)
            cpu.reg_write(UC_PPC_REG_LR, STOP)
            cpu.emu_start(symbols[variant], STOP, timeout=30000000)
            assert cpu.reg_read(UC_PPC_REG_PC) == STOP
            if index < 3 or active_frame:
                cpu.hook_del(hook)
                cpu.ctl_flush_tb()
                counts.append(count)
            assert cpu.mem_read(OUT-32,32) == cpu.mem_read(OUT+len(initial),32) == GUARD
            state = struct.unpack(">8i", cpu.mem_read(OUT+65536,32))
            batch = int(533 * (1.0 + args[3]*0.005))
            written = (128 + 3*320 if active_frame else args[1]) // batch
            display = None
            if active_frame:
                frame = struct.unpack(">35I",cpu.mem_read(0x330000,140))
                assert frame[:2] == (2,2) and frame[4] == 3, frame
                display = frame, cpu.mem_read(0x300000,0x32000), cpu.mem_read(0x400000,len(memory))
            assert state[3:] == (written*batch,min(args[2]+written,6),
                                  max(0,args[2]+written-6),1,0), (args,state)
            result.append((state,cpu.mem_read(OUT,len(initial)),display))
        assert result[0] == result[1], args
        if counts:
            print(args, *counts)
    print("PASS",len(cases),"audio queue traces, stereo pairs, dropped pieces and filter history")


if __name__ == "__main__":
    main()
