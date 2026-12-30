"""Compare the GBA channel swap with its portable build using big-endian PPC.

Requires zig, pyelftools and unicorn. Set ZIG to select the compiler executable.
Counts are dynamic instructions for the routine, not Wii cycle measurements.
"""
import os
from pathlib import Path
import random
import re
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32, UC_HOOK_CODE
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_LR, UC_PPC_REG_PC


GBA = Path(__file__).resolve().parents[2] / "nintendont/cores/gba"
CODE, DATA, END, STACK = 0x100000, 0x120000, 0x140000, 0x15FF00
GUARD = b"\xa5" * 32
ZIG = os.environ.get("ZIG", "zig")
PAIR_COUNT = int(re.search(r"#define RATE\s+(\d+)", (GBA / "gba.cpp").read_text())[1]) // 60


def build(folder):
    (folder / "gctypes.h").write_text("typedef unsigned int u32;\n")
    (folder / "test.cpp").write_text('''
#include "stereo.h"
extern "C" void variable(u32 *p, unsigned pairs) { ag_gba_stereo(p, pairs); }
extern "C" void piece(u32 *p) { ag_gba_stereo(p, PAIR_COUNT); }
''')
    cc = [ZIG, "cc", "-target", "powerpc-freestanding-eabi", "-O3", "-c", "-DHW_RVL",
          f"-DPAIR_COUNT={PAIR_COUNT}", "-I", str(folder), "-I", str(GBA)]
    for file, source, flags in (("base.o", "test.cpp", ["-DAFTERGLOW_PORTABLE"]),
                                ("wii.o", "test.cpp", []),
                                ("stereo.o", str(GBA / "stereo.S"), [])):
        subprocess.run([*cc, *flags, source, "-o", file], cwd=folder, check=True)
    with (folder / "wii.o").open("rb") as stream:
        # Ensure the production C++ wrapper actually selects the assembler.
        assert ELFFile(stream).get_section_by_name(".symtab").get_symbol_by_name("ag_gba_stereo")
    uc = Uc(UC_ARCH_PPC, UC_MODE_BIG_ENDIAN | UC_MODE_PPC32)
    uc.mem_map(CODE, 0x60000)
    symbols = {}
    for file, addr in (("base.o", CODE), ("stereo.o", CODE + 0x10000)):
        with (folder / file).open("rb") as stream:
            elf = ELFFile(stream)
            assert not elf.get_section_by_name(".rela.text")
            uc.mem_write(addr, elf.get_section_by_name(".text").data())
            for sym in elf.get_section_by_name(".symtab").iter_symbols():
                if sym.name in ("piece", "variable", "ag_gba_stereo"):
                    symbols[sym.name] = addr + sym["st_value"]
    return uc, symbols


def main():
    rng = random.Random(37)
    with tempfile.TemporaryDirectory() as tmp:
        cpu, symbols = build(Path(tmp))
        preserved = {i: 0xABB00000 + i for i in (2, *range(13, 32))}
        preserved[1] = STACK
        for n in [*range(25), 32, 255, 512, PAIR_COUNT, 1024]:
            data = rng.randbytes(n * 4)
            expected = GUARD + b"".join(data[i+2:i+4] + data[i:i+2] for i in range(0, len(data), 4)) + GUARD
            counts = {}
            for name in ("piece" if n == PAIR_COUNT else "variable", "ag_gba_stereo"):
                ptr = DATA + (n % 8) * 4
                cpu.mem_write(ptr - 32, GUARD + data + GUARD)
                for i, value in {**preserved, 3: ptr, 4: n}.items():
                    cpu.reg_write(UC_PPC_REG_0 + i, value)
                cpu.reg_write(UC_PPC_REG_LR, END)
                total = 0

                def tick(*_):
                    nonlocal total
                    total += 1

                if n == PAIR_COUNT:
                    hook = cpu.hook_add(UC_HOOK_CODE, tick)
                    cpu.ctl_flush_tb()
                cpu.emu_start(symbols[name], END, count=50000)
                if n == PAIR_COUNT:
                    cpu.hook_del(hook)
                    cpu.ctl_flush_tb()
                    counts[name] = total
                assert cpu.reg_read(UC_PPC_REG_PC) == END
                assert all(cpu.reg_read(UC_PPC_REG_0 + i) == v for i, v in preserved.items())
                assert cpu.mem_read(ptr - 32, len(expected)) == expected, (name, n)
            if counts:
                assert min(counts.values()) > 0
                print(f"GBA {n} stereo pairs, PPC instructions, C++ {counts['piece']} -> asm {counts['ag_gba_stereo']}")
    print("PASS GBA channels, partial blocks, guards and nonvolatile GPRs")


if __name__ == "__main__":
    main()
