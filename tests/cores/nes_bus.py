"""Differential checks of the NES bus callbacks on emulated Broadway."""
from pathlib import Path
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32
from nes_engine import BASE, STOP, SRC, DST, NES, ZIG, invoke


def source():
    pad = (NES / "fceultra/input.cpp").read_text()
    return """
typedef unsigned char uint8;
typedef unsigned short uint16;
typedef unsigned int uint32;
int fceuindbg;
""" + pad[pad.index("#if defined(__powerpc__)"):pad.index("static uint8 LastStrobe")] + """
""" + pad[pad.index("//basic joystick port driver"):pad.index("//SNES pad")] + """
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
    return cpu, symbols


def main():
    with tempfile.TemporaryDirectory() as tmp:
        builds = [build(Path(tmp), portable) for portable in (True, False)]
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
