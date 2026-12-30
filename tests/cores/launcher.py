"""Compare cover PNG alpha blending and row scaling with the portable launcher."""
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
STOP, STACK, ROW, SCALE, SUM, OUT = 0x1ff000, 0x2fff00, 0x300020, 0x310020, 0x320020, 0x330020
GUARD = b"\xcc" * 32


def build(tmp):
    patch = (ROOT / "nintendont/start-menu.patch").read_text()
    patch = "\n".join(line[1:] for line in patch.splitlines())
    desc = patch[patch.index("typedef struct { u32 w, h, toW"):patch.index("static bool scaleStart(")]
    scale = patch[patch.index("static void scaleRow("):patch.index("\n#endif", patch.index("static void scaleRow("))]
    solid = patch[patch.index("static void solid("):patch.index("\n#endif", patch.index("static void solid("))]
    shelf = patch[patch.index("#define AG_SHELF_SCALE"):]
    shelf_types = shelf[:shelf.index("#endif")]
    shelf_loop = shelf[shelf.index("#ifdef AG_SHELF_SCALE\n\t\t\t\tag_shelf_scale"):]
    shelf_loop = shelf_loop[:shelf_loop.index("#endif") + len("#endif")]
    source = """
typedef unsigned int u32;
typedef unsigned char u8;
void *memset(void *dst, int value, u32 len) {
    for (u32 i=0; i<len; i++) ((u8*)dst)[i] = value;
    return dst;
}
""" + desc + scale.replace("static void", "void") + solid.replace("static void", "void") + """
#define COVER_W 112
#define COVER_H 156
""" + shelf_types
    for name in ["shelf_native", "shelf_portable"]:
        source += "void " + name + """(ShelfScale *state, u32 y, const u8 *row, u32 left) {
    ShelfScale scale = *state;
    u32 wide = scale.w, w = wide + left, h = scale.h, x, ty = scale.ty;
    u32 *sums = scale.sum;
    u8 *out = scale.out - 32;
""" + shelf_loop + """
    state->ty = ty;
}
#undef AG_SHELF_SCALE
"""
    (tmp / "ref.c").write_text(source)
    zig = os.getenv("ZIG", "zig")
    for i, f in enumerate([tmp / "ref.c", ROOT / "nintendont/ppc/cover_rows.S"]):
        subprocess.run([zig, "cc", "-target", "powerpc-freestanding-eabi", "-ffreestanding",
                        "-O3", "-c", f, "-o", f"{i}.o"], cwd=tmp, check=True)
    subprocess.run([zig, "ld.lld", "-m", "elf32ppc", "-Ttext=0x100000", "-e", "solid",
                    "0.o", "1.o", "-o", "test.elf"], cwd=tmp, check=True)
    cpu = Uc(UC_ARCH_PPC, UC_MODE_BIG_ENDIAN | UC_MODE_PPC32)
    cpu.mem_map(0x10000, 0x500000)
    with (tmp / "test.elf").open("rb") as f:
        elf = ELFFile(f)
        for sec in elf.iter_sections():
            if sec["sh_flags"] & 2 and sec.data_size:
                cpu.mem_write(sec["sh_addr"], sec.data())
        symbols = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
    return cpu, symbols


def call(state, name, *args, count=False):
    cpu, symbols = state
    cpu.reg_write(UC_PPC_REG_LR, STOP)
    cpu.reg_write(UC_PPC_REG_0 + 1, STACK)
    for i, arg in enumerate(args, 3):
        cpu.reg_write(UC_PPC_REG_0 + i, arg)
    preserved = [1, 2, *range(13, 32)]
    for r in preserved[1:]:
        cpu.reg_write(UC_PPC_REG_0 + r, 0xaa000000 + r)
    before = [cpu.reg_read(UC_PPC_REG_0 + r) for r in preserved]
    total = 0

    def block(_cpu, _addr, length, _user):
        nonlocal total
        total += length // 4

    if count:
        hook = cpu.hook_add(UC_HOOK_BLOCK, block)
        cpu.ctl_flush_tb()
    cpu.emu_start(symbols[name], STOP, count=3000000)
    if count:
        cpu.hook_del(hook)
        cpu.ctl_flush_tb()
    assert cpu.reg_read(UC_PPC_REG_PC) == STOP
    assert before == [cpu.reg_read(UC_PPC_REG_0 + r) for r in preserved]
    return total


def check(state):
    cpu, _ = state
    rng = random.Random(3731)
    for width in [0, 1, 32, 112, 157, 2048]:
        for opaque in ["none", "all", "prefix"]:
            row = bytearray(rng.randbytes(width * 4))
            for i in range(width):
                skip = opaque == "all" or (opaque == "prefix" and i < width // 2)
                row[4 * i + 3] = 255 if skip else i % 256
            counts, results = [], []
            for name in ("solid", "ag_cover_solid"):
                cpu.mem_write(ROW - 32, GUARD + bytes(row) + GUARD)
                counts.append(call(state, name, ROW, width, count=width == 112))
                results.append(cpu.mem_read(ROW - 32, 64 + 4 * width))
            assert results[0] == results[1]
            assert results[1][:32] == results[1][-32:] == GUARD
            if width == 112:
                print("cover blend opaque =", opaque, "C/PPC instructions", counts)

    cases = [(1, 1, 1, 1), (112, 156, 112, 156), (160, 224, 112, 156),
             (2048, 32, 8, 11), (32, 32, 112, 156), (49, 99, 52, 11), (33, 2048, 8, 11)]
    for w, h, tw, th in cases:
        buffers = {SCALE: struct.pack(">7I", w, h, tw, th, 0, SUM, OUT),
                   SUM: bytes(16 * tw), OUT: b"\x55" * (3 * tw * th)}
        for addr, data in buffers.items():
            cpu.mem_write(addr - 32, GUARD + data + GUARD)
        for y in range(h):
            row = GUARD + rng.randbytes(3 * w) + GUARD
            cpu.mem_write(ROW - 32, row)
            before = {a: bytes(cpu.mem_read(a - 32, len(d) + 64)) for a, d in buffers.items()}
            sample = y == 1 and tw == 112
            c = call(state, "scaleRow", SCALE, y, ROW, count=sample)
            expected = {a: cpu.mem_read(a - 32, len(d)) for a, d in before.items()}
            for a, d in before.items():
                cpu.mem_write(a - 32, d)
            asm = call(state, "ag_cover_scale", SCALE, y, ROW, count=sample)
            assert cpu.mem_read(ROW - 32, len(row)) == row
            for a, d in expected.items():
                assert cpu.mem_read(a - 32, len(d)) == d, (w, h, tw, th, y, a)
                assert d[:32] == d[-32:] == GUARD
            if sample:
                print("cover scale", (w, h, tw, th), "C/PPC instructions", c, asm)
        assert int.from_bytes(cpu.mem_read(SCALE + 16, 4), "big") == th
        assert cpu.mem_read(SUM, 16 * tw) == bytes(16 * tw)


def check_shelf(state):
    cpu, _ = state
    rng = random.Random(4081)
    for w, h, box in [(32, 32, True), (112, 156, False), (161, 225, False),
                      (479, 367, True), (1200, 1200, True), (1200, 32, False)]:
        left = w * 538 // 1024 if box else 0
        tw, th = 112, 156
        initial = {SCALE: struct.pack(">7I", w - left, h, tw, th, 0, SUM, OUT),
                   SUM: bytes(16 * tw), OUT: b"\xad" * (2 * tw * th)}
        for addr, data in initial.items():
            cpu.mem_write(addr - 32, GUARD + data + GUARD)
        for y in range(h):
            row = GUARD + rng.randbytes(w * 3) + GUARD
            cpu.mem_write(ROW - 32, row)
            before = {a: bytes(cpu.mem_read(a - 32, len(d) + 64)) for a, d in initial.items()}
            sample = w == 112 and y == 1
            c = call(state, "shelf_portable", SCALE, y, ROW, left, count=sample)
            expected = {a: cpu.mem_read(a - 32, len(d)) for a, d in before.items()}
            for a, d in before.items():
                cpu.mem_write(a - 32, d)
            asm = call(state, "shelf_native", SCALE, y, ROW, left, count=sample)
            assert cpu.mem_read(ROW - 32, len(row)) == row
            for a, d in expected.items():
                assert cpu.mem_read(a - 32, len(d)) == d, (w, h, box, y, a)
                assert d[:32] == d[-32:] == GUARD
            if sample:
                print("shelf thumbnail, native size, C/PPC instructions", c, asm)
        assert int.from_bytes(cpu.mem_read(SCALE + 16, 4), "big") == th
        assert cpu.mem_read(SUM, 16 * tw) == bytes(16 * tw)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        state = build(Path(temp))
        check(state)
        check_shelf(state)
