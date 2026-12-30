"""Exhaustive GB register writes with state carried between palette changes."""
import os
from pathlib import Path
import random
import struct
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_PC, UC_PPC_REG_LR, UC_PPC_REG_MSR


GBA = Path(__file__).resolve().parents[2] / "nintendont/cores/gba"
ZIG = os.environ.get("ZIG", "zig")
CODE, STOP, OUT, INPUT, STACK = [n << 20 for n in range(1, 6)]
GUARD = b"\xdb" * 32


def build(folder):
    gfx = (GBA / "vba/gb/gbMono.cpp").read_text()
    source = """
#include "vba/common/Types.h"
#include "broadway.h"
namespace PREF {
#define gbPalette ((u16*)0x300000)
#define gbBgp ((u8*)0x300020)
#define gbObp0 ((u8*)0x300024)
#define gbObp1 ((u8*)0x300028)
#define systemMonoPalette ((u16*)0x400000)
static int gbCgbMode, gbSgbMode;
static bool ColorizeGameboy;
""" + gfx[gfx.index("static bool HadBgPal"):gfx.index("bool StartColorizing()")] + """
extern "C" void PREF_set(int which, int value, int flags, int history) {
    oldBgp = oldObp0 = oldObp1 = history;
    gbCgbMode = flags & 1;
    gbSgbMode = flags & 2;
    ColorizeGameboy = !(flags & 4);
    if (flags & 16) HadBgPal = HadObj0Pal = HadObj1Pal = false;
    if (!which) gbSetBGPalette(value, flags & 8);
    if (which == 1) gbSetObj0Palette(value, flags & 8);
    if (which == 2) gbSetObj1Palette(value, flags & 8);
    gbObp1[4] = HadBgPal;
    gbObp1[5] = HadObj0Pal;
    gbObp1[6] = HadObj1Pal;
}
}
"""
    for name in ("ref", "ppc", "gb_palette"):
        path = GBA / "gb_palette.S"
        if name != "gb_palette":
            path = folder / (name + ".cpp")
            path.write_text(source.replace("PREF", name))
        subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi", "-O3", "-DHW_RVL",
                        "-I", str(GBA), *(["-DAFTERGLOW_PORTABLE"] if name == "ref" else []),
                        "-c", str(path), "-o", name + ".o"], cwd=folder, check=True)
    subprocess.run([ZIG, "ld.lld", "-m", "elf32ppc", "-Ttext=0x100000", "-e", "ppc_set",
                    "ref.o", "ppc.o", "gb_palette.o", "-o", "test.elf"], cwd=folder, check=True)
    cpu = Uc(UC_ARCH_PPC, UC_MODE_BIG_ENDIAN | UC_MODE_PPC32)
    cpu.mem_map(CODE, STACK - CODE + 4096)
    cpu.reg_write(UC_PPC_REG_MSR, cpu.reg_read(UC_PPC_REG_MSR) | (1 << 13))
    with (folder / "test.elf").open("rb") as stream:
        elf = ELFFile(stream)
        for section in elf.iter_sections():
            if section["sh_flags"] & 2 and section.data_size:
                assert section["sh_addr"] + section.data_size < STOP
                cpu.mem_write(section["sh_addr"], section.data())
        symbols = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
    return cpu, symbols


def main():
    rng = random.Random(91)
    with tempfile.TemporaryDirectory() as tmp:
        cpu, symbols = build(Path(tmp))
    preserved = {i: 0xBB000000 + i for i in (2, *range(13, 32))}
    preserved[1] = STACK
    colors = rng.randbytes(47)
    calls = 0
    for phase in (16, 0, 8, 1, 2, 4, 0, None, None, None):
        for v in range(256):
            for which in range(3):
                if phase is None:
                    value = rng.randrange(256)
                    history = rng.choice((value, rng.randrange(256)))
                    args = (which, value, rng.choice((0, 0, 8, 16, 24)), history)
                else:
                    args = (which, v, phase, 255 if which else 252)
                palette = struct.pack(">14H", *(rng.randrange(32768) for _ in range(14)))
                cpu.mem_write(INPUT, palette)
                results = []
                for variant in ("ref_set", "ppc_set"):
                    cpu.mem_write(OUT - 32, GUARD + colors + GUARD)
                    for reg, value in {**preserved, **dict(enumerate(args, 3))}.items():
                        cpu.reg_write(UC_PPC_REG_0 + reg, value)
                    cpu.reg_write(UC_PPC_REG_LR, STOP)
                    cpu.emu_start(symbols[variant], STOP, count=10000)
                    assert cpu.reg_read(UC_PPC_REG_PC) == STOP
                    assert all(cpu.reg_read(UC_PPC_REG_0 + reg) == val for reg, val in preserved.items())
                    assert cpu.mem_read(OUT-32, 32) == cpu.mem_read(OUT+47, 32) == GUARD
                    assert cpu.mem_read(INPUT, 28) == palette
                    results.append(bytes(cpu.mem_read(OUT, 47)))
                if results[0] != results[1]:
                    raise AssertionError((args, palette.hex(), [v.hex() for v in results]))
                colors = results[0]
                calls += 1
    print(f"PASS {calls} GB background, window and object palette updates, flags, guards and ABI")


if __name__ == "__main__":
    main()
