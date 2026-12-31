"""Compare full GB/CGB/SGB background and window scanlines against VBA."""
import os
from pathlib import Path
import random
import struct
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32, UC_HOOK_BLOCK
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_PC, UC_PPC_REG_LR


GBA = Path(__file__).resolve().parents[2] / "nintendont/cores/gba"
ZIG = os.environ.get("ZIG", "zig")
CODE, STOP, OUT, INPUT, VRAM, FILTER, STACK = [n << 20 for n in range(1, 8)]
GUARD = b"\xdb" * 32


def build(folder):
    gfx = (GBA / "vba/gb/gbGfx.cpp").read_text()
    source = """
#include <stddef.h>
#include "vba/common/Types.h"
#include "broadway.h"
namespace PREF {
#define gbLineMix (*(u16 (*)[160])0x300000)
#define gbLineBuffer ((u16*)0x301000)
#define gbPalette ((u16*)0x302000)
#define gbWindowLine (*(int*)0x303000)
#define inUseRegister_WY (*(int*)0x303004)
#define gbWindowColor ((u16*)0x400000)
#define gbSpritesTicks ((u8*)0x401000)
#define gbSCXLine ((u8*)0x402000)
#define gbSCYLine ((u8*)0x403000)
#define gbBgpLine ((u8*)0x404000)
#define gbSgbATF ((u8*)0x405000)
#define gbMemory ((u8*)0x500000)
#define gbVram ((u8*)0x508000)
#define gbColorFilter ((u16*)0x600000)
static int gbCgbMode, gbSgbMode, gbColorOption, gbSpeed, layerSettings;
static u8 register_LY, register_LCDC, register_WX, oldRegister_WY;
static bool ColorizeGameboy;
static inline void memset(u16 *data, int value, unsigned bytes) {
    for (int i = 0; i < bytes / 2; i++) ((volatile u16*)data)[i] = value;
}
// Log every palette change. Mutate the active palette so callback timing
// matters, independent of the colorization algorithm in gbMono.cpp.
static void gbSetBGPalette(u8 value, bool changed=false) {
    auto count = (u32*)0x304000;
    ((u8*)0x304004)[(*count)++] = value;
    if (ColorizeGameboy) gbPalette[value & 7] = 123 * value + changed;
}
""" + gfx[gfx.index("u8 gbInvertTab"):gfx.index("u16 gbLineMix")] + gfx[
        gfx.index("void gbRenderLine()"):gfx.index("void gbDrawSpriteTile(")] + """
extern "C" void PREF_draw(int mode, int ly, int lcdc, int layers, int wx, int oldWy) {
    gbCgbMode = mode & 1;
    gbSgbMode = mode & 2;
    ColorizeGameboy = mode & 4;
    gbColorOption = mode & 8;
    gbSpeed = mode & 16;
    register_LY = ly;
    register_LCDC = lcdc;
    register_WX = wx;
    oldRegister_WY = oldWy;
    layerSettings = layers;
    gbRenderLine();
}
}
"""
    return build_renderer(folder, source, "gb_render")


def build_renderer(folder, source, asm, limit=STOP):
    names = ("ref", "ppc", *(asm.split() if asm else ()))
    for name in names:
        path = GBA / (name + ".S")
        if name in ("ref", "ppc"):
            path = folder / (name + ".cpp")
            path.write_text(source.replace("PREF", name))
        subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi", "-O3", "-DHW_RVL",
                        "-I", str(GBA), "-I", str(GBA / "vba/gb"), "-Wno-parentheses-equality",
                        *(["-DAFTERGLOW_PORTABLE"] if name == "ref" else []),
                        "-c", str(path), "-o", name + ".o"], cwd=folder, check=True)
    subprocess.run([ZIG, "ld.lld", "-m", "elf32ppc", "-Ttext=0x100000", "-e", "ppc_draw",
                    *(n + ".o" for n in names), "-o", "test.elf"], cwd=folder, check=True)
    cpu = Uc(UC_ARCH_PPC, UC_MODE_BIG_ENDIAN | UC_MODE_PPC32)
    cpu.mem_map(CODE, STACK - CODE + 4096)
    with (folder / "test.elf").open("rb") as stream:
        elf = ELFFile(stream)
        for section in elf.iter_sections():
            if section["sh_flags"] & 2 and section.data_size:
                assert section["sh_addr"] + section.data_size < limit
                cpu.mem_write(section["sh_addr"], section.data())
        symbols = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
    return cpu, symbols


def main():
    rng = random.Random(91)
    with tempfile.TemporaryDirectory() as tmp:
        cpu, symbols = build(Path(tmp))
    preserved = {i: 0xBB000000 + i for i in (2, *range(13, 32))}
    preserved[1] = STACK
    cpu.mem_write(VRAM + 0x8000, rng.randbytes(16384))
    cpu.mem_write(FILTER, rng.randbytes(65536))
    cpu.mem_write(INPUT, rng.randbytes(320))
    cpu.mem_write(INPUT + 0x5000, bytes(rng.randrange(4) for _ in range(360)))
    for i in range(2048):
        y = rng.randrange(144) if i % 37 else rng.randrange(144, 154)
        mode = i % 32
        lcdc = rng.randrange(256) | (0 if i % 13 == 0 else 0xa1)
        layers = 0x2100 if i % 7 else rng.randrange(4) * 0x100
        wx = rng.choice([0, 1, 3, 6, 7, 8, 166, 167, rng.randrange(256)])
        old_wy, wy = rng.randrange(144), rng.randrange(144)
        window = rng.choice([-2, -1, 0, 143, 144, 146, rng.randrange(144)])
        if i % 3 == 1:
            wx, wy, window = i % 168, 0, i % 144
        if i in (32, 33, 34):
            lcdc, layers, y, wx, wy, window = 0xb1, 0x2100, 72, 29, 0, 20
        args = (mode, y, lcdc, layers, wx, old_wy)
        limit = 51 if mode & 16 else 26
        cpu.mem_write(INPUT + 0x1000, bytes(sorted(rng.randrange(limit) for _ in range(300))))
        cpu.mem_write(INPUT + 0x2000, rng.randbytes(300))
        cpu.mem_write(INPUT + 0x3000, rng.randbytes(300))
        cpu.mem_write(INPUT + 0x4000, bytes([0xe4])*300 if i % 2 == 0 else rng.randbytes(300))
        buffers = [rng.randbytes(320), rng.randbytes(320), rng.randbytes(256),
                   struct.pack(">ii", window, wy), bytes(324)]
        results, counts = [], []
        for variant in ("ref_draw", "ppc_draw"):
            for slot, data in enumerate(buffers):
                cpu.mem_write(OUT + slot * 4096 - 32, GUARD + data + GUARD)
            for reg, value in {**preserved, **dict(enumerate(args, 3))}.items():
                cpu.reg_write(UC_PPC_REG_0 + reg, value)
            cpu.reg_write(UC_PPC_REG_LR, STOP)
            total = 0

            def block(_cpu, _address, length, _user):
                nonlocal total
                total += length // 4

            if i in (32, 33, 34):
                hook = cpu.hook_add(UC_HOOK_BLOCK, block)
                cpu.ctl_flush_tb()
            cpu.emu_start(symbols[variant], STOP, count=100000)
            if i in (32, 33, 34):
                cpu.hook_del(hook)
                cpu.ctl_flush_tb()
                counts.append(total)
            assert cpu.reg_read(UC_PPC_REG_PC) == STOP
            assert all(cpu.reg_read(UC_PPC_REG_0 + reg) == val for reg, val in preserved.items())
            state = []
            for slot, data in enumerate(buffers):
                base = OUT + slot * 4096
                assert cpu.mem_read(base-32, 32) == cpu.mem_read(base+len(data), 32) == GUARD
                state.append(cpu.mem_read(base, len(data)))
            results.append(state)
        for index, (a, b) in enumerate(zip(*results)):
            if a != b:
                pos = next(k for k, (av, bv) in enumerate(zip(a, b)) if av != bv)
                raise AssertionError((i, args, window, wy, index, pos, a[pos:pos+8].hex(), b[pos:pos+8].hex()))
        if counts:
            print(f"GB render mode {mode}: PPC instructions C++ {counts[0]} -> asm {counts[1]}")
    print("PASS 2048 GB/CGB/SGB lines, priority tags, palette callbacks, window state and ABI")


if __name__ == "__main__":
    main()
