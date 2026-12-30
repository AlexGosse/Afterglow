"""Exercise Fast3D command callbacks against the production C++ on emulated PPC."""
from pathlib import Path
import random
import re
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32
from nes_engine import BASE, STOP, DST, invoke
from n64 import CORE, ZIG

GFX = CORE / "glN64_GX"


def source():
    headers = ["F3D", "F3DEX", "F3DEX2"]
    head = "\n".join((GFX / (name+".h")).read_text() for name in [*headers, "GBI", "gSP"])
    body = "\n".join((GFX / (name+".cpp")).read_text() for name in headers)
    constants = re.findall(r"^#define[ \t]+(?:G_MW_|G_DL_|F3D\w*_MWO_aLIGHT_|LIGHT_|CHANGED_MATRIX).*$",
                           head, re.M)
    prelude = """
typedef unsigned int u32;
typedef signed int s32;
typedef signed short s16;
typedef unsigned short u16;
typedef unsigned char u8;
struct State { u32 changed; };
#define gSP (*(State*)0x28005c)
#define _SHIFTR(v,s,w) (((u32)v >> s) & ((0x01 << w) - 1))
#include "gbi_abi.h"
extern u32 G_MTX_PUSH;
""" + "\n".join(constants) + "\n"
    # Use the real setter declarations to check argument count, signedness,
    # narrow arguments and the four extra EABI stack slots used by Tri4.
    setters = re.findall(r"^AG_GBI_API void (gSP\w+)\(([^;]*)\);", head, re.M)
    ref = prelude
    stubs = prelude + "\nu32 G_MTX_PUSH = 4;\n"
    for i, (fn, args) in enumerate(setters, 1):
        decl = f"AG_GBI_API void {fn}({args})"
        ref += decl + ";\n"
        stubs += decl + "{ volatile u32 *out = (u32*)0x280020;\n"
        stubs += f"out[0] = {i};\n"
        if args.strip():
            for j, arg in enumerate(args.split(","), 1):
                stubs += f"out[{j}] = {arg.split()[-1]};\n"
        stubs += "}\n"
    commands = re.findall(r"^AG_GBI_API void (F3D\w+)\(", head, re.M)
    for command in commands:
        i = body.index("void " + command + "(")
        fn = body[i:body.index("\n}", i)+2]
        ref += 'extern "C" ' + fn.replace("void "+command, "void ref_"+command) + "\n"
    i = body.index('extern "C" void ag_gbi_force_matrix(')
    stubs += body[i:body.index("\n}", i)+2]
    return commands, ref, stubs


def build(tmp):
    commands, ref, stubs = source()
    for name, text in [("ref", ref), ("stubs", stubs)]:
        (tmp / (name+".cpp")).write_text(text)
        subprocess.run([ZIG, "c++", "-target", "powerpc-freestanding-eabi", "-ffreestanding",
                        "-O3", "-fno-exceptions", "-I", GFX, "-c", name+".cpp", "-o", name+".o"],
                       cwd=tmp, check=True)
    subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi", "-c",
                    GFX / "gbi_commands.S", "-o", "gbi.o"], cwd=tmp, check=True)
    subprocess.run([ZIG, "ld.lld", "-m", "elf32ppc", "-Ttext=0x100000", "-e", "F3D_Vtx",
                    "ref.o", "stubs.o", "gbi.o", "-o", "test.elf"], cwd=tmp, check=True)
    cpu = Uc(UC_ARCH_PPC, UC_MODE_BIG_ENDIAN | UC_MODE_PPC32)
    cpu.mem_map(BASE, 0x210000)
    with (tmp / "test.elf").open("rb") as f:
        elf = ELFFile(f)
        for sec in elf.iter_sections():
            if sec["sh_flags"] & 2 and sec.data_size:
                assert sec["sh_addr"] + sec.data_size < STOP
                cpu.mem_write(sec["sh_addr"], sec.data())
        symbols = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
    assert set(commands) == {k for k in symbols if k.startswith("F3D")}
    return (cpu, symbols), commands


def cases(fn, rng):
    if fn.endswith("_MoveWord"):
        for sel in range(0, 16, 2):
            stride = 24 if fn.startswith("F3DEX2") else 32
            for i, value in enumerate([0, 1, 0x80000000, 0x8000001f, 0x80000020,
                                       0x7fff8000, 0xffffffff, 0x80000040, 0x12345678]):
                for offset in (i*stride, i*stride+1, 65535, rng.randrange(65536)):
                    yield ((sel << 16 | offset) if stride == 24 else (offset << 8 | sel)), value
    if fn == "F3D_Mtx":
        for i in range(256):
            yield i << 16 | 64, rng.getrandbits(32)
    if fn == "F3D_DList":
        for i in range(3):
            yield i << 16, rng.getrandbits(32)
    if fn in ("F3D_Quad", "F3D_Tri1"):
        for i in range(256):
            yield 0, i*0x01010101
    yield 0, 0
    yield 0xffffffff, 0xffffffff
    for _ in range(64):
        yield rng.getrandbits(32), rng.getrandbits(32)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        state, commands = build(Path(tmp))
    rng = random.Random(934)
    count = 0
    totals = [0, 0]
    for fn in commands:
        for i, args in enumerate(cases(fn, rng)):
            buffers = {DST: rng.randbytes(64)}
            results = []
            for k, prefix in enumerate(("ref_", "")):
                out, steps = invoke(state, prefix+fn, args, buffers, i < 3)
                results.append(out[DST])
                totals[k] += steps
            assert results[0] == results[1], (fn, args, results)
            count += 1
    print("PASS", len(commands), "Fast3D handlers,", count, "cases")
    print("C++/PPC instructions including setter stubs, first three cases per handler", totals)


if __name__ == "__main__":
    main()
