"""Compare GBA direct sound interpolation, timer history and FIFO refill traces."""
from pathlib import Path
import random
from tempfile import TemporaryDirectory

from unicorn import UC_HOOK_BLOCK
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_PC, UC_PPC_REG_LR, UC_PPC_REG_CR
from gba_gb_render import GBA, GUARD, STACK, STOP, OUT, INPUT, build_renderer


def build(folder):
    sound = (GBA / "vba/gba/Sound.cpp").read_text()
    code = """
#include "broadway.h"
namespace PREF {
#define private public
#include "vba/apu/Blip_Buffer.h"
typedef signed char s8;
typedef unsigned char u8;
typedef unsigned short u16;
Blip_Buffer::Blip_Buffer() {}
Blip_Buffer::~Blip_Buffer() {}
Blip_Synth_::Blip_Synth_(short *p, int w): impulses(p), width(w) {}
int SOUND_CLOCK_TICKS=167772, soundTicks;
bool soundInterpolation;
"""
    code += sound[sound.index("class Gba_Pcm {"):sound.index("static Gb_Apu*")]
    code += sound[sound.index("static Blip_Synth"):sound.index("void Gba_Pcm::apply_control")]
    code += sound[sound.index("void Gba_Pcm::end_frame"):sound.index("void Gba_Pcm_Fifo::timer_overflowed")]
    code += sound[sound.index("void Gba_Pcm_Fifo::write_fifo"):sound.index("static void apply_control()")]
    code += """
enum { FIFOA_L=0xA0 };
int requests, silent;
void soundEvent(int reg, u16 data) {
    pcm[(reg-FIFOA_L)>>2].write_fifo(data);
}
void CPUCheckDMA(int, int mask) {
    ++requests;
    if (!silent) {
        for (int i=0; i<8; ++i)
            pcm[mask>>2].write_fifo(((u16*)0x400000)[(8*requests+i)&1023]);
    }
}
"""
    code += sound[sound.index("void Gba_Pcm_Fifo::timer_overflowed"):sound.index("void Gba_Pcm_Fifo::write_control")]
    code += """
extern "C" void PREF_draw(int flags, int start, int amp, int period, int count, int initial, int which, int offset) {
    Blip_Buffer out;
    out.buffer_=(blip_long*)0x300000;
    out.factor_=187;
    out.offset_=offset;
    requests=0;
    silent=flags&8;
    soundInterpolation=flags&1;
    Gba_Pcm_Fifo &f=pcm[which];
    f.timer=flags>>4&1;
    f.which=which;
    f.enabled=!(flags&32);
    f.count=0;
    f.readIndex=f.writeIndex=0;
    f.dac=0;
    for (int i=0; i<16; ++i)
        f.write_fifo(((u16*)0x400000)[i]);
    f.count=initial;
    f.readIndex=(32-initial)&31;
    f.pcm.output=flags&4?0:&out;
    f.pcm.shift=flags>>1&1;
    f.pcm.last_amp=amp;
    f.pcm.last_time=start;
    for (int ch=0; ch<3; ++ch) {
        for (int j=0;j<=512;++j)
            pcm_synth[ch].impulses[j]=((j*17+ch*21)&255)-128;
        pcm_synth[ch].impl.delta_factor=ch+1;
    }
    for (int i=0; i<count; ++i) {
        soundTicks=SOUND_CLOCK_TICKS-i*period;
        f.timer_overflowed(flags&64?i&1:f.timer);
    }
    int* state=(int*)0x310000;
    state[0]=f.pcm.last_time;
    state[1]=f.pcm.last_amp;
    state[2]=f.count;
    state[3]=f.dac;
    state[4]=f.readIndex;
    state[5]=f.writeIndex;
    state[6]=requests;
    for (int i=0; i<32; ++i) state[7+i]=f.fifo[i];
}
}
"""
    return build_renderer(folder, code, "blip")


def main():
    rng = random.Random(1337)
    with TemporaryDirectory() as tmp:
        cpu, symbols = build(Path(tmp))
    saved = {i: 0xabb00000 + i for i in (2, *range(13, 32))}
    saved[1] = STACK
    cases = 384
    for i in range(cases):
        flags = 1 if i < 6 else rng.choice((0, 1, 2, 3, 4, 8, 11, 16, 17, 32, 64, 65))
        period = (512, 1024, 2048, 512, 1024, 2048)[i] if i < 6 else rng.choice(
            (256, 511, 512, 513, 1023, 1024, 1025, 1535, 1536, 1537, 2048))
        count = 167772 // period
        if i >= 6:
            count = rng.randrange(count + 1)
        args = flags, rng.randrange(-2048, 1024), rng.randrange(-128, 128), period, count, rng.randrange(33), i&1, rng.randrange(65536)
        cpu.mem_write(INPUT, bytes(2048) if 3 <= i < 6 else rng.randbytes(2048))
        results, counts = [], []
        for variant in ("ref_draw", "ppc_draw"):
            cpu.mem_write(OUT-32, GUARD + bytes(4096) + GUARD)
            cpu.mem_write(OUT+65536-32, GUARD + bytes(156) + GUARD)
            for reg, val in {**saved, **dict(enumerate(args, 3))}.items():
                cpu.reg_write(UC_PPC_REG_0 + reg, val)
            cpu.reg_write(UC_PPC_REG_LR, STOP)
            cpu.reg_write(UC_PPC_REG_CR, 0x005ab000)
            instructions = 0

            def block(_cpu, _pc, length, _user):
                nonlocal instructions
                instructions += length//4

            if i < 6:
                hook = cpu.hook_add(UC_HOOK_BLOCK, block)
                cpu.ctl_flush_tb()
            cpu.emu_start(symbols[variant], STOP, count=2000000)
            if i < 6:
                cpu.hook_del(hook)
                cpu.ctl_flush_tb()
                counts.append(instructions)
            assert cpu.reg_read(UC_PPC_REG_PC) == STOP
            assert cpu.reg_read(UC_PPC_REG_CR) & 0xfff000 == 0x5ab000
            assert all(cpu.reg_read(UC_PPC_REG_0 + j) == v for j, v in saved.items())
            buffers = []
            for addr, n in ((OUT, 4096), (OUT+65536, 156)):
                assert cpu.mem_read(addr-32, 32) == cpu.mem_read(addr+n, 32) == GUARD
                buffers.append(cpu.mem_read(addr, n))
            results.append(buffers)
        assert results[0] == results[1], (i, args)
        if counts:
            assert counts[1] <= counts[0] if i < 3 else counts[1] < counts[0]*1.01
            print(f"PCM period {period}, silent {i>=3}: C++ {counts[0]} -> PPC {counts[1]}")
    print(f"{cases} GBA direct sound comparisons passed")


if __name__ == "__main__":
    main()
