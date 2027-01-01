"""Compare VBA's portable affine sampling and scanline composition code with Broadway.

Uses Zig, Unicorn and pyelftools. Each case starts with identical synthetic
video RAM, palette RAM, display registers and previous affine coordinates.
"""
import os
from pathlib import Path
import random
import struct
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32, UC_HOOK_BLOCK
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_PC, UC_PPC_REG_LR, UC_PPC_REG_CR

GBA = Path(__file__).resolve().parents[2] / "nintendont/cores/gba"
ZIG = os.environ.get("ZIG", "zig")
CODE, STOP, DST, REGS, RAM, PALETTE, POS, STACK = [n << 20 for n in range(1, 9)]
GUARD = b"\xa5" * 32
ROUTINES = ("gfxDrawRotScreen", "gfxDrawRotScreen16Bit",
            "gfxDrawRotScreen256", "gfxDrawRotScreen16Bit160")


def build(folder):
    source = GBA / "vba/gba"
    gfx = (source / "GBAGfx.cpp").read_text()
    start = gfx.index("#ifdef AG_VBA_PPC\n// Share one register layout")
    code = '''
#include "vba/gba/GBAGfx.h"
#include "broadway.h"
namespace PREF {
#define vram ((u8*)0x500000)
#define paletteRAM ((u8*)0x600000)
#define VCOUNT (((u16*)0x400000)[9])
#define MOSAIC (((u16*)0x400000)[10])
#define DISPCNT (((u16*)0x400000)[11])
''' + gfx[start:gfx.index("#ifdef AG_VBA_PPC\nvoid gfxDrawSprites", start)]
    for mode, name in enumerate(ROUTINES, 2):
        code += f'extern "C" void PREF_rot{mode}(u32 *dst,u16 *r,int *pos,int changed) {{\n'
        code += f"  PREF::{name}(r[0],r[1],r[2],r[3],r[4],r[5],r[6],r[7],r[8],pos[0],pos[1],changed,dst);\n}}\n"
    code += gfx[gfx.index("int coeff[32]"):gfx.index("u32 line0[240]")]
    # Compile the complete production entry points as well as the isolated
    # differential wrappers. Only the gzFile typedef is needed from zlib.
    (folder / "zlib.h").write_text("typedef void *gzFile;\n")
    for mode in range(6):
        subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi", "-DHW_RVL", "-DVBAGX",
                        "-D__ppc__", "-I", str(GBA), "-I", str(GBA / "vba"), "-I", str(folder),
                        "-c", str(source / f"Mode{mode}.cpp"), "-o", f"mode{mode}.o"], cwd=folder, check=True)
        mix = (source / f"Mode{mode}.cpp").read_text()
        for suffix, marker in (("mix", "RenderLine_Impl()"), ("fx", "RenderLineNoWindow_Impl()"),
                               ("win", "RenderLineAll_Impl()")):
            start = mix.index("#ifdef AG_VBA_PPC", mix.index(marker))
            end = mix.index("#endif", start) + len("#endif") + 1
            code += f'extern "C" void PREF_{suffix}{mode}(u32 *lineMix,u32 *line2,u32 *lineOBJ,u32 background,\n'
            code += '    int BLDMOD,int COLEV,int COLY,u16 *state) {\n  u32 backdrop=background; int EFFECT=(BLDMOD>>6)&3;\n'
            if mode < 3:
                code += "    u32 *line0=line2+240, *line1=line2+480, *line3=line2+720;\n"
            if mode == 0 and suffix == "mix":
                code += "    u32 layerEnable=0xf00;\n"
                code += "    u32 BG0CNT=state[0], BG1CNT=state[1], BG2CNT=state[2], BG3CNT=state[3];\n"
            if suffix == "win":
                code += """
    const bool *gfxInWin0=(bool*)(state+4), *gfxInWin1=gfxInWin0+240;
    u32 *lineOBJWin=(u32*)(gfxInWin1+240);
    bool inWindow0=state[0], inWindow1=state[1];
    u16 WININ=state[2], WINOUT=state[3];
    u8 inWin0Mask=WININ & 255, inWin1Mask=WININ >> 8, outMask=WINOUT & 255;
"""
            code += mix[start:end] + "}\n"
    code += "}\n"
    for variant in ("ref", "ppc", "affine", "tiles"):
        path = GBA / (variant + ".S")
        if variant in ("ref", "ppc"):
            path = folder / (variant + ".cpp")
            path.write_text(code.replace("PREF", variant))
        subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi", "-O3", "-DHW_RVL",
                        "-I", str(GBA), "-fno-strict-aliasing",
                        *(["-DAFTERGLOW_PORTABLE"] if variant == "ref" else []),
                        "-c", str(path), "-o", variant + ".o"], cwd=folder, check=True)
    subprocess.run([ZIG, "ld.lld", "-m", "elf32ppc", "-Ttext=0x100000", "-e", "ppc_rot2",
                    "ppc.o", "ref.o", "affine.o", "tiles.o", "-o", "test.elf"], cwd=folder, check=True)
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

    def compare(name, args, initial=b"\x00" * 8, measure=False):
        results, counts = [], []
        for variant in ("ref_", "ppc_"):
            cpu.mem_write(DST - 32, GUARD + b"\x6a" * 960 + GUARD)
            cpu.mem_write(POS - 32, GUARD + initial + GUARD)
            for i, value in {**preserved, **dict(enumerate(args, 3))}.items():
                cpu.reg_write(UC_PPC_REG_0 + i, value)
            cpu.reg_write(UC_PPC_REG_LR, STOP)
            cpu.reg_write(UC_PPC_REG_CR, 0x005ab000)
            total = 0

            def block(_cpu, _address, length, _user):
                nonlocal total
                total += length // 4

            if measure:
                hook = cpu.hook_add(UC_HOOK_BLOCK, block)
                cpu.ctl_flush_tb()
            cpu.emu_start(symbols[variant + name], STOP, count=50000)
            if measure:
                cpu.hook_del(hook)
                cpu.ctl_flush_tb()
                counts.append(total)
            assert cpu.reg_read(UC_PPC_REG_PC) == STOP
            assert cpu.reg_read(UC_PPC_REG_CR) & 0xfff000 == 0x5ab000
            assert all(cpu.reg_read(UC_PPC_REG_0 + i) == v for i, v in preserved.items())
            for ptr, length in ((DST, 960), (POS, 8)):
                assert cpu.mem_read(ptr - 32, 32) == cpu.mem_read(ptr + length, 32) == GUARD
            results.append(cpu.mem_read(POS, 8) + cpu.mem_read(DST, 960))
        if results[0] != results[1]:
            first = next(i for i, (a, b) in enumerate(zip(*results)) if a != b)
            raise AssertionError((name, args, cpu.mem_read(REGS, 24).hex(), initial.hex(),
                                  first, [v[first:first+8].hex() for v in results]))
        if measure:
            assert min(counts) > 0
            print(f"{name}: PPC instructions C++ {counts[0]} -> asm {counts[1]}")

    image = rng.randbytes(0x18000)
    palette = rng.randbytes(512)
    cpu.mem_write(RAM, image)
    cpu.mem_write(PALETTE, palette)
    for mode in range(2, 6):
        for i in range(256):
            control = rng.randrange(65536)
            changed = i % 4
            x, y = (rng.randrange(-16, 240) * 256 for _ in range(2))
            delta = [rng.randint(-512, 512) for _ in range(4)]
            vcount, mosaic, page = rng.randrange(160), rng.randrange(256), (i & 1) * 16
            if i == 0:
                x, y, delta, control, vcount = 0, 2560, [256, 0, 0, 256], 0x4000, 0
            elif i < 17:
                control |= 0x40
                mosaic = (i - 1) * 17
                x, y, delta = 0, 25600, [154, 0, 0, 256]
            elif i > 220:
                delta = [rng.randint(-32768, 32767) for _ in range(4)]
                x, y = rng.randrange(1 << 28), rng.randrange(1 << 28)
            registers = [control, x, x >> 16, y, y >> 16, *delta, vcount, mosaic, page]
            cpu.mem_write(REGS, struct.pack(">12H", *(r & 65535 for r in registers)))
            compare(f"rot{mode}", [DST, REGS, POS, changed],
                    struct.pack(">ii", 128 * 256, 64 * 256), i == 0)
    assert cpu.mem_read(RAM, len(image)) == image and cpu.mem_read(PALETTE, 512) == palette
    for mode in range(6):
        for i in range(256):
            def layer(sprite):
                priority = rng.choice([0, 2, 4, 6, 128]) if sprite else rng.choice([1, 3, 5, 7, 128])
                return priority << 24 | rng.randrange(0x20000 if sprite else 0x10000)

            # A background has one priority for the whole line, as its control register says.
            bg = b"".join(struct.pack(">240I", *(pixel if pixel >> 31 else pixel & 0xffffff | priority << 24
                                                 for pixel in (layer(False) for _ in range(240))))
                          for priority in (rng.choice([1, 3, 5, 7]) for _ in range(4 if mode < 3 else 1)))
            objects = struct.pack(">240I", *(layer(True) for _ in range(240)))
            cpu.mem_write(RAM, bg)
            cpu.mem_write(PALETTE, objects)
            # Exhaust bitmap target masks. Vary all six targets in tiled modes.
            control = (i % 4) << 6
            for bit, flag in enumerate((4, 16, 32, 0x400, 0x1000, 0x2000), 2):
                if i & (1 << bit):
                    control |= flag
            if mode < 3:
                control = rng.randrange(0x4000) & 0x3f3f | ((i % 4) << 6)
                # A line without effects goes to the mixer that sorts by the registers, tested below.
                if mode == 0 and not control:
                    control = 1
                if i == 253:
                    control = 0x3f7f
            alpha = rng.randrange(65536)
            windows = (struct.pack(">4H", (i >> 3) & 1, (i >> 2) & 1, rng.randrange(65536), rng.randrange(65536))
                       + bytes(rng.randrange(2) for _ in range(480)) + rng.randbytes(960))
            cpu.mem_write(REGS, windows)
            args = [DST, RAM, PALETTE, 0x30001234, control, alpha, rng.randrange(32), REGS]
            compare(f"mix{mode}", args, measure=i == 253)
            compare(f"fx{mode}", args, measure=i == 253)
            compare(f"win{mode}", args, measure=i == 253)
            assert cpu.mem_read(REGS, len(windows)) == windows
            assert cpu.mem_read(RAM, len(bg)) == bg and cpu.mem_read(PALETTE, 960) == objects
    for i in range(256):
        # All four priority fields, including every tie ordering, under
        # the fixed per-line priority invariant of the Mode 0 tile reader.
        priorities = [(i >> (2*n)) & 3 for n in range(4)]
        cpu.mem_write(REGS, struct.pack(">4H", *priorities))
        raw = []
        for n in (2,0,1,3):
            priority = (1 + priorities[n]*2) << 24
            raw.extend(priority | (n<<8) | x if x & (1<<n) else 0x80000000 for x in range(240))
        cpu.mem_write(RAM, struct.pack(">960I", *raw))
        cpu.mem_write(PALETTE, struct.pack(">240I", *(layer(True) for _ in range(240))))
        compare("mix0", [DST, RAM, PALETTE, 0x30001234, 0, 0, 0, REGS], measure=i==228)
        # Exercise ties, all-transparent columns and the backdrop as either
        # target. Include a semi-transparent sprite in half the columns.
        objs = [(0x80000000 if x % 4 == 0 else (x & 6) << 24 | (x & 1) << 16 | x)
                for x in range(240)]
        cpu.mem_write(PALETTE, struct.pack(">240I", *objs))
        control = 0x40 | (i & 63) | (((i*13+i//64) & 63) << 8)
        # Exercise every visibility/effect mask under all four WIN0/WIN1
        # activation combinations. WIN0 must win over WIN1 and OBJ.
        masks = [(i + offset) & 63 for offset in (0, 27, 8, 43)]
        windows = struct.pack(">4H", (i>>6)&1, i>>7, masks[0] | masks[1]<<8, masks[2] | masks[3]<<8)
        windows += bytes((x>>3)&1 for x in range(240))
        windows += bytes((x>>4)&1 for x in range(240))
        windows += struct.pack(">240I", *(0x80000000 if x&32 else 0 for x in range(240)))
        cpu.mem_write(REGS, windows)
        for mode in (0,1,2):
            compare(f"fx{mode}", [DST, RAM, PALETTE, 0x30001234, control, (i*0x101)&65535, 0, REGS])
            compare(f"win{mode}", [DST, RAM, PALETTE, 0x30001234, control, (i*0x101)&65535, 0, REGS])
    print("PASS 1024 affine lines, 6400 mixed lines, coordinates, guards and ABI")


if __name__ == "__main__":
    main()
