"""Compare real big-endian PPC machine code to update 36 behavior using synthetic data."""
import os
import random
import struct
import subprocess
import tempfile
from pathlib import Path

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32, UC_HOOK_BLOCK
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_PC, UC_PPC_REG_LR

ROOT = Path(__file__).resolve().parents[2]
ZIG = os.getenv("ZIG", "zig")
BASE, STOP, SRC, DST, STACK = 0x100000, 0x1ff000, 0x200020, 0x300020, 0x4ff000
GUARD = b"\xa5" * 32


def build(tmp):
    s = (ROOT / "nintendont/start-menu.patch").read_text()
    s = s[s.index("+static void blurTiles("):s.index("+static void showPicture(")]
    body = "\n".join(line[1:] for line in s.splitlines())
    n = (ROOT / "nintendont/cores/n64/n64.c").read_text()
    n = n[n.index("static void straighten"):n.index("static u8 *pieceAt")]
    # Compile the old and new paths side by side. C in this harness uses
    # fixed RAM addresses for the two buffers to avoid external runtime calls.
    c = """
typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;
#define texture ((u16*)0x200020)
#define blurred ((u16*)0x300020)
#define DCFlushRange(x,y) ((void)0)
static int texW, texH, blurW, blurH;
enum {STRAIGHT, HALVES, WORDS};
static int order;
#define AFTERGLOW_PORTABLE
""" + n + """
void original_rom(u8 *p, u32 words, int halves) {
    order = halves ? HALVES : WORDS;
    straighten(p, words * 4);
}
#undef AFTERGLOW_PORTABLE
#if 1
""" + body + """
void optimized(int w,int h) { texW=w;texH=h;blur(); }
#define AFTERGLOW_PORTABLE
#define blur original_blur
""" + body[body.index("static void blur(void)"):] + """
void original(int w,int h) { texW=w;texH=h;blur(); }
"""
    (tmp / "test.c").write_text(c)
    files = [tmp / "test.c", ROOT / "nintendont/ppc/blur.S",
             ROOT / "nintendont/cores/n64/rom_order.S", ROOT / "nintendont/ppc/play_pixels.S"]
    for i, path in enumerate(files):
        subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi", "-O3",
                        "-c", str(path), "-o", f"{i}.o"], cwd=tmp, check=True)
    subprocess.run([ZIG, "ld.lld", "-m", "elf32ppc", "-Ttext=0x100000", "-e", "optimized",
                    "0.o", "1.o", "2.o", "3.o", "-o", "test.elf"], cwd=tmp, check=True)
    u = Uc(UC_ARCH_PPC, UC_MODE_BIG_ENDIAN | UC_MODE_PPC32)
    u.mem_map(0x10000, 0x500000)
    with (tmp / "test.elf").open("rb") as f:
        elf = ELFFile(f)
        for sec in elf.iter_sections():
            if sec["sh_flags"] & 2 and sec.data_size:
                assert sec["sh_addr"] + sec.data_size < STOP
                u.mem_write(sec["sh_addr"], sec.data())
        symbols = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
    return u, symbols


def run(state, name, args, data, size, dest, count=False):
    cpu, symbols = state
    cpu.mem_write(SRC - 32, GUARD + data + GUARD)
    if dest != SRC:
        cpu.mem_write(dest - 32, GUARD + b"\x5a" * size + GUARD)
    cpu.reg_write(UC_PPC_REG_LR, STOP)
    cpu.reg_write(UC_PPC_REG_0 + 1, STACK)
    for i, v in enumerate(args, 3):
        cpu.reg_write(UC_PPC_REG_0 + i, v)
    total = 0

    def block(_u, _addr, length, _user):
        nonlocal total
        total += length // 4

    if count:
        handle = cpu.hook_add(UC_HOOK_BLOCK, block)
        cpu.ctl_flush_tb()
    cpu.emu_start(symbols[name], STOP, timeout=10000000)
    if count:
        cpu.hook_del(handle)
        cpu.ctl_flush_tb()
        assert total > 0
    assert cpu.reg_read(UC_PPC_REG_PC) == STOP
    assert cpu.reg_read(UC_PPC_REG_0 + 1) == STACK
    assert cpu.mem_read(dest - 32, 32) == GUARD and cpu.mem_read(dest + size, 32) == GUARD
    if dest != SRC:
        assert cpu.mem_read(SRC, len(data)) == data
    return cpu.mem_read(dest, size), total


def check_play(state, rng):
    def tile(x, y, pitch):
        return 2 * ((y & ~3)*pitch + (x & ~3)*4 + (y & 3)*4 + (x & 3))

    for w, h in [(1, 1), (160, 144), (239, 157), (256, 224), (640, 480)]:
        pitch = (w + 3) & ~3
        data = rng.randbytes(pitch * ((h + 3) & ~3) * 2)
        expected = bytearray(112 * 84 * 2)
        for y in range(84):
            for x in range(112):
                p = tile(x*w//112, y*h//84, pitch)
                q = tile(x, y, 112)
                expected[q:q+2] = data[p:p+2]
        out, _ = run(state, "ag_thumbnail", [DST, SRC, w, h, pitch], data, len(expected), DST)
        assert out == expected

    for length in (0, 1, 8, 17):
        entries = [(1 << i, 1 << (i+4), 1 << (i+8), 1 << i) for i in range(length)]
        data = b"".join(struct.pack(">4I", *row) for row in entries) + bytes(16)
        for col in (0, 4, 8, 12):
            for held in [0, 0xffffffff, *(rng.getrandbits(32) for _ in range(12))]:
                result = 0
                for row in entries:
                    if held & (row[col//4] if col != 12 else row[1] | row[2]):
                        result |= row[3]
                run(state, "ag_buttons", [SRC, held, col], data, 0, DST)
                assert state[0].reg_read(UC_PPC_REG_0 + 3) == result
    print("PASS save thumbnails and controller masks")


def main():
    rng = random.Random(37)
    with tempfile.TemporaryDirectory() as tmp:
        state = build(Path(tmp))
        for halves in (0, 1):
            for words in [*range(18), 256, 16384]:
                data = rng.randbytes(words * 4)
                stride = 2 if halves else 4
                expected = b"".join(data[i:i+stride][::-1] for i in range(0, len(data), stride))
                calls = [run(state, name, [SRC, words, halves], data, len(data), SRC, words == 256)
                         for name in ("original_rom", "ag_rom_order")]
                assert calls[0][0] == calls[1][0] == expected
                if words == 256:
                    print("ROM", stride, "byte swap, 1 KiB, PPC instructions", calls[0][1], "->", calls[1][1])
        for w, h in [(4, 4), (8, 12), (16, 16), (68, 36), (240, 160), (256, 224), (640, 480)]:
            size = ((w + 15) // 16) * ((h + 15) // 16) * 32
            for data in (rng.randbytes(w*h*2), b"\xff" * (w*h*2)):
                count = w == 68 and data[0] != 255
                old, before = run(state, "original", [w,h], data, size, DST, count)
                new, after = run(state, "optimized", [w,h], data, size, DST, count)
                assert old == new, (w,h)
                if count:
                    print("Pause blur, 68x36, PPC instructions", before, "->", after)
        check_play(state, rng)
    print("PASS ROM order, GX blur, padding and guards")


if __name__ == "__main__":
    main()
