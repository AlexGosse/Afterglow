"""Assemble and partially link each engine's PowerPC objects before the SDK build.

Exercises the production path defines and catches conflicting exports even when
isolated kernel tests link just one object. C/C++ and SDK symbols remain external.
"""
import os
from pathlib import Path
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile

CORES = Path(__file__).resolve().parents[2] / "nintendont/cores"
ZIG = os.getenv("ZIG", "zig")


def check(engine, tmp):
    sources = sorted(engine.rglob("*.S"))
    objects = []
    for i, source in enumerate(sources):
        obj = tmp / f"{engine.name}_{i}.o"
        subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi",
                        "-DGEKKO", "-DHW_RVL", "-I", engine, "-c", source,
                        "-o", obj], check=True)
        objects.append(obj)
    result = tmp / f"{engine.name}.o"
    subprocess.run([ZIG, "ld.lld", "-m", "elf32ppc", "-r", *objects, "-o", result],
                   check=True)
    with result.open("rb") as f:
        elf = ELFFile(f)
        assert elf["e_machine"] == "EM_PPC" and not elf.little_endian and elf.elfclass == 32
        code = sum(s.data_size for s in elf.iter_sections() if s["sh_flags"] & 4)
        assert code > 0
        symbols = [s for s in elf.get_section_by_name(".symtab").iter_symbols()
                   if s["st_info"]["bind"] == "STB_GLOBAL" and s["st_shndx"] != "SHN_UNDEF"]
        assert symbols
        print(f"{engine.name}: {len(objects)} asm objects, {len(symbols)} exports, "
              f"{code} executable bytes before section GC")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work:
        for mk in sorted(CORES.glob("*/engine.mk")):
            check(mk.parent, Path(work))
