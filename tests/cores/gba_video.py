"""Differential Broadway tests for GB/GBA video and controls.

Requires Zig (set ZIG to override), Unicorn and pyelftools. Runs both the
source fallback and assembly on a big-endian PPC32 CPU with synthetic data.
"""
import os
from pathlib import Path
import random
import struct
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32, UC_HOOK_BLOCK, UC_HOOK_MEM_READ
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_PC, UC_PPC_REG_LR


GBA = Path(__file__).resolve().parents[2] / "nintendont/cores/gba"
ZIG = os.environ.get("ZIG", "zig")
CODE, STOP, DST, SRC, MAP, PALETTE, TILES, STACK = [n << 20 for n in range(1, 9)]
GUARD = b"\x9a" * 32


def between(text, start, end):
    return text[text.index(start):text.index(end, text.index(start))]


def build(folder):
    host = (GBA / "gba.cpp").read_text()
    gb = (GBA / "vba/gb/GB.cpp").read_text()
    gba = (GBA / "vba/gba/GBA.cpp").read_text()
    gfx = (GBA / "vba/gba/GBAGfx.cpp").read_text()
    core = (GBA.parent / "include/core.h").read_text()
    # Compile the original fallback bodies directly. The surrounding menu,
    # global buffers and emulated hardware are replaced with arguments.
    code = '''
#include "vba/common/Port.h"
#include "broadway.h"
#define WII_PREFETCH(x) ((void)0)
''' + between(core, "enum { CORE_A", "};") + "};\n"
    for n in (0, 1):
        code += f'extern "C" void PREF_window{n}(bool *gfxInWin{n},u16 WIN{n}H)\n'
        code += between(gba, f"void CPUUpdateWindow{n}()", "\n}").split("()", 1)[1] + "\n}\n"
    code += 'extern "C" void PREF_window_y(bool *latch, int state, u16 VCOUNT, u16 WIN0V, u16 WIN1V) {\n'
    code += '  bool &winYActive0=latch[0], &winYActive1=latch[1]; winYActive0=state&1; winYActive1=state&2;\n'
    code += between(gfx, "void gfxUpdateWindowY() {", "\n}").split("{", 1)[1] + "\n}\n"
    mode0 = (GBA / "vba/gba/Mode0.cpp").read_text()
    code += 'extern "C" bool PREF_blank(u32 *lineMix, int DISPCNT) '
    code += between(mode0, "static inline bool mode0CheckBlanking()", "\n}").split("()", 1)[1] + "\n}\n"
    code += between(gfx, "static inline void gfxClearArray", "union TileEntry")
    code += between(gfx, "#ifdef AG_VBA_PPC\nstatic constexpr", "static inline void gfxDrawTile(")
    code += '''
extern "C" void PREF_gba_clear(u32 *line) { gfxClearArray(line); }
extern "C" void PREF_gba_tile8(const u16 *entry,int y,const u8 *tiles,u16 *palette,u32 priority,u32 *dest) {
    gfxReadTile_Dest(entry,y,tiles,palette,priority,dest);
}
extern "C" void PREF_gba_tile4(const u16 *entry,int y,const u8 *tiles,u16 *palette,u32 priority,u32 *dest) {
    gfxReadTilePal_Dest(entry,y,tiles,palette,priority,dest);
}
extern "C" void PREF_gba_map(u16 *systemColorMap16) {
    int i;
''' + between(host, "#ifdef AG_VBA_PPC\n\tag_gba_map", "\n}") + "\n}\n"
    code += 'extern "C" void PREF_gba_pads(const u32 *pad, u32 *held) {\n'
    code += between(host, "int i;\n#ifdef AG_VBA_PPC", "\tdrawn = vbaFrameDone") + "}\n"
    code += 'extern "C" void PREF_gba_line(u16 *dest, u32 *lineMix, u16 *systemColorMap16) {\n'
    code += between(gba, "#ifdef AG_VBA_PPC\n\tag_gba_line", "\n}") + "\n}\n"
    code += 'extern "C" void PREF_gb_line(u16 *dest, u16 *gbLineMix, u16 *systemColorMap16, int gbBorderColumnSkip) {\n'
    code += "bool gbBorderOn = gbBorderColumnSkip != 0;\n"
    code += between(gb, "#ifdef AG_VBA_PPC\n\tag_gb_line", "\n}") + "\n}\n"
    code += """
namespace PREF_objects {
#define vram ((u8*)0x700000)
#define paletteRAM ((u8*)0x600000)
#define oam ((u8*)0x400000)
#define lineOBJpixleft ((int*)0x500000)
static int layerEnable;
static u16 DISPCNT, MOSAIC, VCOUNT;
""" + gfx[gfx.index("#ifdef AG_VBA_PPC\nvoid gfxDrawSprites("):] + """
extern "C" void PREF_gba_objects(u32 *dst, int layer, u16 display, u16 mosaic, u16 y, int window) {
    DISPCNT = display;
    VCOUNT = y;
    MOSAIC = mosaic;
    layerEnable = layer;
    if (window) gfxDrawOBJWin(dst);
    else gfxDrawSprites(dst);
}
#undef vram
#undef paletteRAM
#undef oam
#undef lineOBJpixleft
}
"""
    code += """
namespace PREF_scroll {
#define vram ((u8*)0x700000)
#define paletteRAM ((u8*)0x600000)
#define VCOUNT (*(u16*)0x400000)
#define MOSAIC (*(u16*)0x400002)
static inline void memcpy(u32 *to, const u32 *from, unsigned bytes) {
    for (unsigned i = 0; i < bytes / 4; ++i) to[i] = from[i];
}
""" + between(gfx, "typedef void (*TileReader_Dest)", "#ifdef AG_VBA_PPC\n// Share one register")
    code += """
extern "C" void PREF_gba_text(u16 control, u16 x, u16 y, u32 *dest) {
    gfxDrawTextScreen(control, x, y, dest);
}
}
"""
    gb_gfx = (GBA / "vba/gb/gbGfx.cpp").read_text()
    code += """
#include <stddef.h>
namespace PREF_gb_objects {
#define gbSpritesTicks (*(u8 (*)[300])0x300000)
#define gbLineMix ((u16*)0x310000)
#define gbLineBuffer ((u16*)0x320000)
#define gbOAMLatch ((u8*)0x400000)
#define gbObp0Line ((u8*)0x410000)
#define gbObp1Line ((u8*)0x420000)
#define gbPalette ((u16*)0x500000)
#define gbSgbATF ((u8*)0x510000)
#define gbColorFilter ((u16*)0x600000)
#define gbMemory ((u8*)0x700000)
#define gbVram ((u8*)0x708000)
static int gbCgbMode, gbSgbMode, gbColorOption, gbSpeed, register_VBK, register_LCDC;
static int register_LY, layerSettings;
static void memset(u8 *p, int value, unsigned size) {
    for (unsigned i=0; i<size; ++i) ((volatile u8*)p)[i]=value;
}
static bool ColorizeGameboy;
static void gbSetObj0Palette(u8 value) { *(u8*)0x330000 = value; }
static void gbSetObj1Palette(u8 value) { *(u8*)0x330001 = value; }
""" + gb_gfx[gb_gfx.index("void gbDrawSpriteTile("):] + """
extern "C" void PREF_gb_objects(int draw, int lcdc, int y, int mode, int layer) {
    layerSettings = layer;
    register_LY = y;
    register_LCDC = lcdc;
    gbCgbMode = mode & 1;
    gbSgbMode = mode & 2;
    ColorizeGameboy = mode & 4;
    gbColorOption = mode & 8;
    gbSpeed = mode & 16;
    gbDrawSprites(draw);
}
extern "C" void PREF_gb_sprite(int x, int flags, int speed) {
    gbSpeed = speed;
    gbDrawSpriteTile(0, x, 0, 0, flags, 0, 0);
}
}
"""
    # Compile the complete renderer with just the missing freestanding
    # header declarations, so the real globals and prototypes are checked.
    (folder / "zlib.h").write_text("typedef void *gzFile;\n")
    (folder / "string.h").write_text('extern "C" void *memcpy(void *, const void *, unsigned);\n')
    for name in ("portable", "native"):
        subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi", "-DHW_RVL", "-DVBAGX",
                        "-D__ppc__", "-I", str(GBA), "-I", str(GBA / "vba"), "-I", str(folder),
                        *(["-DAFTERGLOW_PORTABLE"] if name == "portable" else []),
                        "-c", str(GBA / "vba/gba/GBAGfx.cpp"), "-o", f"gfx_{name}.o"], cwd=folder, check=True)
    files = []
    for name in ("ref", "ppc", "video", "objects", "gb_objects"):
        path = GBA / (name + ".S")
        if name in ("ref", "ppc"):
            path = folder / (name + ".cpp")
            path.write_text(code.replace("PREF_", name + "_"))
        files.append(name + ".o")
        subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi", "-O3", "-DHW_RVL",
                        "-I", str(GBA), "-fno-strict-aliasing",
                        *(["-DAFTERGLOW_PORTABLE"] if name == "ref" else []),
                        "-c", str(path), "-o", files[-1]], cwd=folder, check=True)
    subprocess.run([ZIG, "ld.lld", "-m", "elf32ppc", "-Ttext=0x100000", "-e", "ppc_gba_map",
                    *files, "-o", "test.elf"], cwd=folder, check=True)
    cpu = Uc(UC_ARCH_PPC, UC_MODE_BIG_ENDIAN | UC_MODE_PPC32)
    cpu.mem_map(CODE, STACK - CODE + 4096)
    with (folder / "test.elf").open("rb") as stream:
        elf = ELFFile(stream)
        for section in elf.iter_sections():
            if section["sh_flags"] & 2 and section.data_size:
                assert section["sh_addr"] + section.data_size < STOP
                cpu.mem_write(section["sh_addr"], section.data())
        symbols = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
    return cpu, symbols


def main():
    rng = random.Random(37)
    with tempfile.TemporaryDirectory() as tmp:
        cpu, symbols = build(Path(tmp))
    preserved = {i: 0xA5000000 + i for i in (2, *range(13, 32))}
    preserved[1] = STACK

    def compare(name, args, size, measure=False, dest=DST):
        results, counts = [], []
        gb_draw = name == "gb_objects" and args[0]
        if gb_draw:
            tags = bytes(cpu.mem_read(0x320000, 320))
            ticks = bytes(cpu.mem_read(DST, 300))
        objects = name == "gba_objects"
        if objects:
            budget = bytes(cpu.mem_read(MAP, 512))
        for variant in ("ref_", "ppc_"):
            if gb_draw:
                cpu.mem_write(0x320000-32, GUARD + tags + GUARD)
                cpu.mem_write(0x330000, bytes(2))
            if objects:
                cpu.mem_write(MAP - 32, GUARD + budget + GUARD)
            cpu.mem_write(dest - 32, GUARD + b"\x6a" * size + GUARD)
            for i, value in {**preserved, **dict(enumerate(args, 3))}.items():
                cpu.reg_write(UC_PPC_REG_0 + i, value)
            cpu.reg_write(UC_PPC_REG_LR, STOP)
            total = 0

            def block(_cpu, _address, length, _user):
                nonlocal total
                total += length // 4

            if measure:
                hook = cpu.hook_add(UC_HOOK_BLOCK, block)
                cpu.ctl_flush_tb()
            cpu.emu_start(symbols[variant + name], STOP, count=2000000)
            if measure:
                cpu.hook_del(hook)
                cpu.ctl_flush_tb()
                counts.append(total)
            assert cpu.reg_read(UC_PPC_REG_PC) == STOP
            assert all(cpu.reg_read(UC_PPC_REG_0 + i) == v for i, v in preserved.items())
            assert cpu.mem_read(dest - 32, 32) == cpu.mem_read(dest + size, 32) == GUARD
            results.append(bytes(cpu.mem_read(dest, size)))
            if gb_draw:
                assert cpu.mem_read(0x320000-32, 32) == cpu.mem_read(0x320000+320, 32) == GUARD
                assert cpu.mem_read(DST, 300) == ticks
                results[-1] += cpu.mem_read(0x320000, 320) + cpu.mem_read(0x330000, 2)
            if objects:
                assert cpu.mem_read(MAP-32, 32) == cpu.mem_read(MAP+512, 32) == GUARD
                remaining = bytes(cpu.mem_read(MAP, 512))
                if args[-1] or not args[1] & 0x1000:
                    assert remaining == budget
                results[-1] += remaining
        if results[0] != results[1]:
            i = next(i for i, (a, b) in enumerate(zip(*results)) if a != b) & ~3
            raise AssertionError((name, args, i // 4, [v[i:i+16].hex() for v in results]))
        if measure:
            assert min(counts) > 0
            label = name if not objects else ("obj_window" if args[-1] else "sprites")
            print(f"{label}: PPC instructions C++ {counts[0]} -> asm {counts[1]}")
        return results[0]

    color_map = compare("gba_map", [DST], 131072, True)
    cpu.mem_write(MAP, color_map)
    compare("gba_clear", [DST], 960, True)
    compare("blank", [DST, 0x80], 960, True)
    boundaries = (0, 1, 2, 3, 4, 15, 16, 17, 119, 120, 237, 238, 239, 240, 241, 255)
    for n in (0, 1):
        for x0 in boundaries:
            for x1 in boundaries:
                ptr = DST + ((x0 ^ x1) & 3)
                compare(f"window{n}", [ptr, (x0 << 8) | x1], 240, x0 == 17 and x1 == 237, ptr)
    for y in range(256):
        for state in range(4):
            v0 = (y << 8) | (y if state == 1 else 228)
            v1 = (27 << 8) | y
            compare("window_y", [DST, state, y, v0, v1], 2)
    for first in range(0, 4096, 4):
        pads = [(rng.getrandbits(20) << 12) | i for i in range(first, first + 4)]
        cpu.mem_write(SRC, struct.pack(">4I", *pads))
        compare("gba_pads", [SRC, DST], 16, first == 2048)
    for i in range(16):
        data = rng.randbytes(960)
        cpu.mem_write(SRC, data)
        compare("gba_line", [DST, SRC, MAP], 482, i == 0)
        for skip in (0, 1, 48):
            ptr = DST + (i & 1) * 2
            compare("gb_line", [ptr, SRC, MAP, skip], 322 + 2 * skip, i == skip == 0, ptr)
        assert cpu.mem_read(SRC, 960) == data
    palette = rng.randbytes(512)
    tiles = bytes(64) + bytes(range(64)) + rng.randbytes(65536 - 128)
    cpu.mem_write(PALETTE, palette)
    cpu.mem_write(TILES, tiles)
    for bits in (4, 8):
        for bank in range(16):
            for flip in range(4):
                for y in range(8):
                    number = [0, 1, 2, 1023][bank % 4] if y == 0 else rng.randrange(1024)
                    entry = bank << 12 | flip << 10 | number
                    cpu.mem_write(SRC, struct.pack("<H", entry))
                    compare("gba_tile" + str(bits), [SRC, y + 248, TILES, PALETTE,
                            (1 + 2 * (bank % 4)) << 24, DST], 32, (bank, flip, y) == (0, 0, 1))
    assert cpu.mem_read(MAP, len(color_map)) == color_map
    assert cpu.mem_read(TILES, len(tiles)) == tiles and cpu.mem_read(PALETTE, 512) == palette
    tiles = rng.randbytes(0x20000)
    cpu.mem_write(TILES, tiles)
    for size in range(4):
        for depth in (0, 128):
            for i in range(128):
                x = (248 if i < 64 else 504) + (i & 7) if i % 64 < 16 else rng.randrange(512)
                y = rng.choice((0, 248, 255, 256, 511))
                control = (size << 14) | depth | (rng.randrange(0x2000) & 0x1f0f)
                if i >= 8:
                    control |= 64
                regs = struct.pack(">HH", rng.randrange(160), rng.randrange(256))
                cpu.mem_write(SRC, regs)
                compare("gba_text", [control, x, y, DST], 960, size == 3 and i == 7)
                assert cpu.mem_read(SRC, 4) == regs
    assert cpu.mem_read(TILES, len(tiles)) == tiles and cpu.mem_read(PALETTE, 512) == palette
    # A three-pixel mosaic group carries a nonzero phase from the first
    # 8-pixel sprite. At x=0 the next sprite must use its own color.
    reads = []
    hook = cpu.hook_add(UC_HOOK_MEM_READ, lambda *args: reads.append(args[2]), begin=DST-4, end=DST-1)
    disabled = struct.pack("<4H", 0x200, 0, 0, 0)
    cpu.mem_write(PALETTE + 512, struct.pack("<3H", 0, 0x1234, 0x5678))
    cpu.mem_write(TILES + 65536, bytes([1] * 64 + [2] * 64))
    cpu.mem_write(SRC, struct.pack("<8H", 0x3000, 16, 0, 0, 0x3000, 0, 2, 0) + disabled * 126)
    edge = compare("gba_objects", [DST, 0x1000, 0, 0x200, 0, 0], 960)
    cpu.hook_del(hook)
    assert not reads and struct.unpack_from(">I", edge)[0] == 0x5678
    # Each color scanline produces the 128 cycle counters consumed
    # by the next OBJ-window pass, including when the budget runs out.
    palette = rng.randbytes(1024)
    video = rng.randbytes(0x18000)
    cpu.mem_write(PALETTE, palette)
    cpu.mem_write(TILES, video)
    # Cover every shape, size, bit depth, flip, mapping and OBJ plane.
    # Boundary tiles wrap VRAM and overlapping edges mix packed and clipped rows.
    positions = (0, 3, 64, 128, 176, 177, 239)
    for i in range(512):
        a0 = ((i & 3) << 14) | (((i >> 4) & 1) << 13) | ((i >> 8) << 11) | 72
        a1 = (((i >> 2) & 3) << 14) | (((i >> 5) & 3) << 12)
        display = ((i >> 7) & 1) << 6
        oam = bytearray()
        for j, x in enumerate(positions):
            a2 = (1022 - j * 3) | ((j & 3) << 10) | (((j * 5) & 15) << 12)
            oam.extend(struct.pack("<4H", a0, a1 | x, a2, 0))
        oam.extend(disabled * (128 - len(positions)))
        cpu.mem_write(SRC, bytes(oam))
        for window in (0, 1):
            result = compare("gba_objects", [DST, 0x9000, display, 0, 79, window], 960,
                             (i, window) in ((12, 0), (508, 1)))
            if window == i >> 8:
                assert result[:960] != struct.pack(">I", 0x80000000) * 240
        assert cpu.mem_read(SRC, 1024) == oam
    for i in range(512):
        y = rng.randrange(160)
        layer = (0x1000, 0x9000, 0x9000, 0x9000)[i % 4] if i else 0
        display = (i % 6) | ((i << 3) & 0x60)
        mosaic = rng.randrange(65536)
        oam = bytearray()
        for j in range(128):
            a0, a1, a2 = (rng.randrange(65536) for _ in range(3))
            if i < 384:
                a0 = (a0 & 0xff00) | ((y - rng.randrange(8)) & 255)
                x = rng.choice([0, 1, 239, 240, 256, 448, 510, 511, rng.randrange(512)])
                a1 = (a1 & 0xfe00) | x
                if i < 256:
                    a0 = (a0 & 0xf0ff) | ((i % 4) << 8) | (((i >> 2) % 3) << 10)
                if i < 128:
                    a2 |= 0x200
                    a0 = (a0 & ~0x2000) | ((i << 9) & 0x2000)
            matrix = (256, 0, 0, 256)[j % 4] if i < 128 else rng.randrange(-512, 513)
            if i >= 384:
                matrix = rng.randrange(-32768, 32768)
            oam.extend(struct.pack("<3Hh", a0, a1, a2, matrix))
        cpu.mem_write(SRC, bytes(oam))
        for window in (0, 1):
            try:
                measure = i in ((83, 239, 301) if window else (91, 207, 300))
                result = compare("gba_objects", [DST, layer, display, mosaic, y, window], 960, measure)
                if i == (83 if window else 91):
                    assert result[:960] != struct.pack(">I", 0x80000000) * 240
            except AssertionError as error:
                raise AssertionError((i, window, error.args)) from error
        assert cpu.mem_read(SRC, 1024) == oam
    assert cpu.mem_read(TILES, len(video)) == video and cpu.mem_read(PALETTE, 1024) == palette
    # The leftmost seven hardware X coordinates straddle the edge.
    # Verify both delayed palette pipelines and both clock speeds.
    cpu.mem_write(0x410000, bytes(range(128)))
    cpu.mem_write(0x420000, bytes(range(128, 256)))
    for speed in (0, 1):
        for x in range(-7, 2):
            for flags in (0, 16):
                ticks = bytes(range(20))
                cpu.mem_write(DST, ticks)
                tick_x = x + 8 if x < 0 else x
                expected = x + 11 + ticks[tick_x] * (2 if speed else 4)
                selected = compare("gb_sprite", [x, flags, speed], 2, dest=0x330000)
                assert selected[flags >> 4] == expected + (128 if flags else 0)
    cpu.mem_write(0x410000, rng.randbytes(300))
    cpu.mem_write(0x420000, rng.randbytes(300))
    cpu.mem_write(0x510000, bytes(rng.randrange(4) for _ in range(360)))
    cpu.mem_write(0x708000, rng.randbytes(0x4000))
    cpu.mem_write(PALETTE, rng.randbytes(65536))
    cpu.mem_write(MAP, rng.randbytes(256))
    for i in range(512):
        lcdc = (i & 7) | 0x80
        if i % 29 == 0:
            lcdc &= 127
        y = rng.randrange(144)
        layer = 0 if i % 31 == 0 else 0x1000
        mode = (i >> 3) & 31
        latch = bytearray(rng.randbytes(160))
        for j in range(i % 21):
            latch[4*j] = y + 16 - rng.randrange(8)
            latch[4*j+1] = rng.choice((1, 7, 8, 150, 166, 167, rng.randrange(1, 168)))
        cpu.mem_write(SRC, bytes(latch))
        args = [lcdc, y, mode, layer]
        ticks = compare("gb_objects", [0, *args], 300, i == 19)
        assert max(ticks) <= 50 and list(ticks) == sorted(ticks)
        tags = [rng.choice((0, 1, 2, 3, 0x100, 0x101, 0x300, 0x303)) for _ in range(160)]
        cpu.mem_write(0x320000, struct.pack(">160H", *tags))
        compare("gb_objects", [1, *args], 320, i in (19, 39), dest=0x310000)
        assert cpu.mem_read(SRC, 160) == latch
    print("PASS GB/GBA map, clear, 4096 button states, windows, blanking, lines, 1024 tiles, 1024 text backgrounds, 2048 OBJ lines, mosaic edge, clipped GB palettes, 512 GB sprite lines and timings, guards and ABI")


if __name__ == "__main__":
    main()
