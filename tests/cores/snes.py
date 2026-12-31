"""Compile the SNES palette routine both ways. Needs Zig cc, pyelftools and Unicorn."""
import os
from pathlib import Path
from random import Random
from struct import pack
import subprocess
from tempfile import TemporaryDirectory

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32, UC_HOOK_BLOCK
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_PC, UC_PPC_REG_LR

PPU = Path(__file__).resolve().parents[2] / "nintendont/cores/snes/ppu.c"
CODE, SRC, DST, PAL, STACK, STOP = 0x10000, 0x12000, 0x13000, 0x14000, 0x1f000, 0x1ff00
PAD = b"\xa5" * 32


def build(folder, portable):
    ppu = PPU.read_text()
    func = ppu[ppu.index("INLINE void paletteLine"):ppu.index("/* with colour math:")]
    src = folder / "palette.c"
    obj = src.with_suffix(".o")
    src.write_text("""
#define BIG (__BYTE_ORDER__ == __ORDER_BIG_ENDIAN__)
#define INLINE
typedef unsigned char U8;
typedef unsigned short U16;
typedef unsigned int U32;
""" + func)
    subprocess.run([os.environ.get("ZIG", "zig"), "cc", "-target", "powerpc-freestanding",
                    "-DHW_RVL", "-std=gnu11", "-O3", "-fno-strict-aliasing",
                    *(["-DAFTERGLOW_PORTABLE"] if portable else []),
                    "-c", str(src), "-o", str(obj)], check=True)
    with obj.open("rb") as f:
        elf = ELFFile(f)
        sym, = elf.get_section_by_name(".symtab").get_symbol_by_name("paletteLine")
        assert not elf.get_section_by_name(".rela.text")
        return elf.get_section(sym["st_shndx"]).data(), CODE + sym["st_value"]


def run(kernel, indices, palette, offset):
    code, entry = kernel
    cpu = Uc(UC_ARCH_PPC, UC_MODE_PPC32 | UC_MODE_BIG_ENDIAN)
    cpu.mem_map(CODE, 0x10000)
    cpu.mem_write(CODE, code)
    cpu.mem_write(SRC, indices)
    cpu.mem_write(PAL + offset, pack(">256H", *palette))
    cpu.mem_write(DST + offset - 32, PAD + b"\x5a" * 512 + PAD)
    cpu.reg_write(UC_PPC_REG_LR, STOP)
    cpu.reg_write(UC_PPC_REG_0 + 1, STACK)
    for i, arg in enumerate((DST + offset, SRC, PAL + offset), 3):
        cpu.reg_write(UC_PPC_REG_0 + i, arg)
    for i in range(13, 32):
        cpu.reg_write(UC_PPC_REG_0 + i, 1000 + i)
    blocks = []
    cpu.hook_add(UC_HOOK_BLOCK, lambda cpu, addr, size, data: blocks.append(size // 4))
    cpu.emu_start(entry, STOP, count=10000)
    assert cpu.reg_read(UC_PPC_REG_PC) == STOP
    assert cpu.reg_read(UC_PPC_REG_0 + 1) == STACK
    for i in range(13, 32):
        assert cpu.reg_read(UC_PPC_REG_0 + i) == 1000 + i
    assert cpu.mem_read(SRC, 256) == indices
    assert cpu.mem_read(PAL + offset, 512) == pack(">256H", *palette)
    expected = pack(">256H", *(palette[i] for i in indices))
    assert cpu.mem_read(DST + offset - 32, 576) == PAD + expected + PAD
    return sum(blocks)


def main():
    with TemporaryDirectory() as tmp:
        kernels = [build(Path(tmp), portable) for portable in (True, False)]
    assert kernels[0][0] != kernels[1][0]
    rng = Random(37)
    vectors = [bytes((i + shift) & 255 for i in range(256)) for shift in range(4)]
    vectors += [bytes(256), bytes(256), b"\xff" * 256] + [rng.randbytes(256) for _ in range(16)]
    for lane in range(32):
        # A single nonzero byte in any of the eight words prevents
        # the entire block from being replaced by the backdrop.
        line = bytearray(256)
        line[lane::32] = bytes(range(1, 9))
        vectors.extend((bytes(line), bytes(line)))
    for n, indices in enumerate(vectors):
        palette = [rng.randrange(65536) for _ in range(256)]
        counts = [run(kernel, indices, palette, (n % 2) * 2) for kernel in kernels]
        if n in (0, 4, 5):
            print(f"SNES 256 dots, PPC instructions per line: C {counts[0]}, assembly {counts[1]}")
    print(f"PASS: {len(vectors)} scanlines, all indices in every word lane, guards and ABI.")


if __name__ == "__main__":
    main()
