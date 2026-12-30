"""Compare 6502 operand fetch, arithmetic, flags and shifts on big-endian PPC."""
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
""" for name, op in OPS.items()) + fetch_source(cpu)


def fetch_source(cpu):
    cart = (NES / "fceultra/cart.cpp").read_text()
    return """
#define DECLFR(x) __attribute__((noinline)) uint8 x(uint32 A)
#define INLINE inline
uint8 *Page[32];
uint8 (*ARead[65536])(uint32);
void (*BWrite[65536])(uint32, uint8);
bool overclocking;
""" + cart[cart.index("DECLFR(CartBR)"):cart.index("DECLFW(CartBW)")] + """
""" + cpu[cpu.index("uint32 timestamp;"):cpu.index("static X6502_MemHook")] + """
static uint32 *trace;
static void event(uint32 kind, uint32 addr, uint8 value) {
    *trace++ = kind | (addr << 8) | value;
    *trace++ = (_PC << 8) | _DB;
}
static uint8 redirect(uint32 addr) {
    event(0x10000000, addr, _X);
    _PC += 3;
    _X ^= 0x80;
    return addr ^ 0x5a;
}
static void writeByte(uint32 addr, uint8 value) {
    event(0x20000000, addr, value);
}
struct Hook {
    uint32 kind;
    void call(uint32 addr, uint8 value) {
        event(kind, addr, value);
        _DB ^= 0xa5;
        _PC += 2;
    }
};
Hook readHook = {0x30000000}, writeHook = {0x40000000};
Hook *readMemHook, *writeMemHook;
""" + cpu[cpu.index("//normal memory read"):cpu.index("static INLINE uint8 RdRAM")] + """
""" + cpu[cpu.index("/* Absolute */"):cpu.index("static uint8 CycTable")] + """
extern "C" void mapPages(uint8 *data) {
    for (unsigned i = 0; i < 65536; ++i) {
        ARead[i] = CartBR;
        BWrite[i] = writeByte;
    }
    for (int i = 0; i < 32; ++i) Page[i] = data + ((7*i % 32)-i)*2048;
}
extern "C" void fetch(uint32 *out, uint32 n, uint32 start, uint32 mode) {
    readMemHook = (mode & 4) ? &readHook : nullptr;
    writeMemHook = (mode & 8) ? &writeHook : nullptr;
    overclocking = mode & 16;
    if (mode & 1) ARead[start] = redirect;
    if (mode & 2) ARead[(start+1)&65535] = redirect;
    _tcount = timestamp = soundtimestamp = 0;
    _count = 123;
    _PC = start;
    _DB = 0xa7;
    _X = 0xfd;
    for (unsigned i = 0; i < n; ++i) {
        trace = out;
        switch (mode >> 5) {
            case 0: { unsigned addr; GetAB(addr); *trace++ = addr; break; }
            case 1: { unsigned addr; GetABIRD(addr, _X); *trace++ = addr; break; }
            case 2: ST_ABX(_DB);
            case 3: RMW_ABX(INC);
        }
        *trace++ = ((uint32)_PC << 16) | (_X << 8) | _DB;
        *trace++ = _count;
        *trace++ = _tcount;
        *trace++ = timestamp;
        *trace++ = soundtimestamp;
        out += 32;
    }
    ARead[start] = ARead[(start+1)&65535] = CartBR;
}
"""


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


def check_fetch(builds):
    data = bytes(((i*17) ^ (i >> 7)) & 255 for i in range(65536))
    for state in builds:
        invoke(state, "mapPages", [SRC], {SRC: data}, False)
    edges = [(a, f) for a in (0, 0x87ff, 0xfffe, 0xffff)
             for f in (0, 1, 2, 3, 4, 7, 15, 16, 31)]
    for op, name in enumerate(("operand pair", "indexed read address", "STA abs,X", "INC abs,X")):
        for start, flags in [(0x8001, 0), *edges]:
            measure = start == 0x8001
            n = 1024 if measure else 2
            args = [DST, n, start, flags | (op << 5)]
            (ref, before), (got, after) = [
                invoke(state, "fetch", args, {DST: bytes(128*n)}, measure) for state in builds]
            assert got == ref, (op, start, flags)
            if measure:
                print(f"{name}, {n} operations: {before:,} -> {after:,}")


def main():
    with tempfile.TemporaryDirectory() as tmp:
        builds = [build(Path(tmp), portable) for portable in (True, False)]
    check_fetch(builds)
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
