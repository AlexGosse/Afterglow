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
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_PC, UC_PPC_REG_LR


ROOT = Path(__file__).resolve().parents[2]
ZIG = os.environ.get("ZIG", "zig")
CODE, END, SRC, DST, STACK = 0x100000, 0x1FF000, 0x200040, 0x300040, 0x4FF000
GUARD = b"\xa5" * 32
FORMATS = ("RGBA", "RGBA8", "RGB565")


def build(folder):
    patch = (ROOT / "nintendont/games-ppc.patch").read_text()
    body, assembly = patch.split("diff --git a/source/gui/ag_texture.S")
    body = "\n".join(line[1:] for line in body.splitlines() if line.startswith((" ", "+")))
    mipmap = body[body.index("void STexture::_resizeD2x2"):]
    body = body[body.index("#if defined(__powerpc__)"):body.index("static inline u16 rgb8ToRGB565")]
    code = "typedef unsigned char u8; typedef unsigned short u16; typedef unsigned int u32;\n"
    code += body
    code += mipmap.replace("void STexture::_resizeD2x2", 'extern "C" void PREFMipmap') + "\n"
    for fmt in FORMATS:
        code += f'extern "C" void PREF{fmt}(u8 *d,const u8 *s,u32 w,u32 h) {{ _convertTo{fmt}(d,s,w,h); }}\n'
    for name, diff in zip(("gx.S", "mipmap.S"), assembly.split("diff --git"), strict=True):
        (folder / name).write_text("\n".join(line[1:] for line in diff.splitlines()
                                            if line.startswith("+") and not line.startswith("+++")) + "\n")
    for name in ("old", "new"):
        (folder / f"{name}.cpp").write_text(code.replace("PREF", name))
    for source in ("old.cpp", "new.cpp", "gx.S", "mipmap.S"):
        subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi", "-O2", "-DHW_RVL",
                        *(["-DAFTERGLOW_PORTABLE"] if source == "old.cpp" else []),
                        "-c", source, "-o", source + ".o"], check=True, cwd=folder)
    subprocess.run([ZIG, "ld.lld", "-m", "elf32ppc", "-Ttext=0x100000", "-e", "newRGBA",
                    "old.cpp.o", "new.cpp.o", "gx.S.o", "mipmap.S.o", "-o", "games.elf"], check=True, cwd=folder)
    cpu = Uc(UC_ARCH_PPC, UC_MODE_BIG_ENDIAN | UC_MODE_PPC32)
    cpu.mem_map(CODE, 0x400000)
    with (folder / "games.elf").open("rb") as stream:
        elf = ELFFile(stream)
        for section in elf.iter_sections():
            if section["sh_flags"] & 2 and section.data_size:
                assert section["sh_addr"] + section.data_size < END
                cpu.mem_write(section["sh_addr"], section.data())
        symbols = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
    return cpu, symbols


def check(state, fmt, width, height, pixels, offset=0, measure=False):
    cpu, symbols = state
    size = ((width + 3) // 4) * ((height + 3) // 4) * (32 if fmt == "RGB565" else 64)
    if fmt == "Mipmap":
        size = (width // 2) * (height // 2) * 4
    preserved = {i: 0xA5000000 + i for i in (2, *range(13, 32))}
    preserved[1] = STACK

    def run(name):
        cpu.mem_write(SRC + offset - 32, GUARD + pixels + GUARD)
        cpu.mem_write(DST + offset - 32, GUARD + b"\x5a" * size + GUARD)
        cpu.reg_write(UC_PPC_REG_LR, END)
        args = {3: DST + offset, 4: SRC + offset, 5: width, 6: height}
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
        assert all(cpu.reg_read(UC_PPC_REG_0 + i) == v for i, v in preserved.items())
        assert cpu.mem_read(SRC + offset - 32, len(pixels) + 64) == GUARD + pixels + GUARD
        assert cpu.mem_read(DST + offset - 32, 32) == GUARD
        assert cpu.mem_read(DST + offset + size, 32) == GUARD
        return bytes(cpu.mem_read(DST + offset, size)), total

    original, before = run("old")
    optimized, after = run("new")
    assert original == optimized, (fmt, width, height, offset)
    if measure:
        assert 0 < after < before
        print(f"GX {fmt} {width}x{height} PPC instructions: C++ {before} -> assembly {after}")
    return optimized


def main():
    rng = random.Random(37)
    with tempfile.TemporaryDirectory() as tmp:
        state = build(Path(tmp))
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
    print("PASS GX conversions, mipmaps, round trips, fallback, bounds and nonvolatile GPRs")


if __name__ == "__main__":
    main()
