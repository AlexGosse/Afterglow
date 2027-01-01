"""Assemble and partially link launcher and engine PowerPC objects before the SDK build.

Exercises the production path defines and catches conflicting exports even when
isolated kernel tests link just one object. C/C++ and SDK symbols remain external.
"""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from elftools.elf.elffile import ELFFile

CORES = Path(__file__).resolve().parents[2] / "nintendont/cores"
ZIG = os.getenv("ZIG", "zig")
sys.path.insert(0, str(CORES.parents[1] / "tests/ppc"))
from gekko import encode  # noqa: E402


def check_sources(engine):
    """Check the literal, addprefix and wildcard forms used by engine.mk."""
    makefile = (engine / "engine.mk").read_text().replace("\\\n", " ")
    lines = [line.split("#", 1)[0] for line in makefile.splitlines()]
    src = " ".join(line for line in lines if line.startswith(engine.name + "_SRC"))
    src = re.sub(r"\$\(addprefix\s+([^,]+),([^()]+)\)",
                 lambda m: " ".join(m[1].strip() + f for f in m[2].split()), src)
    declared = []
    for name in re.findall(r"(?<!\S)([\w./*-]+\.S)(?=\s|\)|$)", src):
        if "*" in name:
            declared.extend(CORES.glob(name))
        else:
            declared.append(engine / name)
    sources = sorted(engine.rglob("*.S"))
    if sorted(declared) != sources:
        missing = set(sources) - set(declared)
        extra = set(declared) - set(sources)
        repeated = {p for p in declared if declared.count(p) > 1}
        raise ValueError(f"{engine.name}/engine.mk assembly mismatch: "
                         f"unlisted={missing}, absent={extra}, duplicates={repeated}")
    return sources


def check(engine, tmp):
    sources = sorted(engine.glob("*.S")) if engine.name == "ppc" else check_sources(engine)
    objects = []
    for i, source in enumerate(sources):
        obj = tmp / f"{engine.name}_{i}.o"
        text = source.read_text()
        # Zig's assembler has no paired singles; some sources bring macros for them
        if re.search(r"(?m)^\s+psq?_", text) and not re.search(r"\.macro\s+ps", text):
            text = encode(text)
            source = tmp / f"{engine.name}_{i}.S"
            source.write_text(text)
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
        check(CORES.parent / "ppc", Path(work))
        for mk in sorted(CORES.glob("*/engine.mk")):
            check(mk.parent, Path(work))
