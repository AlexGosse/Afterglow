"""Exercise WiiFlow's patched GX conversions in a standalone PPC binary.

Requires Zig (override with ZIG), Unicorn and pyelftools. Instruction counts
compare the same C++ entry points with and without AFTERGLOW_PORTABLE.
"""
import os
from pathlib import Path
import random
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32, UC_HOOK_BLOCK
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_CR, UC_PPC_REG_PC, UC_PPC_REG_LR, UC_PPC_REG_MSR


ROOT = Path(__file__).resolve().parents[2]
ZIG = os.environ.get("ZIG", "zig")
CODE, END, SRC, DST, STACK = 0x100000, 0x1FF000, 0x200040, 0x800040, 0x9FF000
GUARD = b"\xa5" * 32
FORMATS = ("RGBA", "RGBA8", "RGB565")
ASSEMBLY = ("gx.S", "mipmap.S", "cmpr.S", "gui_pixels.S", "resize.S", "cover_thumb.S", "spinner.S")


def build(folder):
    patch = (ROOT / "nintendont/games-ppc.patch").read_text()
    body, assembly = patch.split("diff --git a/source/gui/ag_texture.S")
    texture, font = body.split("--- a/source/gui/FreeTypeGX.cpp")
    font, menu = font.split("--- a/source/menu/menu_homescreen.cpp")
    menu, spinner = menu.split("--- a/source/menu/home.cpp")

    def patched(diff):
        return "\n".join(line[1:] for line in diff.splitlines() if line.startswith((" ", "+")))

    _, conversions, filters = texture.split("\n@@ ")
    body = patched(conversions)
    alpha, mipmap = patched(filters).split("// For powers of two")
    glyph = patched(font)
    cover = patched(menu)
    mipmap = mipmap[mipmap.index("void STexture::_resizeD2x2"):]
    body = body[body.index("#if defined(__powerpc__)"):] + "\n" + alpha[alpha.index("#ifdef AG_TEXTURE_PPC"):]
    code = "typedef unsigned char u8; typedef unsigned short u16; typedef unsigned int u32;\n"
    code += "#define abs __builtin_abs\n#define memcpy __builtin_memcpy\n"
    code += """
enum { GX_TF_RGBA8 = 6 };
struct TexData { u8 *data; u32 width, height, dataSize, format; };
static void DCFlushRange(u8 *, u32) {}
typedef u8 uint8_t;
typedef u32 uint32_t;
struct FT_Bitmap { u8 *buffer; u32 width, rows; };
"""
    body = body.replace("void STexture::_resize(", "static void resize(")
    code += body.replace("void STexture::_reduceAlpha", "static void reduceAlpha") + "\n"
    code += mipmap.replace("void STexture::_resizeD2x2", 'extern "C" void PREFMipmap') + "\n"
    # Keep FreeType, allocation and cache maintenance outside the pixel test.
    code += glyph[glyph.index("#if defined(__powerpc__)"):glyph.index("void FreeTypeGX::loadGlyphData")]
    code += 'extern "C" void PREFGlyph(u8 *glyphData, u8 *s, u32 w, u32 h) {\n'
    code += "FT_Bitmap data = {s,w,h}, *bmp = &data;\n"
    code += glyph[glyph.index("    uint8_t *src"):glyph.index("    DCFlushRange")] + "}\n"
    # Run just the decoded cover filter, with the same crop and output geometry.
    code += cover[cover.index("#if defined(__powerpc__)"):cover.index("/* small RGB565")]
    code += """
namespace Home { const u32 THUMB_W = 112, THUMB_H = 156; }
static inline u32 max(u32 a, u32 b) { return a > b ? a : b; }
extern "C" void PREFCover(u8 *thumb, const u8 *raw, u32 w, u32 h, u32 fullCover) {
    struct { u32 imgWidth, imgHeight; } p = {w,h};
"""
    code += cover[cover.index("#ifdef AG_COVER_PPC"):cover.index("\tif(ctx != NULL)")]
    code += """
extern "C" void PREFResize(u8 *d, const u8 *s, u32 w, u32 h, u32 sw, u32 sh) {
    resize(d,w,h,s,sw,sh);
}
extern "C" void PREFAlpha(u8 *d, const u8 *, u32 w, u32 h) {
    TexData tex = {d,w,h,w*h*4,GX_TF_RGBA8};
    reduceAlpha(tex, true);
}
extern "C" void PREFEndpoints(u8 *d, const u8 *s, u32, u32) {
    getBaseColors(d, d + 4, s);
}
extern "C" void PREFIndices(u8 *d, const u8 *s, u32, u32) {
    *(u32 *)d = colorIndices(s, s + 4, s + 8);
}
"""
    plot = patched(spinner)
    code += "typedef signed char s8;\n"
    code += plot[plot.index("#if defined(__powerpc__)"):plot.index("static void spin(")].replace(
        "static void plot(u8 *fb, int step)",
        'extern "C" void PREFSpinner(u8 *fb, const u8 *, int step, int wide)'
    ).replace("tvWide()", "wide")
    for fmt in (*FORMATS, "CMPR"):
        code += f'extern "C" void PREF{fmt}(u8 *d,const u8 *s,u32 w,u32 h) {{ _convertTo{fmt}(d,s,w,h); }}\n'
    for name, diff in zip(ASSEMBLY, assembly.split("diff --git"), strict=True):
        (folder / name).write_text("\n".join(line[1:] for line in diff.splitlines()
                                            if line.startswith("+") and not line.startswith("+++")) + "\n")
    for name in ("old", "new"):
        (folder / f"{name}.cpp").write_text(code.replace("PREF", name))
    for source in ("old.cpp", "new.cpp", *ASSEMBLY):
        subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi", "-O2", "-DHW_RVL",
                        *(["-DAFTERGLOW_PORTABLE"] if source == "old.cpp" else []),
                        "-c", source, "-o", source + ".o"], check=True, cwd=folder)
    subprocess.run([ZIG, "ld.lld", "-m", "elf32ppc", "-Ttext=0x100000", "-e", "newRGBA",
                    "old.cpp.o", "new.cpp.o", *(s + ".o" for s in ASSEMBLY), "-o", "games.elf"], check=True, cwd=folder)
    cpu = Uc(UC_ARCH_PPC, UC_MODE_BIG_ENDIAN | UC_MODE_PPC32)
    cpu.reg_write(UC_PPC_REG_MSR, cpu.reg_read(UC_PPC_REG_MSR) | 0x2000)
    cpu.mem_map(CODE, 0x900000)
    with (folder / "games.elf").open("rb") as stream:
        elf = ELFFile(stream)
        for section in elf.iter_sections():
            if section["sh_flags"] & 2 and section.data_size:
                assert section["sh_addr"] + section.data_size < END
                cpu.mem_write(section["sh_addr"], section.data())
        symbols = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
    return cpu, symbols


def check(state, fmt, width, height, pixels, offset=0, measure=False, source=None, full=False):
    cpu, symbols = state
    size = ((width + 3) // 4) * ((height + 3) // 4) * (32 if fmt == "RGB565" else 64)
    if fmt == "Mipmap":
        size = (width // 2) * (height // 2) * 4
    elif fmt == "CMPR":
        size = width * height // 2
    elif fmt in ("Endpoints", "Indices"):
        size = 8 if fmt == "Endpoints" else 4
    elif fmt == "Glyph":
        size = max(1, (width + 7) // 8) * max(1, (height + 7) // 8) * 32
    elif fmt == "Resize":
        size = width * height * 4
    elif fmt == "Cover":
        size = 112 * 156 * 2
    elif fmt == "Spinner":
        size = 640 * 480 * 2
    preserved = {i: 0xA5000000 + i for i in (2, *range(13, 32))}
    preserved[1] = STACK

    def run(name):
        cpu.mem_write(SRC + offset - 32, GUARD + pixels + GUARD)
        initial = bytes(size) if fmt == "Glyph" else b"\x5a" * size
        if fmt == "Alpha":
            initial = pixels
            assert len(initial) == size
        cpu.mem_write(DST + offset - 32, GUARD + initial + GUARD)
        cpu.reg_write(UC_PPC_REG_LR, END)
        cpu.reg_write(UC_PPC_REG_CR, 0x00A5C000)
        args = {3: DST + offset, 4: SRC + offset, 5: width, 6: height}
        if source:
            args[7], args[8] = source
        if fmt == "Cover":
            args[7] = int(full)
        for i, value in {**preserved, **args}.items():
            cpu.reg_write(UC_PPC_REG_0 + i, value)
        total = 0

        def block(_cpu, _address, length, _user):
            nonlocal total
            total += length // 4

        if measure:
            hook = cpu.hook_add(UC_HOOK_BLOCK, block)
            cpu.ctl_flush_tb()
        cpu.emu_start(symbols[name + fmt], END, timeout=5000000)
        if measure:
            cpu.hook_del(hook)
            cpu.ctl_flush_tb()
        assert cpu.reg_read(UC_PPC_REG_PC) == END
        assert cpu.reg_read(UC_PPC_REG_CR) & 0x00FFF000 == 0x00A5C000
        assert all(cpu.reg_read(UC_PPC_REG_0 + i) == v for i, v in preserved.items())
        assert cpu.mem_read(SRC + offset - 32, len(pixels) + 64) == GUARD + pixels + GUARD
        assert cpu.mem_read(DST + offset - 32, 32) == GUARD
        assert cpu.mem_read(DST + offset + size, 32) == GUARD
        return bytes(cpu.mem_read(DST + offset, size)), total

    original, before = run("old")
    optimized, after = run("new")
    assert original == optimized, (fmt, width, height, offset, source)
    if measure:
        assert 0 < after < before
        label = ("16:9" if height else "4:3") if fmt == "Spinner" else f"{width}x{height}"
        print(f"GX {fmt} {label} PPC instructions: C++ {before} -> assembly {after}")
    return optimized


def main():
    rng = random.Random(37)
    with tempfile.TemporaryDirectory() as tmp:
        state = build(Path(tmp))
        for wide in (0, 1):
            for step in range(8):
                check(state, "Spinner", step, wide, b"", measure=step == 0)
        covers = random.Random(41)
        for w, h, full in ((32, 32, True), (112, 156, False), (160, 224, False),
                           (513, 339, True), (1024, 680, True), (1200, 1200, False)):
            check(state, "Cover", w, h, covers.randbytes(w * h * 4), full=full,
                  measure=w in (160, 1024))
        assert check(state, "Cover", 1200, 1200, b"\xff" * (1200 * 1200 * 4)) == b"\xff" * (112 * 156 * 2)
        resize = random.Random(40)
        # Identity, extrapolated borders, fractional weights, both clamps and fallback.
        for sw, sh, w, h in ((2, 2, 2, 2), (2, 2, 4, 4), (3, 5, 8, 8),
                             (15, 12, 8, 16), (23, 31, 16, 16), (16, 16, 16, 16),
                             (11, 15, 9, 17), (2, 5, 8, 16), (159, 17, 256, 16),
                             (160, 224, 128, 256), (160, 224, 256, 256)):
            result = check(state, "Resize", w, h, resize.randbytes(sw * sh * 4), sw % 4,
                           measure=sw == 160 and w == 256, source=(sw, sh))
            assert result[3::4] == b"\xff" * (w * h)
        # 2:1 downsampling lands at half-pixel coordinates. Check a dark
        # half-step, the brightest half-step and the full-scale result.
        row = bytes.fromhex("00feff00 01ffffff") * 4
        result = check(state, "Resize", 4, 4, row * 8, source=(8, 8))
        assert result == bytes.fromhex("01ffffff") * 16
        gui = random.Random(39)
        for w, h, off in ((0, 4, 0), (8, 0, 0), (4, 4, 0), (8, 8, 1), (4, 3, 0),
                          (6, 4, 0), (12, 16, 0), (112, 156, 0)):
            data = gui.randbytes(((w + 3) // 4) * ((h + 3) // 4) * 64)
            output = check(state, "Alpha", w, h, data, off, measure=w == 112)
            if w % 4 == 0 and h % 4 == 0:
                assert output == bytes(v >> 1 if i % 64 < 32 and not i % 2 else v
                                       for i, v in enumerate(data))
        for w, h in [(0, 8), (8, 0), (8, 8), (24, 32), (19, 23), (1, 1),
                     *((16 + i, 17 - i) for i in range(8))]:
            check(state, "Glyph", w, h, gui.randbytes(w * h), w % 4,
                  measure=(w, h) in ((24, 32), (19, 23)))
        # Flat, alpha-only, duplicate colors, ties, and independent palettes.
        cmpr = random.Random(38)
        samples = [bytes(64), bytes([255]) * 64,
                   b"".join(bytes([32, 64, 96, a]) for a in range(16)),
                   bytes.fromhex("ff000000 00ff0001 0000ff02 ffffff03") * 4,
                   bytes.fromhex("00000000 ffffffff 55555555 aaaaaaaa") * 4]
        samples += [cmpr.randbytes(64) for _ in range(32)]
        for i, block in enumerate(samples):
            pair = check(state, "Endpoints", 4, 4, block, measure=i == 5)
            check(state, "Indices", 4, 4, pair + block, measure=i == 5)
            check(state, "Indices", 4, 4, cmpr.randbytes(8) + block)
        for w, h in ((8, 8), (16, 24), (64, 64)):
            check(state, "CMPR", w, h, cmpr.randbytes(w * h * 4), measure=w == 64)
        # Exercise carry across byte boundaries and all low-bit rounding cases.
        blocks = [bytes([v, 255 - v, 255, 0]) * 3 + bytes([255, 0, v, v]) for v in range(256)]
        result = check(state, "Mipmap", 2, 512, b"".join(blocks))
        assert result == bytes(sum(block[c::4]) // 4 for block in blocks for c in range(4))
        for w, h, offset in ((0, 2, 0), (2, 0, 0), (1, 8, 0), (8, 1, 0), (7, 6, 0),
                             (4, 5, 0), (8, 8, 1), (8, 8, 2), (2, 32, 0), (32, 2, 0),
                             (6, 10, 0), (256, 256, 0)):
            check(state, "Mipmap", w, h, rng.randbytes(w * h * 4), offset, measure=w == 256)
        for w, h in ((4, 4), (8, 12), (12, 8), (112, 156), (160, 224), (640, 360)):
            data = rng.randbytes(w * h * 4)
            tiled = check(state, "RGBA8", w, h, data, measure=w == 112)
            assert check(state, "RGBA", w, h, tiled, measure=w == 112) == data
            check(state, "RGB565", w, h, data, measure=w == 112)
        for fmt in FORMATS:
            for w, h, offset in ((0, 4, 0), (4, 0, 0), (2, 2, 0), (4, 2, 0), (8, 8, 2)):
                check(state, fmt, w, h, rng.randbytes(256), offset)
    print("PASS GX conversions, resize, alpha, glyphs, CMPR, mipmaps, round trips, fallback, bounds and nonvolatile GPRs/CR")


if __name__ == "__main__":
    main()
