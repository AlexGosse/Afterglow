"""Compare oscillator phase, timers, final amplitudes and every resampled impulse."""
from pathlib import Path
import random
import struct
from tempfile import TemporaryDirectory

from unicorn import UC_HOOK_BLOCK
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_PC, UC_PPC_REG_LR, UC_PPC_REG_CR
from gba_gb_render import GBA, GUARD, STACK, STOP, OUT, INPUT, build_renderer


def build(folder):
    apu = GBA / "vba/apu"
    header = (apu / "Gb_Oscs.h").read_text()
    cpp = (apu / "Gb_Oscs.cpp").read_text()
    code = """
#include "broadway.h"
#include "vba/apu/blargg_config.h"
namespace PREF {
#define private public
#include "vba/apu/Blip_Buffer.h"
typedef unsigned char byte;
struct Gb_Apu { enum {mode_dmg,mode_cgb,mode_agb}; };
Blip_Buffer::Blip_Buffer() {}
Blip_Buffer::~Blip_Buffer() {}
Blip_Synth_::Blip_Synth_(short *p, int w): impulses(p), width(w) {}
""" + header[header.index("#ifndef GB_APU_OVERCLOCK"):header.index("inline int Gb_Wave::read")].replace(
        "BOOST::uint8_t", "unsigned char")
    code += cpp[cpp.index("inline void Gb_Osc::update_amp"):cpp.index("// Units")]
    code += cpp[cpp.index("void Gb_Square::run"):] + """
extern "C" void PREF_draw(int kind, int mode, int phase, int delay, int end, int split, int vol, int flags) {
    end *= Gb_Osc::clk_mul;
    split *= Gb_Osc::clk_mul;
    if (split && split < end) split += phase % Gb_Osc::clk_mul;
    Gb_Square square;
    Gb_Wave wave;
    Gb_Noise noise;
    Gb_Osc* osc = &square;
    if (kind==1) osc=&wave;
    if (kind==2) osc=&noise;
    wave.wave_ram=(byte*)0x400020;
    wave.agb_mask=mode==2?255:0;
    wave.sample_buf=0x34;
    square.volume=noise.volume=vol;
    noise.divider=phase;
    osc->last_amp=-2;
    osc->dac_off_amp=-7;
    osc->enabled=flags&1;
    osc->phase=phase;
    osc->mode=mode;
    osc->regs=(byte*)0x400000;
    osc->delay=delay * Gb_Osc::clk_mul;
    Blip_Buffer out;
    out.buffer_=(blip_long*)0x300000;
    const unsigned* config=(const unsigned*)0x400040;
    out.factor_=config[0];
    out.offset_=config[1];
    osc->output=flags&2?0:&out;
    Gb_Osc::Good_Synth good;
    Gb_Osc::Med_Synth med;
    for (int i=0;i<385;++i) good.impulses[i]=((i*13)&255)-128;
    for (int i=0;i<257;++i) med.impulses[i]=((i*17)&255)-128;
    good.impl.delta_factor=3;
    med.impl.delta_factor=config[2];
    osc->good_synth=&good;
    osc->med_synth=&med;
    if (kind==0) { square.run(0,split); square.run(split,end); }
    if (kind==1) { wave.run(0,split); wave.run(split,end); }
    if (kind==2) { noise.run(0,split); noise.run(split,end); }
    int* state=(int*)0x310000;
    state[0]=osc->phase;
    state[1]=osc->delay;
    state[2]=osc->last_amp;
    state[3]=wave.sample_buf;
    state[4]=noise.divider;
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
    cases = 1536 + 2*4*8*17*2
    for i in range(cases):
        kind = i % 3
        regs = bytearray(rng.randbytes(64))
        phase = rng.randrange((8, 64, 32768)[kind])
        delay = rng.randrange(65)
        end = rng.randrange(4097)
        split = rng.randrange(end+1)
        vol = rng.randrange(16)
        flags = rng.choice((0, 1, 1, 1, 2, 3))
        mode = rng.randrange(3)
        if i % 7 < 4:
            regs[0] |= 128
            regs[4] |= 7
            if kind < 2:
                regs[3] |= 224
            flags = 1
        if i < 6:
            regs[:5] = bytes([224, 128, 32, (248, 240, 8 if i > 2 else 0)[kind], 7])
            mode, delay, end, split, vol, flags = 2, 0, 70224, 18891, 13, 1
            if i == 4:
                regs[32:] = bytes([0x55])*32
        # Exercise every phase in both 64-sample bank orders. End on
        # either nibble or exactly at a period boundary.
        if 6 <= i < 262:
            kind, mode, phase, delay, flags = 1, 2, i % 64, 0, 1
            regs[:5] = bytes([160 | (i & 64), 0, 128, 240, 7])
            end = 32 if i < 134 else 33
            split = 32
        if i >= 1536:
            # Both polarities and every duty/phase with and without a
            # sample on the boundary of each tick over two cycles.
            index = i - 1536
            channel, boundary = divmod(index, 34)
            mode, phase = (channel // 32) * 2, channel % 8
            kind, delay, flags, vol = 0, 0, 1, 15
            regs[:5] = bytes([0, ((channel // 8) % 4) << 6, 240, 248, 7])
            end = 32 * (boundary // 2) + boundary % 2
            split = end // 2
        args = kind, mode, phase, delay, end, split, vol, flags
        cpu.mem_write(INPUT, bytes(regs))
        config = (187, 12345, 7) if i < 6 else (rng.randint(1, 2048), rng.randrange(65536), rng.randrange(1024))
        cpu.mem_write(INPUT+64, struct.pack(">3I", *config))
        results, counts = [], []
        for variant in ("ref_draw", "ppc_draw"):
            cpu.mem_write(OUT-32, GUARD + bytes(4096) + GUARD)
            cpu.mem_write(OUT+65536-32, GUARD + bytes(20) + GUARD)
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
            for addr, n in ((OUT, 4096), (OUT+65536, 20)):
                assert cpu.mem_read(addr-32, 32) == cpu.mem_read(addr+n, 32) == GUARD
                buffers.append(cpu.mem_read(addr, n))
            results.append(buffers)
        assert results[0] == results[1], (i, args)
        if counts:
            name = ("square", "wave", "noise")[kind]
            assert counts[1] < counts[0], (name, counts)
            print(f"{name} frame {i}: C++ {counts[0]} -> PPC {counts[1]}")
    print(f"{cases} oscillator comparisons passed")


if __name__ == "__main__":
    main()
