"""Run NES palette expansion on emulated PowerPC. Needs zig, pyelftools, unicorn."""
import os
from pathlib import Path
import random
import struct
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_PPC32, UC_MODE_BIG_ENDIAN, UC_HOOK_CODE
from unicorn.ppc_const import UC_PPC_REG_1, UC_PPC_REG_3, UC_PPC_REG_LR, UC_PPC_REG_PC


ROOT = Path(__file__).resolve().parents[2]
CODE, RETURN, SRC, DST, PALETTE, STACK = 0x10000, 0x12000, 0x14000, 0x26000, 0x46000, 0x4F000
FRAME = 256 * 240
SOURCE = """
#include "expand.h"
extern "C" void expand(uint16_t *to, const uint8_t *gfx, const uint16_t *colors, unsigned n) {
    NES_Expand(to, gfx, colors, n);
}
extern "C" void frame(uint16_t *to, const uint8_t *gfx, const uint16_t *colors) {
    NES_Expand(to, gfx, colors, 256*240);
}
extern "C" void baseline(uint16_t *to, const uint8_t *gfx, const uint16_t *colors) {
    for (int y=0; y<256*240; y+=4, to+=4, gfx+=4) {
        to[0] = colors[gfx[0]];
        to[1] = colors[gfx[1]];
        to[2] = colors[gfx[2]];
        to[3] = colors[gfx[3]];
    }
}
"""


def build(folder, portable):
    src, obj = folder / "test.cpp", folder / "test.o"
    src.write_text(SOURCE)
    subprocess.run([os.environ.get("ZIG", "zig"), "c++", "-target", "powerpc-freestanding",
                    "-ffreestanding", "-fno-strict-aliasing", "-O3", "-DHW_RVL",
                    *(["-DAFTERGLOW_PORTABLE"] if portable else []),
                    "-I", str(ROOT / "nintendont/cores/nes"), "-c", str(src), "-o", str(obj)],
                   check=True)
    with obj.open("rb") as stream:
        elf = ELFFile(stream)
        names = elf.get_section_by_name(".symtab")
        assert not elf.get_section_by_name(".rela.text"), "test needs a linker"
        addr = {name: CODE + names.get_symbol_by_name(name)[0]["st_value"]
                for name in ("expand", "frame", "baseline")}
        uc = Uc(UC_ARCH_PPC, UC_MODE_PPC32 | UC_MODE_BIG_ENDIAN)
        uc.mem_map(CODE, 0x40000)
        uc.mem_write(CODE, elf.get_section_by_name(".text").data())
        return uc, addr


def check(uc, addr, name, gfx, colors, src_offset=0, dst_offset=0, measure=False):
    count = 0

    def tick(*_):
        nonlocal count
        count += 1

    expected = b"".join(colors[2*i:2*i+2] for i in gfx)
    guard = b"\x5a" * 32
    uc.mem_write(SRC + src_offset, gfx)
    uc.mem_write(PALETTE, colors)
    uc.mem_write(DST + dst_offset - 32, guard + bytes(len(expected)) + guard)
    uc.reg_write(UC_PPC_REG_1, STACK)
    uc.reg_write(UC_PPC_REG_LR, RETURN)
    for i, arg in enumerate((DST + dst_offset, SRC + src_offset, PALETTE, len(gfx))):
        uc.reg_write(UC_PPC_REG_3 + i, arg)
    if measure:
        hook = uc.hook_add(UC_HOOK_CODE, tick)
        uc.ctl_flush_tb()
    uc.emu_start(addr[name], RETURN, count=1_000_000)
    if measure:
        uc.hook_del(hook)
        assert count > 0
    assert uc.reg_read(UC_PPC_REG_PC) == RETURN
    assert uc.mem_read(DST + dst_offset - 32, len(expected) + 64) == guard + expected + guard
    assert uc.mem_read(SRC + src_offset, len(gfx)) == gfx
    assert uc.mem_read(PALETTE, 512) == colors
    return count


def main():
    rng = random.Random(37)
    gfx = rng.randbytes(FRAME)
    colors = struct.pack(">256H", *rng.sample(range(65536), 256))
    with tempfile.TemporaryDirectory() as tmp:
        uc, addr = build(Path(tmp), False)
        reference = check(uc, addr, "baseline", gfx, colors, measure=True)
        actual = check(uc, addr, "frame", gfx, colors, measure=True)
        print(f"NES 256x240 PPC instructions (LLVM -O3): C {reference}, asm {actual}")
        for shift in range(4):
            ordered = bytes((i + shift) & 255 for i in range(256))
            check(uc, addr, "expand", ordered, colors)
        for n in (0, 1, 15, 16, 17, 32, 255, 256):
            for src_offset, dst_offset in ((0, 0), (1, 0), (0, 2)):
                check(uc, addr, "expand", gfx[:n], colors, src_offset, dst_offset)
        uc, addr = build(Path(tmp), True)
        check(uc, addr, "frame", gfx, colors)
    print("NES palette tests passed")


if __name__ == "__main__":
    main()
