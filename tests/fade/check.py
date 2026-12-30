"""Differential Wii launch fade test. Run with Python 3, unicorn, pyelftools and Zig cc."""
import argparse
from pathlib import Path
from random import Random
import subprocess
from tempfile import TemporaryDirectory

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_HOOK_BLOCK, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_PC, UC_PPC_REG_LR

PATCH = Path(__file__).resolve().parents[2] / "nintendont/launch-video.patch"
CODE, SRC, DST, STACK = 0x100000, 0x200020, 0x300020, 0x40ff00
STOP = CODE + 0xf000
GUARD = b"\xa5" * 32


def compile_pixel_routine(zig, folder, source, name):
    path = folder / name
    path.write_text(source, encoding="ascii")
    obj = path.with_suffix(".o")
    subprocess.run([zig, "cc", "-target", "powerpc-freestanding", "-DGEKKO",
                    "-O2", "-c", str(path), "-o", str(obj)], check=True)
    with obj.open("rb") as f:
        elf = ELFFile(f)
        symbol, = elf.get_section_by_name(".symtab").get_symbol_by_name("agFadePixels")
        section = elf.get_section(symbol["st_shndx"])
        assert not elf.little_endian and symbol["st_size"] > 0
        return section.data(), CODE + symbol["st_value"]


def run(kernel, src, k, report=None):
    code, entry = kernel
    cpu = Uc(UC_ARCH_PPC, UC_MODE_PPC32 | UC_MODE_BIG_ENDIAN)
    cpu.mem_map(CODE, 0x310000)
    cpu.mem_write(CODE, code)
    cpu.mem_write(SRC - 32, GUARD + src + GUARD)
    cpu.mem_write(DST - 32, GUARD + b"\x5a" * len(src) + GUARD)
    cpu.reg_write(UC_PPC_REG_LR, STOP)
    cpu.reg_write(UC_PPC_REG_0 + 1, STACK)
    args = (DST, SRC, len(src) // 32, k, (8 - k) * 0x00100010, (8 - k) * 0x00800080)
    for i, value in enumerate(args, 3):
        cpu.reg_write(UC_PPC_REG_0 + i, value)
    for i in range(13, 32):
        cpu.reg_write(UC_PPC_REG_0 + i, 1000 + i)
    if report:
        # Each PowerPC instruction is four bytes. This is not a cycle count.
        blocks = []
        cpu.hook_add(UC_HOOK_BLOCK, lambda cpu, addr, size, data: blocks.append(size // 4))
    cpu.emu_start(entry, STOP, count=1000 + len(src) * 16)
    if report:
        print(f"{report} for 480 lines used {sum(blocks):,} PPC instructions and {len(code)} code bytes.")
    assert cpu.reg_read(UC_PPC_REG_PC) == STOP
    assert cpu.reg_read(UC_PPC_REG_0 + 1) == STACK
    for i in range(13, 32):
        assert cpu.reg_read(UC_PPC_REG_0 + i) == 1000 + i
    assert cpu.mem_read(SRC - 32, len(src) + 64) == GUARD + src + GUARD
    assert cpu.mem_read(DST - 32, 32) == GUARD
    assert cpu.mem_read(DST + len(src), 32) == GUARD
    return bytes(cpu.mem_read(DST, len(src)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zig", default="zig")
    args = parser.parse_args()
    patch = PATCH.read_text()
    asm = patch.split("+++ b/source/agFade.S\n", 1)[1].split("--- ", 1)[0]
    assembly = "".join(line[1:] for line in asm.splitlines(True) if line.startswith("+"))
    fade = patch.split("+static void agFadePixels", 1)[1].split("+#endif", 1)[0]
    reference = "typedef unsigned int u32;\nvoid agFadePixels" + fade.replace("\n+", "\n")
    with TemporaryDirectory() as tmp:
        kernels = (compile_pixel_routine(args.zig, Path(tmp), assembly, "fade.S"),
                   compile_pixel_routine(args.zig, Path(tmp), reference, "reference.c"))
    rng = Random(36)
    vectors = [b"", rng.randbytes(32), b"".join(bytes([v]) * 4 for v in range(256)),
               rng.randbytes(1280 * 480), rng.randbytes(1280 * 576)]
    for src in vectors:
        for k in range(7, 1, -1):
            expected = bytes((v * k + (128 if i & 1 else 16) * (8 - k)) // 8
                             for i, v in enumerate(src))
            for name, kernel in zip(("Assembly", "Zig cc -O2 C"), kernels):
                report = name if len(src) == 1280 * 480 and k == 7 else None
                actual = run(kernel, src, k, report)
                assert actual == expected, (len(src), k)
            if len(src) > 1024:
                src = expected
    print("PASS: PPC assembly and C agree with byte reference across six fade steps and five vectors.")


if __name__ == "__main__":
    main()
