"""Compare 6502 operand fetch, arithmetic, flags and shifts on big-endian PPC."""
from pathlib import Path
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32
from nes_engine import BASE, STOP, SRC, DST, DELTA, NES, ZIG, invoke


def source():
    core = NES / "fceultra"
    cpu = (core / "x6502.cpp").read_text()
    flags = (core / "x6502.h").read_text()
    return """
#include <stdint.h>
typedef uint8_t uint8;
typedef int8_t int8;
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
    fceu = (NES / "fceultra/fceu.cpp").read_text()
    return """
#define DECLFR(x) __attribute__((noinline)) uint8 x(uint32 A)
#define DECLFW(x) __attribute__((noinline)) void x(uint32 A, uint8 V)
#define INLINE inline
uint8 *Page[32];
uint8 (*ARead[65536])(uint32);
void (*BWrite[65536])(uint32, uint8);
bool overclocking;
uint8 *RAM;
""" + fceu[fceu.index("DECLFW(nesWriteLowRAM)"):fceu.index("void ResetGameLoaded(")] + """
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
    _Y ^= 0x81;
    return addr ^ 0x5a;
}
static uint8 remap(uint32 addr) {
    ARead[(uint8)(addr+1)] = redirect;
    return redirect(addr);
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
""" + cpu[cpu.index("//normal memory read"):cpu.index("static INLINE void WrRAM")] + """
""" + cpu[cpu.index("/* Absolute */"):cpu.index("static uint8 CycTable")] + """
extern "C" void mapPages(uint8 *data) {
    RAM = data;
    for (unsigned i = 0; i < 65536; ++i) {
        ARead[i] = i < 2048 ? nesReadLowRAM : CartBR;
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
    _Y = 0x81;
    _P = _A = 0;
    for (unsigned i = 0; i < n; ++i) {
        trace = out;
        switch (mode >> 5) {
            case 0: { unsigned addr; GetAB(addr); *trace++ = addr; break; }
            case 1: { unsigned addr; GetABIRD(addr, _X); *trace++ = addr; break; }
            case 2: ST_ABX(_DB);
            case 3: RMW_ABX(INC);
            case 4: *trace++ = RdCode(_PC); _PC++; break;
            case 5: LD_IM(LDA);
            case 6: { uint8 addr; GetZP(addr); *trace++ = addr; break; }
            case 7: { unsigned addr; GetIX(addr); *trace++ = addr; break; }
            case 8: { unsigned addr; GetIYRD(addr); *trace++ = addr; break; }
            case 9: ST_IY(_DB);
            case 10: JR(1); break;
            case 11: { uint8 addr; GetZPI(addr, _X); *trace++ = addr; break; }
        }
        *trace++ = ((uint32)_PC << 16) | (_X << 8) | _DB;
        *trace++ = _count;
        *trace++ = _tcount;
        *trace++ = timestamp;
        *trace++ = soundtimestamp;
        *trace++ = (_A << 8) | _P;
        out += 32;
    }
    ARead[start] = start < 2048 ? nesReadLowRAM : CartBR;
    unsigned next = (start+1)&65535;
    ARead[next] = next < 2048 ? nesReadLowRAM : CartBR;
}
extern "C" void indirect(uint32 *out, uint8 *ram, uint32 mode, unsigned base, unsigned op) {
    memset(&X, 0, sizeof(X));
    RAM = ram;
    readMemHook = mode & 4 ? &readHook : nullptr;
    writeMemHook = mode & 8 ? &writeHook : nullptr;
    overclocking = mode & 16;
    for (unsigned i=0; i<256; ++i) {
        trace = out;
        _PC = 0x8000;
        _DB = 0xab;
        _X = 0xf3;
        _Y = i;
        _A = 0x34;
        _P = 1;
        _tcount = timestamp = soundtimestamp = 0;
        _count = 1000;
        uint8 hi = i+1;
        Page[16][_PC] = ((i - (op == 0 ? _X : 0)) & 255) ^ (readMemHook ? 0xa5 : 0);
        ram[i] = base;
        ram[hi] = base >> 8;
        if (mode & 1) ARead[i] = redirect;
        if (mode & 2) ARead[hi] = redirect;
        if (mode & 32) ARead[i] = remap;
        switch (op) {
            case 0: LD_IX(LDA);
            case 1: LD_IY(LDA);
            case 2: ST_IY(_DB);
            case 3: RMW_IY(INC);
        }
        *trace++ = timestamp;
        *trace++ = soundtimestamp;
        __builtin_memcpy(trace, &X, sizeof(X));
        ARead[i] = ARead[hi] = nesReadLowRAM;
        out += 64;
    }
}
""" + dispatch_source(cpu)


def dispatch_source(cpu):
    flags = (NES / "fceultra/x6502.h").read_text()
    return """
#define FCEU_MAYBE_UNUSED
#define DEBUG(x)
bool PAL;
int test;
Hook *execMemHook;
static void IncrementInstructionsCounters() {}
static void FCEU_SoundCPUHook(int cycles) {event(0x50000000, _PC, cycles);}
static void irqLog(int cycles) {event(0x60000000, _PC, cycles);}
static uint8 mappedRead(uint32 addr) {
    event(0x70000000, addr, _DB);
    return addr ^ 0x91;
}
""" + flags[flags.index("#define FCEU_IQEXT"):flags.index("void X6502_Reset")] + """
""" + cpu[cpu.index("static INLINE void WrRAM"):cpu.index("uint8 X6502_DMR")] + """
""" + cpu[cpu.index("#define PUSH"):cpu.index("static uint8 ZNTable")] + """
""" + cpu[cpu.index("static uint8 CycTable"):cpu.index("int X6502_GetOpcodeCycles")] + """
""" + cpu[cpu.index("void X6502_Run(int32 cycles)"):cpu.index("//---Called from debuggers")].replace(
        '"ops.inc"', '"fceultra/ops.inc"') + """
extern "C" void indexedLoop(uint8 *data, uint32 *out, unsigned page, unsigned mode) {
    RAM = data;
    for (int i = 0; i < 32; ++i) Page[i] = data;
    for (unsigned i = page; i < page+256; ++i)
        if (mode & 1) ARead[i] = mappedRead;
    memset(&X, 0, sizeof(X));
    _PC = 0x8000;
    trace = out;
    MapIRQHook = irqLog;
    readMemHook = writeMemHook = execMemHook = nullptr;
    overclocking = mode & 2;
    PAL = mode & 4;
    timestamp = soundtimestamp = 0;
    X6502_Run(1700);
    *trace++ = timestamp;
    *trace++ = soundtimestamp;
    __builtin_memcpy(trace, &X, sizeof(X));
    for (unsigned i = page; i < page+256; ++i)
        ARead[i] = i < 2048 ? nesReadLowRAM : CartBR;
}
extern "C" void dispatch(uint8 *data, uint32 *out, unsigned pc, unsigned mode) {
    RAM = data;
    for (int i = 0; i < 32; ++i) Page[i] = data;
    MapIRQHook = irqLog;
    readMemHook = mode & 1 ? &readHook : nullptr;
    writeMemHook = mode & 2 ? &writeHook : nullptr;
    execMemHook = mode & 4 ? &writeHook : nullptr;
    overclocking = mode & 8;
    PAL = mode & 16;
    for (unsigned code = 0; code < 256; ++code) {
        memset(&X, 0, sizeof(X));
        trace = out;
        _PC = pc;
        _A = 0x69;
        _X = 0xfe;
        _Y = 0x81;
        _S = (uint8)mode;
        _P = code;
        timestamp = soundtimestamp = 0;
        data[pc] = readMemHook ? code ^ 0xa5 : code;
        data[(pc+1)&65535] = 255;
        data[(pc+2)&65535] = 255;
        X6502_Run(1);
        *trace++ = timestamp;
        *trace++ = soundtimestamp;
        __builtin_memcpy(trace, &X, sizeof(X));
        out += 64;
    }
}
"""


OPS = {"zn": "X_ZN(x)", "adc": "ADC", "sbc": "SBC", "rra": "ROR;ADC", "isb": "INC;SBC",
       "cmp": "CMP", "cpx": "CPX", "cpy": "CPY", "axs": "AXS", "dcp": "DEC;CMP",
       "bit": "BIT", "inc": "INC", "dec": "DEC", "asl": "ASL", "rol": "ROL", "lsr": "LSR", "ror": "ROR",
       "asr": "AND;LSRA", "rla": "ROL;AND", "slo": "ASL;ORA", "sre": "LSR;EOR"}


def setup(name):
    return {"cpx": "_X = _A;", "cpy": "_Y = _A;", "axs": "_X = _P;"}.get(name, "")


def snapshot(name):
    return {"cpx": "*out++ = _X;", "cpy": "*out++ = _Y;", "axs": "*out++ = _X;"}.get(name, "")


def build(folder, portable, source_fn=source):
    (folder / "test.cpp").write_text(source_fn())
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
    for page in (0x0200, 0x4000, 0xc000, 0xff00):
        for mode in range(8):
            # LDA abs,X / STA abs,X / INX / BNE. Both addresses cross
            # a page, including the wrap to zero, on successive passes.
            program = bytearray(data)
            program[0x8000:0x8009] = bytes([0xbd, 0xf8, page>>8, 0x9d, 0xfc, page>>8, 0xe8, 0xd0, 0xf7])
            buffers = {DST: bytes(16384), DELTA: bytes(program)}
            (ref, before), (got, after) = [
                invoke(state, "indexedLoop", [DELTA, DST, page, mode], buffers, mode < 2) for state in builds]
            assert got == ref, (page, mode)
            if mode < 2:
                print(f"indexed loop {page:04x} mapper {mode}: {before:,} -> {after:,}")
    for state in builds:
        invoke(state, "mapPages", [SRC], {SRC: data}, False)
    edges = [(a, f) for a in (0, 0x87ff, 0xfffe, 0xffff)
             for f in (0, 1, 2, 3, 4, 7, 15, 16, 31)]
    for op, name in enumerate(("operand pair", "indexed read address", "STA abs,X", "INC abs,X",
                               "code read", "LDA immediate", "zero page", "indirect X",
                               "indirect Y", "STA indirect Y", "taken branch", "zero page X")):
        for start, flags in [(0x8001, 0), *edges]:
            measure = start == 0x8001
            n = 1024 if measure else 2
            args = [DST, n, start, flags | (op << 5)]
            (ref, before), (got, after) = [
                invoke(state, "fetch", args, {DST: bytes(128*n)}, measure) for state in builds]
            assert got == ref, (op, start, flags)
            if measure:
                print(f"{name}, {n} operations: {before:,} -> {after:,}")
    for pc, mode in ((0x8000, 0), (0x87fe, 2), (0xfffe, 8), (0xffff, 31)):
        buffers = {DST: bytes(256 * 256), DELTA: data}
        (ref, before), (got, after) = [
            invoke(state, "dispatch", [DELTA, DST, pc, mode], buffers, mode == 0) for state in builds]
        assert got == ref, (pc, mode)
        if mode == 0:
            print(f"all 256 opcode dispatches with snapshots: {before:,} -> {after:,}")
    for op, name in enumerate(("LDA (zp,X)", "LDA (zp),Y", "STA (zp),Y", "RMW (zp),Y")):
        for mode in (0, 1, 2, 3, 4, 7, 8, 15, 16, 31, 32, 36):
            for base in (0, 0x7f, 0x7fff, 0xff01, 0xffff):
                measure = mode == 0 and base == 0xff01
                buffers = {DST: bytes(256 * 256), DELTA: data}
                args = [DST, DELTA, mode, base, op]
                (ref, before), (got, after) = [
                    invoke(state, "indirect", args, buffers, measure) for state in builds]
                assert got == ref, (op, mode, base)
                if measure:
                    print(f"{name}, snapshot + 256 pointers: {before:,} -> {after:,}")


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
