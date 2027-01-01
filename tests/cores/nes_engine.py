"""Compare NES kernels with the engine's actual portable C++ on emulated PPC.

Requires zig (or ZIG), unicorn and pyelftools. No cartridge or recorded audio.
"""
import os
from pathlib import Path
import random
import struct
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32, UC_HOOK_BLOCK
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_LR, UC_PPC_REG_PC


NES = Path(__file__).resolve().parents[2] / "nintendont/cores/nes"
ZIG = os.environ.get("ZIG", "zig")
BASE, STOP, SRC, COEF, DST, DELTA, STACK = (
    0x100000, 0x1ff000, 0x200020, 0x240020, 0x280020, 0x2c0020, 0x300000)
GUARD = b"\xa5" * 32


def source():
    filt = (NES / "fceultra/filter.cpp").read_text()
    sound = (NES / "fceultra/sound.cpp").read_text()
    wrapper = (NES / "nes.cpp").read_text()
    pads = wrapper.split("static void frame(")[1]
    pads = pads[pads.index("#if NES_BROADWAY"):pads.index("if ((pad[0] & CORE_EXTRA)")]
    stereo = wrapper[wrapper.index("#if NES_BROADWAY\n\tnes_stereo"):wrapper.index("out->pixels = NULL")]
    return """
#include "kernels.h"
typedef int32_t int32;
typedef uint32_t uint32, u32;
#define INLINE inline
#define MAX_FIR_EVENTS 8192
#define firEvPos ((uint32*)0x280020)
#define firEvDelta ((int32*)0x2c0020)
enum { CORE_LEFT=64, CORE_RIGHT=128, CORE_UP=16, CORE_DOWN=32 };
""" + filt[filt.index("static inline void FIRPair("):filt.index("/* ---- Sparse FIR")] + """
""" + filt[filt.index("static int FIRBuildEvents("):filt.index("/* Same result as FIRPair")] + """
""" + sound[sound.index("static INLINE void AddRun("):sound.index("void RDoPCM(")] + """
extern "C" u32 pads(const u32 *pad) {
    u32 joys;
""" + pads + """
    return joys;
}
extern "C" void stereo(int16_t *sound, const int32 *wave, int n) {
""" + stereo + """
}
extern "C" void run(int32 *dst, int n, int32 v) {AddRun(dst,n,v);}
extern "C" void pair(const int32 *base, const int32 *coef, uint32 n, int32 *out) {
    FIRPair(base,coef,n,out[0],out[1]);
}
extern "C" int events(const int32 *in, uint32 n) {return FIRBuildEvents(in,n);}
"""


def build(folder, portable, source_fn=source, entry="pads",
          assembly="kernels.S", symbol="nes_pack_pads"):
    (folder / "test.cpp").write_text(source_fn())
    for i, path in enumerate((folder / "test.cpp", NES / assembly)):
        subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi", "-ffreestanding",
                        "-DHW_RVL", "-O3", "-fwrapv", "-fno-strict-aliasing",
                        *(["-DAFTERGLOW_PORTABLE"] if portable else []),
                        "-I", str(NES), "-c", str(path), "-o", f"{i}.o"], cwd=folder, check=True)
    subprocess.run([ZIG, "ld.lld", "-m", "elf32ppc", "-Ttext=0x100000", "-e", entry,
                    "0.o", "1.o", "-o", "test.elf"], cwd=folder, check=True)
    cpu = Uc(UC_ARCH_PPC, UC_MODE_BIG_ENDIAN | UC_MODE_PPC32)
    cpu.mem_map(BASE, 0x210000)
    with (folder / "test.elf").open("rb") as f:
        elf = ELFFile(f)
        for sec in elf.iter_sections():
            if sec["sh_flags"] & 2 and sec.data_size:
                assert sec["sh_addr"] + sec.data_size < STOP
                cpu.mem_write(sec["sh_addr"], sec.data())
        symbols = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
    assert (symbol in symbols) != portable
    return cpu, symbols


def invoke(state, name, args, buffers, measure):
    cpu, symbols = state
    for addr, data in buffers.items():
        cpu.mem_write(addr - 32, GUARD + data + GUARD)
    cpu.reg_write(UC_PPC_REG_LR, STOP)
    cpu.reg_write(UC_PPC_REG_0 + 1, STACK)
    preserved = [2, *range(13, 32)]
    for i in preserved:
        cpu.reg_write(UC_PPC_REG_0 + i, 0xc0ffee00 + i)
    for i, v in enumerate(args, 3):
        cpu.reg_write(UC_PPC_REG_0 + i, v & 0xffffffff)
    count = 0

    def block(_cpu, _addr, length, _user):
        nonlocal count
        count += length // 4

    if measure:
        handle = cpu.hook_add(UC_HOOK_BLOCK, block)
        cpu.ctl_flush_tb()
    cpu.emu_start(symbols[name], STOP, count=10_000_000)
    if measure:
        cpu.hook_del(handle)
        cpu.ctl_flush_tb()
        assert count > 0
    assert cpu.reg_read(UC_PPC_REG_PC) == STOP
    assert cpu.reg_read(UC_PPC_REG_0 + 1) == STACK
    assert all(cpu.reg_read(UC_PPC_REG_0 + i) == 0xc0ffee00 + i for i in preserved)
    out = {}
    for addr, data in buffers.items():
        assert cpu.mem_read(addr-32, 32) == GUARD
        assert cpu.mem_read(addr+len(data), 32) == GUARD
        result = cpu.mem_read(addr, len(data))
        if addr in (SRC, COEF):
            assert result == data
        else:
            out[addr] = result
    if name in ("pads", "events"):
        out["return"] = cpu.reg_read(UC_PPC_REG_0 + 3)
    return out, count


def words(data):
    return struct.pack(f">{len(data)}I", *(i & 0xffffffff for i in data))


def main():
    rng = random.Random(37)
    with tempfile.TemporaryDirectory() as tmp:
        ref, asm = (build(Path(tmp), portable) for portable in (True, False))

        def compare(name, args, buffers, label=""):
            a, c = invoke(ref, name, args, buffers, bool(label))
            b, p = invoke(asm, name, args, buffers, bool(label))
            assert a == b, (name, args)
            if label:
                print(f"{name} {label} PPC instructions (LLVM -O3): C {c}, assembly {p}")
            return a

        for i in range(256):
            pads = [rng.getrandbits(24) << 8 | ((i + 61*j) & 255) for j in range(4)]
            compare("pads", [SRC], {SRC: words(pads)}, "4 players" if i == 0 else "")
        for n in (0, 1, 2, 3, 4, 7, 8, 9, 15, 16, 127, 532, 533, 2048):
            buf = rng.randbytes(4*n)
            compare("stereo", [DST, SRC, n], {SRC: buf, DST: bytes(n*4)},
                    "533 samples" if n == 533 else "")
            compare("run", [DST, n, -33133], {DST: buf}, "127 cycles" if n == 127 else "")
        for n in (2, 4, 8, 484, 1024):
            for _ in range(5):
                samples = words([rng.randint(-32767, 32767) for _ in range(n+2)])
                coef = words([rng.randint(-3000, 3000) for _ in range(n//2)])
                compare("pair", [SRC, COEF, n, DST], {SRC: samples, COEF: coef, DST: bytes(8)},
                        f"{n} taps" if n >= 484 and _ == 0 else "")
        for n, span in ((1, 1), (100, 200), (8193, 1), (8194, 1), (30000, 140)):
            samples = words([(i//span)*0x7fffffff for i in range(n)])
            result = compare("events", [SRC, n], {SRC: samples, DST: bytes(32768), DELTA: bytes(32768)},
                             "30000 samples" if n == 30000 else "")
            assert result["return"] == ((n-1)//span if (n-1)//span <= 8192 else 0xffffffff)
        print("NES engine tests passed")


if __name__ == "__main__":
    main()
