"""The CRC-32 and the search for the saving libraries' names while a Game Boy Advance game is being read."""
from pathlib import Path
import random
import struct
import subprocess
import sys
import tempfile
import zlib

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_HOOK_CODE, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32
from unicorn import ppc_const as P

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ppc"))
from check import ROOT, ZIG

TABLES, DATA, STACK, END = 0x80100000, 0x80200000, 0x80FF0000, 0x80000100
NAMES = (b"EEPR", b"SRAM", b"FLAS")


def main():
    rng = random.Random(46)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "keep.c").write_text("void ag_rom_tables(void), ag_rom_look(void);\n"
                                    "void *all(int i) { void *const f[] = { ag_rom_tables, ag_rom_look }; return f[i]; }\n")
        subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi", "-O2", "-ffreestanding", "-nostdlib", "-static",
                        "-Wl,--image-base=0x80010000", "-Wl,-e,all", "keep.c", ROOT / "nintendont/ppc/rom_look.S",
                        "-o", "all.elf"], cwd=tmp, check=True)
        cpu = Uc(UC_ARCH_PPC, UC_MODE_PPC32 | UC_MODE_BIG_ENDIAN)
        cpu.mem_map(0x80000000, 0x1000000)
        with (tmp / "all.elf").open("rb") as f:
            elf = ELFFile(f)
            for s in elf.iter_segments():
                if s["p_type"] == "PT_LOAD":
                    cpu.mem_write(s["p_vaddr"], s.data())
            at = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}

    def call(name, *args):
        keep = [rng.getrandbits(32) for _ in range(18)]
        for i, v in enumerate(keep):
            cpu.reg_write(P.UC_PPC_REG_14 + i, v)
        for i, v in enumerate(args):
            cpu.reg_write(P.UC_PPC_REG_3 + i, v)
        cpu.reg_write(P.UC_PPC_REG_1, STACK)
        cpu.reg_write(P.UC_PPC_REG_LR, END)
        cpu.emu_start(at[name], END)
        assert cpu.reg_read(P.UC_PPC_REG_1) == STACK
        assert [cpu.reg_read(P.UC_PPC_REG_14 + i) for i in range(18)] == keep
        return cpu.reg_read(P.UC_PPC_REG_3)

    call("ag_rom_tables", TABLES)
    first = struct.unpack(">256I", cpu.mem_read(TABLES, 1024))
    assert first[1] == 0x77073096 and first[255] == 0x2D02EF8D
    looked = 0
    for n in range(600):
        size = rng.choice((0, 8, 16, 24, 8 * rng.randrange(200)))
        data = bytearray(rng.randbytes(size))
        for _ in range(rng.choice((0, 1, 1, 2)) if size else 0):     # also where it isn't aligned
            word, where = rng.choice(NAMES), rng.randrange(size)
            data[where:where + 4] = word[:size - where]
        names = rng.random() < .7
        cpu.mem_write(DATA, bytes(data))
        before = rng.getrandbits(32)
        cpu.mem_write(TABLES + 8192, struct.pack(">I", before))
        want = size
        if names:
            want = next((i for i in range(0, size, 8) if bytes(data[i:i + 4]) in NAMES or bytes(data[i + 4:i + 8]) in NAMES), size)
        assert call("ag_rom_look", TABLES, DATA, size, names) == want, (n, size, want)
        crc, = struct.unpack(">I", cpu.mem_read(TABLES + 8192, 4))
        assert crc == zlib.crc32(data[:want], before), n
        looked += want
    count = [0]
    cpu.mem_write(DATA, bytes(range(200)) * 41)
    cpu.hook_add(UC_HOOK_CODE, lambda *_: count.__setitem__(0, count[0] + 1))
    cpu.ctl_flush_tb()
    call("ag_rom_look", TABLES, DATA, 8192, 1)
    print("PASS 600 pieces of a game, %d bytes: CRC-32 and names; %.1f instructions for a byte" % (looked, count[0] / 8192))


if __name__ == "__main__":
    main()
