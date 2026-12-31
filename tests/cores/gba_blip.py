"""Compare VBA's two Blip_Buffer mixer paths and persistent filter state."""
from pathlib import Path
import random
import struct
from tempfile import TemporaryDirectory

from unicorn import UC_HOOK_BLOCK
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_PC, UC_PPC_REG_LR, UC_PPC_REG_CR
from gba_gb_render import GBA, GUARD, STACK, STOP, OUT, INPUT, build_renderer


def mixer_source():
    cpp = (GBA / "vba/apu/Multi_Buffer.cpp").read_text()
    return """
#include "vba/apu/Blip_Buffer.h"
namespace PREF {
typedef blip_long blargg_long;
struct Buffer {
    blip_long* buffer_;
    blip_long reader_accum_;
    int bass_shift_;
    bool active;
    bool non_silent() const { return active; }
};
struct Stereo_Mixer {
    enum {stereo=2};
    Buffer* bufs[3];
    int samples_read;
    void read_pairs(blip_sample_t*, int);
    void mix_mono(blip_sample_t*, int);
    void mix_stereo(blip_sample_t*, int);
};
""" + cpp[cpp.index("void Stereo_Mixer::read_pairs"):]


def build(folder):
    code = mixer_source() + """
extern "C" void PREF_draw(int active, int count, int start, int bass, int align, int split) {
    blip_long* state = (blip_long*)0x310000;
    Buffer buffers[3];
    Stereo_Mixer mixer;
    for (int i = 0; i < 3; ++i) {
        mixer.bufs[i] = buffers + i;
        buffers[i].buffer_ = (blip_long*)(0x400000 + 8192*i);
        buffers[i].reader_accum_ = state[i];
        buffers[i].bass_shift_ = i == 2 ? bass : 4;
        buffers[i].active = active & (1<<i);
    }
    mixer.samples_read = start;
    blip_sample_t* out = (blip_sample_t*)0x300000 + align;
    if (split)
        mixer.read_pairs(out, split);
    mixer.read_pairs(out + split * 2, count - split);
    for (int i = 0; i < 3; ++i)
        state[i] = buffers[i].reader_accum_;
    state[3] = mixer.samples_read;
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
    for i in range(512):
        active = i % 4
        count = 533 if i < 2 else rng.choice((0, 1, 2, 3, 4, 7, 16, 128, 532, 533, 1024))
        start = rng.randrange(0, 32)
        bass = 9 if i < 2 else rng.randrange(32)
        align = rng.randrange(2)
        split = rng.randrange(count+1) if i > 1 else 0
        args = active, count, start, bass, align, split
        # Stress saturation at both limits and all fractional boundary bits.
        peak = 32768 << 14
        acc = [rng.randint(-peak, peak) for _ in range(3)]
        if i % 8 >= 4:
            acc = [0, 0, (-peak if i & 2 else peak) - (i & 1)]
        state = struct.pack(">4i", *acc, 0)
        size = start + count
        for ch in range(3):
            data = struct.pack(f">{size}i", *(rng.randint(-1000000, 1000000) for _ in range(size)))
            cpu.mem_write(INPUT + 8192*ch, data)
        results, counts = [], []
        for variant in ("ref_draw", "ppc_draw"):
            base = OUT + align*2
            cpu.mem_write(base-32, GUARD + b"\xcc"*(4*count) + GUARD)
            cpu.mem_write(OUT+65536-32, GUARD + state + GUARD)
            for reg, val in {**saved, **dict(enumerate(args, 3))}.items():
                cpu.reg_write(UC_PPC_REG_0 + reg, val)
            cpu.reg_write(UC_PPC_REG_LR, STOP)
            cpu.reg_write(UC_PPC_REG_CR, 0x005ab000)
            instructions = 0

            def block(_cpu, _pc, length, _user):
                nonlocal instructions
                instructions += length//4

            if i < 2:
                hook = cpu.hook_add(UC_HOOK_BLOCK, block)
                cpu.ctl_flush_tb()
            cpu.emu_start(symbols[variant], STOP, count=200000)
            if i < 2:
                cpu.hook_del(hook)
                cpu.ctl_flush_tb()
                counts.append(instructions)
            assert cpu.reg_read(UC_PPC_REG_PC) == STOP
            assert cpu.reg_read(UC_PPC_REG_CR) & 0xfff000 == 0x5ab000
            assert all(cpu.reg_read(UC_PPC_REG_0 + j) == v for j, v in saved.items())
            buffers = []
            for addr, n in ((base, 4*count), (OUT+65536, 16)):
                assert cpu.mem_read(addr-32, 32) == cpu.mem_read(addr+n, 32) == GUARD
                buffers.append(cpu.mem_read(addr, n))
            results.append(buffers)
        assert results[0] == results[1], (i, args)
        if counts:
            print(f"Blip {'stereo' if active else 'mono'} {count} pairs: C++ {counts[0]} -> PPC {counts[1]}")
    print("PASS 512 GB/GBA mixer cases, split reads, filter state, saturation, guards and ABI")


if __name__ == "__main__":
    main()
