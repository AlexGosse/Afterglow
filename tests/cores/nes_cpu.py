"""Compare 6502 arithmetic, flags, shifts and combined opcodes on big-endian PPC."""
from pathlib import Path
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32
from nes_engine import BASE, STOP, SRC, DST, NES, ZIG, invoke


def source():
    core = NES / "fceultra"
    cpu = (core / "x6502.cpp").read_text()
    flags = (core / "x6502.h").read_text()
    return """
#include <stdint.h>
typedef uint8_t uint8;
typedef uint16_t uint16;
typedef uint32_t uint32;
typedef int32_t int32;
#include "fceultra/x6502struct.h"
X6502 X;
#define memset __builtin_memset
""" + flags[flags.index("#define N_FLAG"):flags.index("extern void (*MapIRQHook)")] + """
#include "cpu.h"
#include "fceultra/x6502abbrev.h"
""" + cpu[cpu.index("static uint8 ZNTable"):cpu.index("/* Icky icky")] + """
extern "C"
""" + cpu[cpu.index("void X6502_Init("):cpu.index("extern int StackAddrBackup")] + """
""" + "".join(f"""
extern "C" void {name}(const uint8 *in, uint8 *out, unsigned n) {{
    while (n--) {{
        _A = *in++;
        _P = *in++;
        uint8 x = *in++;
        {setup(name)}
        {op};
        *out++ = _A;
        *out++ = _P;
        *out++ = x;
        {snapshot(name)}
    }}
}}
""" for name, op in OPS.items())


OPS = {"adc": "ADC", "sbc": "SBC", "rra": "ROR;ADC", "isb": "INC;SBC",
       "cmp": "CMP", "cpx": "CPX", "cpy": "CPY", "axs": "AXS", "dcp": "DEC;CMP",
       "bit": "BIT", "asl": "ASL", "rol": "ROL", "lsr": "LSR", "ror": "ROR",
       "asr": "AND;LSRA", "rla": "ROL;AND", "slo": "ASL;ORA", "sre": "LSR;EOR"}


def setup(name):
    return {"cpx": "_X = _A;", "cpy": "_Y = _A;", "axs": "_X = _P;"}.get(name, "")


def snapshot(name):
    return {"cpx": "*out++ = _X;", "cpy": "*out++ = _Y;", "axs": "*out++ = _X;"}.get(name, "")


def build(folder, portable):
    (folder / "test.cpp").write_text(source())
    subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi", "-ffreestanding",
                    "-DHW_RVL", "-O3", "-fwrapv", "-I", str(NES),
                    *(["-DAFTERGLOW_PORTABLE"] if portable else []),
                    "-c", "test.cpp", "-o", "test.o"], cwd=folder, check=True)
    subprocess.run([ZIG, "ld.lld", "-m", "elf32ppc", "-Ttext=0x100000", "-e", "X6502_Init",
                    "test.o", "-o", "test.elf"], cwd=folder, check=True)
    cpu = Uc(UC_ARCH_PPC, UC_MODE_BIG_ENDIAN | UC_MODE_PPC32)
    cpu.mem_map(BASE, 0x210000)
    with (folder / "test.elf").open("rb") as f:
        elf = ELFFile(f)
        for sec in elf.iter_sections():
            if sec["sh_flags"] & 2 and sec.data_size:
                assert sec["sh_addr"] + sec.data_size < STOP
                cpu.mem_write(sec["sh_addr"], sec.data())
        symbols = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
    assert any("nesSumFlags" in s for s in symbols) != portable
    state = cpu, symbols
    invoke(state, "X6502_Init", [], {}, False)
    return state


def main():
    with tempfile.TemporaryDirectory() as tmp:
        builds = [build(Path(tmp), portable) for portable in (True, False)]
    # Sweep A, operand and carry, varying all other incoming status bits.
    n = 16384
    data = bytes(v for a in range(256) for x in range(256) for c in range(2)
                 for v in (a, ((a ^ x) & 254) | c, x))
    for name in OPS:
        for start in range(0, len(data), 3 * n):
            width = 4 if snapshot(name) else 3
            buffers = {SRC: data[start:start + 3*n], DST: bytes(width*n)}
            (ref, before), (got, after) = [
                invoke(state, name, [SRC, DST, n], buffers, start == 0) for state in builds]
            assert got == ref, (name, start // 3)
            if start == 0:
                print(f"{name}, {n} cases including loop and I/O: {before:,} -> {after:,}")


if __name__ == "__main__":
    main()
