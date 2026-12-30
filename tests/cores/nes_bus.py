"""Differential checks of NES controller reads and cartridge mapping on emulated PPC."""
from pathlib import Path
from random import Random
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32
from nes_engine import BASE, STOP, SRC, DST, NES, ZIG, invoke


def source():
    pad = (NES / "fceultra/input.cpp").read_text()
    cart = (NES / "fceultra/cart.cpp").read_text()
    drivers = (NES / "fceultra/input.h").read_text()
    return """
typedef unsigned char uint8;
typedef unsigned short uint16;
typedef unsigned int uint32;
int fceuindbg;
""" + pad[pad.index("#if defined(__powerpc__)"):pad.index("static uint8 LastStrobe")] + """
""" + pad[pad.index("//basic joystick port driver"):pad.index("//SNES pad")] + """
class MovieRecord;
""" + drivers[drivers.index("struct INPUTC\n"):drivers.index("extern struct JOYPORT")] + """
#define DECLFR(name) uint8 name(uint32 A)
#define DECLFW(name) void name(uint32 A, uint8 V)
static uint8 RawReg4016, LastStrobe, vsdip, coinon, coinon2, service, lagFlag;
static uint8 callbacks;
static void otherWrite(uint8 value) { callbacks = callbacks * 5 + value; }
static void otherStrobe(int p) { callbacks = callbacks * 3 + p; }
static void fcStrobe() { callbacks += 17; }
static INPUTC GPC={ReadGP,0,StrobeGP}, other={ReadGP,otherWrite,otherStrobe};
static INPUTCFC DummyPortFC={}, fc={0,otherWrite,fcStrobe};
static struct { INPUTC *driver; } joyports[2];
static struct { INPUTCFC *driver; } portFC;
""" + pad[pad.index("static uint8 ReadGPVS"):pad.index("#ifdef __FCEU_QSCRIPT_ENABLE__", pad.index("static uint8 ReadGPVS"))] + """
static INPUTC GPCVS={ReadGPVS,0,StrobeGP};
""" + pad[pad.index("#ifdef NES_PPC_PAD\n/* The two standard"):pad.index("void FCEU_DrawInput")] + """
""" + pad[pad.index("static DECLFW(B4016)"):pad.index("//a main joystick")] + """
""" + pad[pad.index('#ifdef NES_PPC_PAD\nextern "C" uint8 nes_vs_read'):pad.index("//calls from the ppu")] + """
static void (*volatile writePort)(uint32,uint8) = B4016;
static uint8 (*volatile readVS[])(uint32) = {VSUNIRead0,VSUNIRead1};
extern "C" void ports(const uint8 *in, uint8 *out, uint32 n, int mode, int debug, int op) {
    fceuindbg = debug;
    FSAttached = false;
    joyports[0].driver = mode & 1 ? &GPC : &GPCVS;
    joyports[1].driver = mode & 2 ? &other : joyports[0].driver;
    portFC.driver = mode & 4 ? &fc : &DummyPortFC;
#ifdef NES_PPC_PAD
    updatePadDrivers();
#endif
    while (n--) {
        joy[0] = *in++; joy[1] = *in++;
        joy_readbit[0] = *in++; joy_readbit[1] = *in++;
        vsdip = *in++; coinon = *in++; coinon2 = *in++; service = *in++;
        LastStrobe = *in++; uint8 value = *in++;
        lagFlag = 1;
        RawReg4016 = callbacks = 0;
        if (op == 2) writePort(0x4016,value);
        *out++ = op == 2 ? RawReg4016 : readVS[op](0x4016 + op);
        *out++ = joy_readbit[0]; *out++ = joy_readbit[1];
        *out++ = callbacks; *out++ = LastStrobe; *out++ = lagFlag;
    }
}
static uint8 (*volatile readPad)(int) = ReadGP;
extern "C" void serial(const uint8 *in, uint8 *out, uint32 n, int four, int debug) {
    fceuindbg = debug;
    FSAttached = four;
    while (n--) {
        unsigned port = *in++;
        joy_readbit[0] = joy_readbit[1] = 0x5a;
        joy_readbit[port] = *in++;
        for (int j = 0; j < 4; ++j) joy[j] = *in++;
        *out++ = readPad(port);
        *out++ = joy_readbit[0];
        *out++ = joy_readbit[1];
        StrobeGP(port);
        *out++ = readPad(port);
        *out++ = joy_readbit[port];
    }
}
#define INLINE inline
""" + cart[cart.index("uint8 *Page[32]"):cart.index("int geniestage")] + """
""" + cart[cart.index("#if defined(__powerpc__)"):cart.index("static uint8 nothing")] + """
""" + cart[cart.index("void SetupCartPRGMapping"):cart.index("void SetupCartCHRMapping")] + """
""" + cart[cart.index("void setprg2r"):cart.index("void setchr1r")] + """
#if defined(NES_PPC_PRG) == defined(AFTERGLOW_PORTABLE)
#error Unexpected cartridge mapper selection
#endif
extern "C" void setup(int chip, uint8 *address, uint32 size, int ram) {
    for (int i=0; i<32; ++i) {
        Page[i] = (uint8 *)(0x300000u + 8*i);
        PRGIsRAM[i] = 0x50+i;
    }
    SetupCartPRGMapping(chip, address, size, ram);
}
extern "C" void snapshot(uint32 *out) {
    for (int i=0; i<32; ++i) {
        *out++ = (uint32)Page[i];
        *out++ = PRGIsRAM[i];
    }
}
"""


def build(folder, portable):
    (folder / "test.cpp").write_text(source())
    for i, path in enumerate((folder / "test.cpp", NES / "bus.S")):
        subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi", "-ffreestanding",
                        "-DHW_RVL", "-O3", "-fwrapv",
                        *(["-DAFTERGLOW_PORTABLE"] if portable else []),
                        "-c", str(path), "-o", f"{i}.o"], cwd=folder, check=True)
    subprocess.run([ZIG, "ld.lld", "-m", "elf32ppc", "-Ttext=0x100000", "-e", "serial",
                    "0.o", "1.o", "-o", "test.elf"], cwd=folder, check=True)
    cpu = Uc(UC_ARCH_PPC, UC_MODE_BIG_ENDIAN | UC_MODE_PPC32)
    cpu.mem_map(BASE, 0x210000)
    with (folder / "test.elf").open("rb") as f:
        elf = ELFFile(f)
        for sec in elf.iter_sections():
            if sec["sh_flags"] & 2 and sec.data_size:
                assert sec["sh_addr"] + sec.data_size < STOP
                cpu.mem_write(sec["sh_addr"], sec.data())
        symbols = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
    assert ("nes_read_pad" in symbols) != portable
    assert ("nes_vs_read" in symbols) != portable
    assert ("nes_mirror_prg" in symbols) != portable
    return cpu, symbols


def check_mapping(builds):
    for kb in (8, 16, 32):
        name = f"setprg{kb}r"
        for state in builds:
            symbols = state[1]
            symbols[name] = next(addr for sym, addr in symbols.items() if name in sym)
        for size in (0, 2, 4, 6, 8, 16, 24, 32, 64):
            for chip, base, ram in ((0, 0x230000, 1), (31, 0x246000, 0), (16, 0, 1)):
                if size == 0 and base:
                    continue
                for addr in (0, 0x800, 65536 - kb*1024):
                    for bank in (0, 1, 0x123, 0xffffffff):
                        measure = chip == addr == bank == 0 and size in (4, 64)
                        results, counts = [], []
                        for state in builds:
                            invoke(state, "setup", [chip, base, size*1024, ram], {}, False)
                            _, count = invoke(state, name, [chip, addr, bank], {}, measure)
                            counts.append(count)
                            results.append(invoke(state, "snapshot", [DST], {DST: bytes(256)}, False))
                        assert results[0] == results[1], (kb, size, chip, addr, bank)
                        if measure:
                            print(f"PRG{kb} on {size} KiB: {counts[0]} -> {counts[1]}")


def check_ports(builds):
    rng = Random(4016)
    n = 4096
    data = bytes(x for i in range(n) for x in (
        rng.randrange(256), rng.randrange(256), i % 16, (i >> 4) % 16, i % 256,
        rng.randrange(256) if i & 1 else 0, 7 if i & 2 else 0, 1 if i & 4 else 0,
        (i >> 8) & 1, rng.randrange(256)))
    for mode in range(8):
        for debug in (0, 1):
            for op in range(3):
                measure = mode == debug == 0
                ref, asm = [invoke(k, "ports", [SRC, DST, n, mode, debug, op],
                                   {SRC: data, DST: bytes(n*6)}, measure) for k in builds]
                assert ref[0] == asm[0], (mode, debug, op)
                if measure:
                    name = ("VS port 0", "VS port 1", "controller strobe")[op]
                    print(f"{name}, {n} calls: {ref[1]} -> {asm[1]}")
                    assert asm[1] < ref[1]


def main():
    with tempfile.TemporaryDirectory() as tmp:
        builds = [build(Path(tmp), portable) for portable in (True, False)]
    check_ports(builds)
    check_mapping(builds)
    for four in (0, 1):
        for debug in (0, -1):
            for first in range(0, 256, 8):
                data = bytes(v for b in range(first, first+8) for port in (0, 1)
                             for p in range(256) for v in (port, b, p, p^85, p^170, p^255))
                n = len(data) // 6
                buffers = {SRC: data, DST: bytes(5*n)}
                (ref, before), (got, after) = [
                    invoke(state, "serial", [SRC, DST, n, four, debug], buffers, first == 0)
                    for state in builds]
                assert ref == got, (four, debug, first)
                if first == 0:
                    print(f"{2*n} reads, Four Score {four}, debug {debug}: {before:,} -> {after:,}")


if __name__ == "__main__":
    main()
