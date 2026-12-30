"""Run both glN64_GX TMEM paths as big-endian PowerPC with synthetic texture bytes."""
from pathlib import Path
import random
import struct
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32
from nes_engine import BASE, STOP, SRC, DST, COEF, invoke
from n64 import CORE, ZIG

GFX = CORE / "glN64_GX"


def gx_wrapper():
    """Compile the portable and assembly-backed production loops without GX cache ops."""
    texture = (GFX / "Textures.cpp").read_text()
    convert = (GFX / "convert.h").read_text()
    getters = texture[texture.index("typedef u32 (*GetTexelFunc"):texture.index("inline u32 GetCI4IA_RGBA4444")]
    tables = convert[convert.index("const static unsigned char Three2Four"):convert.index("const static unsigned char One2Eight")]
    rows = texture[texture.index("#if defined(__powerpc__) && defined(__GX__)"):texture.index("void TextureCache_LoadBackground")]
    bg, normal = texture.split("#ifdef AG_GX_ROWS")[1:]
    code = """
#define __GX__ 1
#define min(a,b) ((a)<(b)?(a):(b))
#define NULL 0
#define _sync() ((void)0)
#define TMEM ((u64*)0x200020)
#define RDRAM ((u8*)TMEM)
typedef unsigned short u16;
typedef int s32;
static struct {struct {s32 k0,k1,k2,k3;} convert;} gDP;
struct CachedTexture {u32 realWidth, realHeight, tMem, palette;};
""" + tables + getters + rows + """
extern "C" void GXTEST(u8 *dest, u32 index, u32 bg, const u32 *p) {
    GetTexelFunc functions[] = {
        GXGetIA31_IA4, GXGetI4_IA4, GXGetIA44_IA4,
        GXGetCI4IA_IA8, GXGetCI8IA_IA8, GXGetCI16IA_IA8,
        GXGetCI4RGBA_RGB5A3, GXGetCI8RGBA_RGB5A3, GXGetCI16RGBA_RGB5A3,
        GXGetI8_IA8, GXGetIA88_IA8, GXGetRGBA5551_RGB5A3, GXGetRGBA8888_RGBA8, GXGetUYVY8888_RGBA8
    };
    gDP.convert.k0=p[16]; gDP.convert.k1=p[17]; gDP.convert.k2=p[18]; gDP.convert.k3=p[19];
    u32 GXsize = index < 3 ? 1 : index >= 12 ? 4 : 2;
    GetTexelFunc GetTexel = functions[index];
    CachedTexture tex = {p[0],p[1],p[2],p[3]};
    CachedTexture *texInfo = &tex;
    u32 x,y,i,j,k,l,tx,ty,line=p[4],bpl=p[5],wrapS=p[6],wrapT=p[7];
    u16 clampSClamp=p[8],maskSMask=p[9],mirrorSBit=p[10],postClampS=p[11];
    u16 clampTClamp=p[12],maskTMask=p[13],mirrorTBit=p[14],postClampT=p[15];
    if(bg) {
        u8 *src;
        struct { struct { u32 address; } bgImage; } gSP = {{p[2]}};
#ifdef AG_GX_ROWS
""" + bg[:bg.index("#ifdef SHOW_DEBUG")] + """
        }
    } else {
        u64 *src;
#ifdef AG_GX_ROWS
""" + normal[:normal.index("#ifdef SHOW_DEBUG")] + """
        }
    }
}
"""
    return "\n".join(line for line in code.splitlines() if "__asm__ volatile" not in line)


def check_gx(state, rng):
    assert SRC == 0x200020
    count = 0
    for index in range(14):
        for bg in (0, 1):
            for case in range(24):
                width = rng.choice([1, 7, 8, 11, 16, 29])
                height = rng.choice([1, 3, 4, 7, 13])
                axes = []
                for axis in range(2):
                    wrap = rng.choice([2, 4, 8, 16, 32])
                    axes.extend([rng.choice([1, 5, 15, 65535]), wrap-1,
                                 rng.choice([0, wrap]), rng.choice([3, 13, 65535])])
                measure = index in (1, 6, 11, 12, 13) and case == 0 and not bg
                if measure:
                    width = height = 16
                    axes = [15, 15, 0, 65535] * 2
                args = [width, height, rng.randrange(512), rng.randrange(16), rng.randrange(1, 16),
                        128, rng.randrange(1, 32), rng.randrange(1, 16), *axes]
                buffers = {SRC: rng.randbytes(8192), DST: rng.randbytes(4096),
                           COEF: struct.pack(">16I4i", *args, *(rng.randrange(-512,512) for _ in range(4)))}
                outputs = [invoke(state, prefix+"_gx", (DST, index, bg, COEF), buffers, measure)
                           for prefix in ("ref", "native")]
                assert outputs[0][0] == outputs[1][0], (index, bg, args)
                if measure:
                    print("GX format", index, "16x16 C++ / PPC", outputs[0][1], outputs[1][1])
                count += 1
    print("PASS N64 GX", count, "textures, all 14 row kernels, wrap/mirror/clamp and ABI")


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
    (tmp / "wrapper.cpp").write_text(code+gx_wrapper())
    for name, flags in [("ref", ["-DAFTERGLOW_PORTABLE"]), ("native", [])]:
        subprocess.run([ZIG, "c++", "-target", "powerpc-freestanding-eabi", "-ffreestanding",
                        "-O3", "-fno-strict-aliasing", "-fno-exceptions", *flags,
                        f"-DTILE={name}_tile", f"-DBLOCK={name}_block", f"-DGXTEST={name}_gx",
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
    check_gx(state, rng)


if __name__ == "__main__":
    main()
