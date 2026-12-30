"""Run both glN64_GX TMEM paths as big-endian PowerPC with synthetic texture bytes."""
from pathlib import Path
import random
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32
from nes_engine import BASE, STOP, SRC, DST, invoke
from n64 import CORE, ZIG

GFX = CORE / "glN64_GX"


def build(tmp):
    gdp = (GFX / "gDP.cpp").read_text()
    convert = (GFX / "convert.h").read_text()
    interleave = convert[convert.index("static inline void DWordInterleave"):convert.index("inline u32 swapdword")]
    tile = gdp[gdp.index("#ifdef AG_TMEM_PPC\n\tag_tmem_tile"):]
    block = gdp[gdp.index("#ifdef AG_TMEM_PPC\n\tag_tmem_block"):]
    decls = gdp[gdp.index("#if defined(__powerpc__) && defined(_BIG_ENDIAN)"):gdp.index("void gDPLoadTile(")]
    code = """
#define __LINUX__ 1
#define _BIG_ENDIAN 1
typedef unsigned int u32;
typedef unsigned long long u64;
typedef unsigned char u8;
struct Tile { u32 size, tmem; };
struct DP { Tile *loadTile; struct { u32 bpl; } textureImage; };
enum { G_IM_SIZ_32b = 1 };
// Use a freestanding word loop in place of the platform's memcpy for reference tests.
static void memcpy(void *p, const void *q, u32 bytes) {
    for (u32 i=0; i<bytes/4; i++)
        ((u32*)p)[i] = ((const u32*)q)[i];
}
""" + decls + interleave + """
extern "C" void TILE(u64 *dest, u8 *src, u32 line, u32 height, u32 stride, u32 wide) {
    Tile t = {wide,0};
    DP gDP = {&t,{stride}};
    u32 y, bpl = line << 3;
    void (*Interleave)(void *,u32) = wide ? QWordInterleave : DWordInterleave;
""" + tile[:tile.index("gDP.textureMode")] + """
}
extern "C" void BLOCK(u64 *dest, u64 *src, u32 units, u32 dxt, u32 wide) {
    Tile t = {wide,0};
    DP gDP = {&t,{0}};
    u32 bytes = units << 3;
    u64 *TMEM = dest;
""" + block[:block.index("gDP.textureMode")] + """
}
"""
    (tmp / "wrapper.cpp").write_text(code)
    for name, flags in [("ref", ["-DAFTERGLOW_PORTABLE"]), ("native", [])]:
        subprocess.run([ZIG, "c++", "-target", "powerpc-freestanding-eabi", "-ffreestanding",
                        "-O3", "-fno-strict-aliasing", "-fno-exceptions", *flags,
                        f"-DTILE={name}_tile", f"-DBLOCK={name}_block",
                        "-c", "wrapper.cpp", "-o", name+".o"], cwd=tmp, check=True)
    subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi", "-c",
                    GFX / "tmem.S", "-o", "tmem.o"], cwd=tmp, check=True)
    subprocess.run([ZIG, "ld.lld", "-m", "elf32ppc", "-Ttext=0x100000", "-e", "native_tile",
                    "ref.o", "native.o", "tmem.o", "-o", "test.elf"], cwd=tmp, check=True)
    cpu = Uc(UC_ARCH_PPC, UC_MODE_BIG_ENDIAN | UC_MODE_PPC32)
    cpu.mem_map(BASE, 0x210000)
    with (tmp / "test.elf").open("rb") as f:
        elf = ELFFile(f)
        for sec in elf.iter_sections():
            if sec["sh_flags"] & 2 and sec.data_size:
                assert sec["sh_addr"] + sec.data_size < STOP
                cpu.mem_write(sec["sh_addr"], sec.data())
        symbols = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
    assert "ag_tmem_tile" in symbols and "ag_tmem_block" in symbols
    return cpu, symbols


def main():
    with tempfile.TemporaryDirectory() as tmp:
        state = build(Path(tmp))
    rng = random.Random(640)
    count = 0

    def check(name, offset, size, args, measure=False):
        nonlocal count
        buffers = {SRC: rng.randbytes(offset+size), DST: rng.randbytes(4096)}
        outputs = [invoke(state, prefix+name, (DST, SRC+offset, *args), buffers, measure)
                   for prefix in ("ref_", "native_")]
        assert outputs[0][0] == outputs[1][0], (name, offset, args)
        if measure:
            print("TMEM", name, args, "C++ (word copy) / PPC", outputs[0][1], outputs[1][1])
        count += 1

    for wide in (0, 1):
        for line in [1, 2, 3, 4, 7, 8, 15, 32, 64, 256]:
            line <<= wide
            for h in {0, 1, min(3, 512//line), min(8, 512//line), 512//line}:
                for offset in range(4):
                    stride = line*8 + offset*3
                    check("tile", offset, stride*h+8, (line, h, stride, wide),
                          line == 8 and h == 64 and offset == 0)
        for n in [1, 2, 3, 4, 5, 8, 11, 21, 127, 512]:
            for dxt in [0, 1, 63, 128, 256, 511, 512, 683, 1024, 2047, 2048, 2049,
                        3072, 4095, *(rng.randrange(4096) for _ in range(20))]:
                check("block", rng.randrange(4), n*8, (n, dxt, wide), n == 512 and dxt == 256)
    print("PASS N64 TMEM", count, "tile/block transfers, RDRAM offsets, odd runs and ABI")


if __name__ == "__main__":
    main()
