"""Run the actual GX upload assembly under Unicorn. Needs zig, pyelftools and unicorn.

Use ZIG to select a zig executable. Counts are executed PPC instructions per
four-row strip under LLVM. They do not model Broadway cache behavior or timing.
"""
import os
from pathlib import Path
import random
import struct
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_PPC32, UC_MODE_BIG_ENDIAN, UC_HOOK_CODE
from unicorn.ppc_const import UC_PPC_REG_1, UC_PPC_REG_3, UC_PPC_REG_LR, UC_PPC_REG_PC, UC_PPC_REG_MSR


ROOT = Path(__file__).resolve().parents[2]
CODE, RETURN, ROWS, DEST, TABLE, STACK = 0x10000, 0x12000, 0x14000, 0x17000, 0x19000, 0x1F000
SOURCE = """
#include "gx_tiles.h"
int upload(uint32_t *dst, const uint16_t **row, int width, int five) {
    return Core_TileStrip(dst, row, width, five);
}
/* Original C loop for an independent differential and instruction comparison. */
int baseline(uint32_t *dst, const uint16_t **source, int width, int five) {
    const uint16_t *row[4] = {source[0], source[1], source[2], source[3]};
    int x, i;
    if (five) {
        for (x=0; x<width; x+=4, dst+=8)
            for (i=0; i<4; ++i) {
                const uint32_t *a = (const uint32_t*)(row[i]+x), p=a[0], q=a[1];
                dst[2*i]   = (p&0x7FE07FE0)<<1 | (p>>4&0x00200020) | (p&0x001F001F);
                dst[2*i+1] = (q&0x7FE07FE0)<<1 | (q>>4&0x00200020) | (q&0x001F001F);
            }
    } else {
        for (x=0; x<width; x+=4, dst+=8) {
            const uint32_t *a=(const uint32_t*)(row[0]+x), *b=(const uint32_t*)(row[1]+x);
            const uint32_t *c=(const uint32_t*)(row[2]+x), *d=(const uint32_t*)(row[3]+x);
            dst[0]=a[0]; dst[1]=a[1]; dst[2]=b[0]; dst[3]=b[1];
            dst[4]=c[0]; dst[5]=c[1]; dst[6]=d[0]; dst[7]=d[1];
        }
    }
    return 1;
}
"""


def build(folder, portable):
    src = folder / "test.c"
    obj = folder / "test.o"
    src.write_text(SOURCE)
    subprocess.run([os.environ.get("ZIG", "zig"), "cc", "-target", "powerpc-freestanding",
                    "-ffreestanding", "-fno-strict-aliasing", "-std=gnu89", "-O3", "-DHW_RVL",
                    *(["-DAFTERGLOW_PORTABLE"] if portable else []),
                    "-I", str(ROOT / "nintendont/cores/include"), "-c", str(src), "-o", str(obj)],
                   check=True)
    with obj.open("rb") as stream:
        elf = ELFFile(stream)
        text = elf.get_section_by_name(".text")
        names = elf.get_section_by_name(".symtab")
        assert not elf.get_section_by_name(".rela.text"), "test needs a linker"
        addr = {name: CODE + names.get_symbol_by_name(name)[0]["st_value"]
                for name in ("upload", "baseline")}
        uc = Uc(UC_ARCH_PPC, UC_MODE_PPC32 | UC_MODE_BIG_ENDIAN)
        uc.mem_map(CODE, 0x10000)
        uc.mem_write(CODE, text.data())
        uc.reg_write(UC_PPC_REG_MSR, uc.reg_read(UC_PPC_REG_MSR) | 0x2000)  # enable FPRs
        return uc, addr


def check(uc, addr, width, five, rows, values, valid=True, offset=0, measure=False):
    pixels = struct.pack(">2048H", *values)
    uc.mem_write(ROWS, pixels)
    uc.mem_write(TABLE, struct.pack(">4I", *(ROWS + i for i in rows)))
    guard = b"\xa5" * (4096 + 64)

    def run(name):
        count = 0

        def tick(*_):
            nonlocal count
            count += 1

        uc.mem_write(DEST - 32, guard)
        uc.reg_write(UC_PPC_REG_1, STACK)
        uc.reg_write(UC_PPC_REG_LR, RETURN)
        for i, arg in enumerate((DEST + offset, TABLE, width, five)):
            uc.reg_write(UC_PPC_REG_3 + i, arg & 0xFFFFFFFF)
        if measure:
            hook = uc.hook_add(UC_HOOK_CODE, tick)
            uc.ctl_flush_tb()
        uc.emu_start(addr[name], RETURN, count=50000)
        if measure:
            uc.hook_del(hook)
        assert uc.reg_read(UC_PPC_REG_PC) == RETURN
        assert uc.reg_read(UC_PPC_REG_3) == valid
        assert uc.mem_read(ROWS, len(pixels)) == pixels
        return uc.mem_read(DEST - 32, len(guard)), count

    result, instructions = run("upload")
    if not valid:
        assert result == guard
        return
    reference, orig = run("baseline")
    assert result == reference
    assert result[:32] == guard[:32] and result[32+width*8:] == guard[32+width*8:]
    if measure:
        assert min(orig, instructions) > 0
        print(f"width={width}, RGB{555 if five else 565}, PPC instructions: C {orig}, asm {instructions}")


def main():
    rng = random.Random(37)
    rows = [0, 1024, 2048, 3072]
    with tempfile.TemporaryDirectory() as tmp:
        uc, addr = build(Path(tmp), False)
        # Non-numeric and denormal double bit patterns must survive lfd/stfd.
        check(uc, addr, 512, 0, rows, [0x7ff0, 0, 0, 1, 0, 0, 0, 1] * 256)
        # Every possible source pixel, including set top bits, in both word lanes.
        for start in range(0, 65536, 2048):
            values = list(range(start, start + 2048))
            check(uc, addr, 512, 1, rows, values)
            check(uc, addr, 512, 1, rows, values[::-1])
        for five in (0, 1):
            for width in (4, 8, 160, 240, 256, 512):
                values = [rng.randrange(65536) for _ in range(2048)]
                check(uc, addr, width, five, rows, values, measure=width == 256)
                check(uc, addr, width, five, [1024, 0, 0, 0], values)
            for width in (-4, 0, 1, 5):
                check(uc, addr, width, five, rows, values, False)
            check(uc, addr, 8, five, rows, values, False, offset=4)
            check(uc, addr, 8, five, [0, 2, 4, 6], values, False)
            check(uc, addr, 8, five, [4, 488, 972, 1456], values, bool(five))
        uc, addr = build(Path(tmp), True)
        check(uc, addr, 256, 1, rows, values, False)
    print("GX strip tests passed")


if __name__ == "__main__":
    main()
