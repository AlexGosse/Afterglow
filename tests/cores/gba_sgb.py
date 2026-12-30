"""Differential Super Game Boy command transfers, masks and complete borders."""
import random
from pathlib import Path
from tempfile import TemporaryDirectory
from unicorn import UC_HOOK_BLOCK
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_PC, UC_PPC_REG_LR, UC_PPC_REG_CR
from gba_gb_render import GBA, GUARD, STACK, STOP, OUT, INPUT, FILTER, VRAM, build_renderer


def build(folder):
    cpp = (GBA / "vba/gb/gbSGB.cpp").read_text()
    code = """
#include "vba/common/Types.h"
#include "broadway.h"
namespace PREF {
#define pix ((u8*)0x300000)
#define gbSgbScreenBuffer ((u8*)0x320000)
#define gbSgbATFList ((u8*)0x330000)
#define gbSgbBorder ((u8*)0x400000)
#define gbSgbBorderChar ((u8*)0x401000)
#define gbPalette ((u16*)0x403000)
#define systemColorMap16 ((u16*)0x600000)
static u8 *gbMemoryMap[16];
static int gbBorderOn, gbBorderLineSkip, gbBorderRowSkip, gbBorderColumnSkip;
static u8 register_LCDC;
""" + cpp[cpp.index("inline void gbSgbDraw16Bit"):cpp.index("void gbSgbReset")] + cpp[
        cpp.index("void gbSgbFillScreen"):cpp.index("void gbSgbPicture")] + cpp[
        cpp.index("void gbSgbSetATFList"):cpp.index("void gbSgbMaskEnable")] + """
extern "C" void PREF_draw(int op, int lcdc, int width, int x, int y, int c) {
    gbMemoryMap[8] = (u8*)0x500000;
    gbMemoryMap[9] = (u8*)0x510000;
    register_LCDC = lcdc;
    gbBorderOn = width != 0;
    gbBorderLineSkip = width;
    gbBorderRowSkip = y;
    gbBorderColumnSkip = x;
    if (op == 0) gbSgbRenderBorder();
    if (op == 1) gbSgbFillScreen(c);
    if (op == 2) gbSgbRenderScreenToBuffer();
    if (op == 3) gbSgbSetATFList();
}
}
"""
    return build_renderer(folder, code, "sgb")


def main():
    rng = random.Random(0x9c00)
    with TemporaryDirectory() as tmp:
        cpu, symbols = build(Path(tmp))
    saved = {i: 0xbb000000 + i for i in (2, *range(13, 32))}
    saved[1] = STACK
    outputs = [(OUT, 258*224*2), (OUT+0x20000, 4160), (OUT+0x30000, 16200)]
    cpu.mem_write(FILTER, rng.randbytes(131072))

    def compare(args, label=""):
        init = [(addr, GUARD + rng.randbytes(size) + GUARD) for addr, size in outputs]
        results, counts = [], []
        for variant in ("ref_draw", "ppc_draw"):
            for addr, data in init:
                cpu.mem_write(addr-32, data)
            for reg, val in {**saved, **dict(enumerate(args, 3))}.items():
                cpu.reg_write(UC_PPC_REG_0 + reg, val)
            cpu.reg_write(UC_PPC_REG_LR, STOP)
            cpu.reg_write(UC_PPC_REG_CR, 0x005ab000)
            count = 0

            def block(_cpu, _pc, size, _user):
                nonlocal count
                count += size//4

            if label:
                hook = cpu.hook_add(UC_HOOK_BLOCK, block)
                cpu.ctl_flush_tb()
            cpu.emu_start(symbols[variant], STOP, count=4000000)
            if label:
                cpu.hook_del(hook)
                cpu.ctl_flush_tb()
                counts.append(count)
            assert cpu.reg_read(UC_PPC_REG_PC) == STOP
            assert cpu.reg_read(UC_PPC_REG_CR) & 0xfff000 == 0x5ab000
            assert all(cpu.reg_read(UC_PPC_REG_0 + i) == v for i, v in saved.items())
            state = []
            for addr, size in outputs:
                assert cpu.mem_read(addr-32, 32) == cpu.mem_read(addr+size, 32) == GUARD
                state.append(cpu.mem_read(addr, size))
            results.append(state)
        for index, (a, b) in enumerate(zip(*results)):
            if a != b:
                i = next(i for i in range(len(a)) if a[i] != b[i])
                raise AssertionError((args, index, i, a[i:i+8].hex(), b[i:i+8].hex()))
        if label:
            print(f"SGB {label}, C++ {counts[0]} -> PPC {counts[1]} instructions")

    for i in range(12):
        cpu.mem_write(INPUT, rng.randbytes(2048))
        cpu.mem_write(INPUT+0x1000, bytes(8192) if i == 1 else rng.randbytes(8192))
        cpu.mem_write(INPUT+0x3000, rng.randbytes(256))
        compare((0, 0, 256 if i != 2 else 0, 0, 0, 0), "border" if not i else "")
    for width, x, y in ((160, 0, 0), (256, 48, 40), (255, 3, 32)):
        compare((1, 0, width, x, y, rng.randrange(65536)), "fill" if width == 256 else "")
    for i in range(64):
        cpu.mem_write(VRAM, rng.randbytes(4096))
        cpu.mem_write(VRAM+0x10000, rng.randbytes(4096))
        compare((2, i, 0, 0, 0, 0), "transfer" if not i else "")
        compare((3, i, 0, 0, 0, 0), "attribute list" if not i else "")
    print("PASS 143 SGB commands, both map and tile modes, guards and PPC ABI")


if __name__ == "__main__":
    main()
