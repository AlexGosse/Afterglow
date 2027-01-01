"""Differential tests of Page_ShowBands with synthetic 640x480 RGBA frames."""
import os
from pathlib import Path
import random
import struct
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32, UC_HOOK_BLOCK
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_LR, UC_PPC_REG_PC

ROOT = Path(__file__).resolve().parents[2]
STOP, STACK = 0x1ff000, 0x2fff00
SRC, DST, BANDS = 0x300020, 0x500020, 0x700020
SIZE = 640 * 480 * 4
GUARD = b"\xcc" * 32


def build(tmp):
    patch = (ROOT / "nintendont/start-menu.patch").read_text()
    start = patch.index("+unsigned char (*page_fb)[PAGE_W][4] = NULL;")
    body = patch[start:patch.index("+static bool hasPicture(", start)]
    body = "\n".join(line[1:] for line in body.splitlines())
    c = """
typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;
typedef _Bool bool;
#define NULL ((void *)0)
#define false 0
#define true 1
#define PAGE_W 640
#define PAGE_H 480
enum { PAGE_SAME, PAGE_CHANGED, PAGE_EMPTY };
volatile u32 logdata[244];
void DCFlushRange(void *p, u32 size) {
    u32 i = logdata[0];
    logdata[i * 2 + 1] = (u32)p;
    logdata[i * 2 + 2] = size;
    logdata[0] = i + 1;
}
void GX_InvalidateTexAll(void) { logdata[241] = logdata[0] + 1; }
void *memset(void *p, int c, u32 size) {
    for (u32 i = 0; i < size; ++i) ((u8*)p)[i] = c;
    return p;
}
#define AFTERGLOW_PORTABLE
#define Page_ShowBands portable
""" + body + """
#undef AFTERGLOW_PORTABLE
#undef Page_ShowBands
#define HW_RVL
""" + body[body.index("void Page_ShowBands("):] + """
void render(void *to, void *from, const u8 *bands, int native) {
    logdata[0] = logdata[241] = 0;
    shown = false;
    texture = to;
    page_fb = from;
    if (native) Page_ShowBands(bands); else portable(bands);
    logdata[242] = shown;
}
"""
    (tmp / "ref.c").write_text(c)
    zig = os.getenv("ZIG", "zig")
    for i, path in enumerate([tmp / "ref.c", ROOT / "nintendont/ppc/page_bands.S"]):
        subprocess.run([zig, "cc", "-target", "powerpc-freestanding-eabi", "-ffreestanding",
                        "-O3", "-c", path, "-o", f"{i}.o"], cwd=tmp, check=True)
    subprocess.run([zig, "ld.lld", "-m", "elf32ppc", "-Ttext=0x100000", "-e", "render",
                    "0.o", "1.o", "-o", "test.elf"], cwd=tmp, check=True)
    cpu = Uc(UC_ARCH_PPC, UC_MODE_BIG_ENDIAN | UC_MODE_PPC32)
    cpu.mem_map(0x10000, 0x800000)
    with (tmp / "test.elf").open("rb") as f:
        elf = ELFFile(f)
        for sec in elf.iter_sections():
            if sec["sh_flags"] & 2 and sec.data_size:
                cpu.mem_write(sec["sh_addr"], sec.data())
        symbols = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
    return cpu, symbols


def run(state, native, src, bands, count):
    cpu, symbols = state
    cpu.mem_write(DST - 32, GUARD + b"\xad" * SIZE + GUARD)
    cpu.mem_write(BANDS - 32, GUARD + bands + GUARD)
    cpu.reg_write(UC_PPC_REG_LR, STOP)
    cpu.reg_write(UC_PPC_REG_0 + 1, STACK)
    preserved = [1, 2, *range(13, 32)]
    for r in preserved[1:]:
        cpu.reg_write(UC_PPC_REG_0 + r, 0xaa000000 + r)
    before = [cpu.reg_read(UC_PPC_REG_0 + r) for r in preserved]
    for i, arg in enumerate([DST, src, BANDS, native], 3):
        cpu.reg_write(UC_PPC_REG_0 + i, arg)
    total = 0

    def block(_cpu, _addr, length, _user):
        nonlocal total
        total += length // 4

    if count:
        hook = cpu.hook_add(UC_HOOK_BLOCK, block)
        cpu.ctl_flush_tb()
    cpu.emu_start(symbols["render"], STOP, count=15000000)
    if count:
        cpu.hook_del(hook)
        cpu.ctl_flush_tb()
    assert cpu.reg_read(UC_PPC_REG_PC) == STOP
    assert before == [cpu.reg_read(UC_PPC_REG_0 + r) for r in preserved]
    assert cpu.mem_read(BANDS - 32, 184) == GUARD + bands + GUARD
    out = cpu.mem_read(DST - 32, SIZE + 64)
    assert out[:32] == out[-32:] == GUARD
    log = struct.unpack(">243I", cpu.mem_read(symbols["logdata"], 243 * 4))
    touched = [i for i, b in enumerate(bands) if b and src]
    assert log[0] == len(touched)
    for i, b in enumerate(touched):
        assert log[2 * i + 1:2 * i + 3] == (DST + 10240 * b, 10240)
    assert log[241:] == ((len(touched) + 1, 1) if src else (0, 0))
    return out, total


def check(state):
    cpu, _ = state
    rng = random.Random(3737)
    rgba = GUARD + rng.randbytes(SIZE) + GUARD
    cpu.mem_write(SRC - 32, rgba)
    all_changed = bytes([1]) * 120
    mixed = bytes(rng.randrange(3) for _ in range(120))
    for src, bands in [(0, all_changed), (SRC, bytes(120)), (SRC, all_changed),
                       (SRC, mixed), (SRC, bytes([2]) * 120), (SRC, bytes([1]) + bytes(118) + bytes([1]))]:
        count = bands == all_changed and bool(src)
        ref, a = run(state, 0, src, bands, count)
        asm, b = run(state, 1, src, bands, count)
        assert ref == asm
        assert cpu.mem_read(SRC - 32, len(rgba)) == rgba
        if count:
            print("Page_ShowBands full redraw C/PPC instructions", a, b)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        check(build(Path(temp)))
