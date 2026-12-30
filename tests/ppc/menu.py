"""Verify big-endian GX cover tiles against portable makeThumb using Zig cc and Unicorn."""
from pathlib import Path
import random
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32
from check import BASE, DST, ROOT, SRC, STOP, ZIG, run


def build(tmp):
    patch = (ROOT / "nintendont/start-menu.patch").read_text()
    start = patch.index("+extern void ag_cover_strip(")
    body = patch[start:patch.index("+bool CoverPic_Make(", start)]
    body = "\n".join(line[1:] for line in body.splitlines())
    # Replace only allocation with our test destination. Include the real header and size writes.
    source = """
typedef unsigned int u32;
typedef unsigned char u8;
typedef int bool;
typedef struct { u8 *thumb; u32 thumbSize; } CoverPic;
#define NULL ((void*)0)
#define false 0
#define true 1
#define COVER_W 112
#define COVER_H 156
#define COVER_SIZE (COVER_W * COVER_H * 2)
#define memalign(align,size) ((u8*)0x300020)
#define memset __builtin_memset
#define memcpy __builtin_memcpy
""" + body + """
void optimized(const u8 *rgb, u32 bytes) {
    CoverPic t;
    if (!makeThumb(rgb,bytes,&t) || t.thumbSize != 32+COVER_SIZE || t.thumb != (u8*)0x300020)
        __builtin_trap();
}
#define AFTERGLOW_PORTABLE
#define makeThumb portableThumb
""" + body + """
void original(const u8 *rgb, u32 bytes) {
    CoverPic t;
    if (!makeThumb(rgb,bytes,&t) || t.thumbSize != 32+COVER_SIZE || t.thumb != (u8*)0x300020)
        __builtin_trap();
}
"""
    (tmp / "test.c").write_text(source)
    for n, path in enumerate([tmp / "test.c", ROOT / "nintendont/ppc/cover.S"]):
        subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi", "-DHW_RVL",
                        "-std=gnu89", "-O3", "-c", str(path), "-o", f"{n}.o"], cwd=tmp, check=True)
    subprocess.run([ZIG, "ld.lld", "-m", "elf32ppc", f"-Ttext={BASE:#x}", "-e", "optimized",
                    "0.o", "1.o", "-o", "test.elf"], cwd=tmp, check=True)
    cpu = Uc(UC_ARCH_PPC, UC_MODE_BIG_ENDIAN | UC_MODE_PPC32)
    cpu.mem_map(0x10000, 0x500000)
    with (tmp / "test.elf").open("rb") as f:
        elf = ELFFile(f)
        for section in elf.iter_sections():
            if section["sh_flags"] & 2 and section.data_size:
                assert section["sh_addr"] + section.data_size < STOP
                cpu.mem_write(section["sh_addr"], section.data())
        symbols = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
    return cpu, symbols


def expected(rgb, width, height):
    result = bytearray()
    for y in range(0, height, 4):
        for x in range(0, width, 4):
            for dy in range(4):
                for dx in range(4):
                    pos = ((y + dy) * width + x + dx) * 3
                    r, g, b = rgb[pos:pos + 3]
                    color = (r >> 3) << 11 | (g >> 2) << 5 | (b >> 3)
                    result.extend(color.to_bytes(2, "big"))
    return result


def main():
    rng = random.Random(37)
    with tempfile.TemporaryDirectory() as temp:
        state = build(Path(temp))
        for count in (0, 1, 2, 28, 64):
            rgb = rng.randbytes(count * 48)
            out, _ = run(state, "ag_cover_strip", [DST, SRC, count], rgb, count * 32, DST)
            assert out == expected(rgb, count * 4, 4)
        size = 112 * 156
        for rgb in [rng.randbytes(size * 3), bytes(size * 3), b"\xff" * (size * 3),
                    bytes(i & 255 for i in range(size * 3))]:
            file_size = 0x12345678
            header = b"THM1" + file_size.to_bytes(4, "big") + bytes(24)
            outputs = [run(state, name, [SRC, file_size], rgb, 32 + size * 2, DST, True)
                       for name in ("original", "optimized")]
            assert outputs[0][0] == outputs[1][0] == header + expected(rgb, 112, 156)
        print("PASS: 112x156 thumbnails including header and guards. PPC instructions",
              outputs[0][1], "->", outputs[1][1])


if __name__ == "__main__":
    main()
