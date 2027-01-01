"""The start menu's packed pictures and the searches in the Wii's system software at startup."""
from pathlib import Path
import random
import struct
import subprocess
import sys
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_HOOK_CODE, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32
from unicorn import ppc_const as P

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ppc"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "nintendont"))
from check import ROOT, ZIG
pictures = __import__("pack-pictures")

CODE, DATA, OUT, STACK, END = 0x80010000, 0x80100000, 0x80900000, 0x80FF0000, 0x80000100
# the loops these replaced, from main.c and Patches.c
REFERENCE = """
typedef unsigned int u32;
typedef unsigned char u8;
static __attribute__((noinline)) int same(const u8 *a, const u8 *b, u32 n)
{
    for (; n && *a == *b; n--, a++, b++);
    return !n;
}
const u8 *ref_half(const u8 *at, const u8 *end, const u8 *first)
{
    for (; at < end - 2 && !same(at, first, 4); at += 2);
    return at < end - 2 ? at : end;
}
const u8 *ref_five(const u8 *at, const u8 *end, const u8 *first)
{
    for (; at < end; at += 4)
        for (u32 i = 0; i < 20; i += 4)
            if (same(at, first + i, 4)) return at;
    return at;
}
const u8 *ag_unpack(), *ag_find_half(), *ag_find_five();
void *all(int i)    /* so that the linker keeps them */
{
    void *const f[] = { ref_half, ref_five, ag_unpack, ag_find_half, ag_find_five };
    return f[i];
}
"""


class Wii:
    def __init__(self, tmp):
        (tmp / "ref.c").write_text(REFERENCE)
        target = ["-target", "powerpc-freestanding-eabi"]
        subprocess.run([ZIG, "cc", *target, "-O3", "-ffreestanding", "-nostdlib", "-static", "-Wl,--image-base=0x80010000",
                        "-Wl,-e,all", "ref.c", ROOT / "nintendont/ppc/unpack.S", ROOT / "nintendont/ppc/ios_scan.S",
                        "-o", "all.elf"], cwd=tmp, check=True)
        self.cpu = Uc(UC_ARCH_PPC, UC_MODE_PPC32 | UC_MODE_BIG_ENDIAN)
        self.cpu.mem_map(0x80000000, 0x1000000)
        with (tmp / "all.elf").open("rb") as f:
            elf = ELFFile(f)
            for s in elf.iter_segments():
                if s["p_type"] == "PT_LOAD":
                    self.cpu.mem_write(s["p_vaddr"], s.data())
            self.names = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
        self.keep = [getattr(P, f"UC_PPC_REG_{i}") for i in range(13, 32)]

    def call(self, name, *args, count=False):
        cpu = self.cpu
        saved = [0x1234 + i for i in range(19)]
        for reg, value in zip(self.keep, saved):
            cpu.reg_write(reg, value)
        cpu.reg_write(P.UC_PPC_REG_1, STACK)
        cpu.reg_write(P.UC_PPC_REG_LR, END)
        for i, value in enumerate(args):
            cpu.reg_write(getattr(P, f"UC_PPC_REG_{3 + i}"), value)
        ran = [0]
        hook = None
        if count:
            def block(cpu, at, size, ran):
                ran[0] += 1
            cpu.ctl_flush_tb()      # what has run before was translated without the hook
            hook = cpu.hook_add(UC_HOOK_CODE, block, ran)
        cpu.emu_start(self.names[name], END)
        if hook is not None:
            cpu.hook_del(hook)
            cpu.ctl_flush_tb()
        assert [cpu.reg_read(r) for r in self.keep] == saved and cpu.reg_read(P.UC_PPC_REG_1) == STACK
        return cpu.reg_read(P.UC_PPC_REG_3), ran[0]


def unpacks(wii, block, data, at=DATA, to=OUT, count=False):
    guard = b"\xa5" * 32
    wii.cpu.mem_write(to - 32, guard + b"\x5a" * len(data) + guard)
    wii.cpu.mem_write(at, block + bytes(4))
    end, ran = wii.call("ag_unpack", to, at, at + len(block), count=count)
    got = bytes(wii.cpu.mem_read(to - 32, len(data) + 64))
    assert end == to + len(data) and got[:32] == guard and got[32:-32] == data
    assert got[-29:] == guard[3:], "more than 3 bytes behind the end"
    return ran


def main():
    rng = random.Random(46)
    with tempfile.TemporaryDirectory() as tmp:
        wii = Wii(Path(tmp))

        cases = [b"", b"a", b"abcd", b"a" * 5000, b"ab" * 3000, b"abc" * 3000, b"abcd" * 3000, b"abcde" * 3000,
                 rng.randbytes(15), rng.randbytes(270), rng.randbytes(2000), bytes(18), bytes(19), bytes(273), bytes(274)]
        for _ in range(250):
            part = bytearray()
            while len(part) < rng.randrange(1, 6000):
                kind = rng.randrange(4)
                if kind == 0 or not part:
                    part += rng.randbytes(rng.choice((1, 2, 3, 14, 15, 16, 40, 300)))
                elif kind == 1:
                    part += part[-rng.randrange(1, 9):] * rng.randrange(1, 90)
                else:
                    a = rng.randrange(len(part))
                    part += part[a:a + rng.randrange(1, 700)]
            cases.append(bytes(part))
        for i, data in enumerate(cases):
            block = pictures.pack(data)
            assert pictures.unpack(block, len(data)) == data
            unpacks(wii, block, data, DATA + i % 4, OUT + i // 4 % 4)

        total = [0, 0]
        for name in pictures.PICTURES:
            png = ROOT / "nintendont/start-menu-data" / (name + ".png")
            if not png.exists():
                continue            # comes from WiiFlow during the build
            packed, data = pictures.picture(png.read_bytes())
            w, h, size = struct.unpack_from(">HHI", packed)
            assert size == len(data) == w * h * 4
            total[0] += size
            total[1] += unpacks(wii, packed[8:-4], data, DATA + 8, count=name != "home_bg")
        print(f"pictures: {total[0]} bytes, {total[1]} PPC instructions without home_bg")

        first = bytes.fromhex("9b054003")
        fives = [bytes.fromhex(x) for x in ("46721c01", "ffff1f20", "0d800000", "684b2b06", "b5f0465f")]
        table = 0x80700000
        wii.cpu.mem_write(table, b"".join(fives))
        wii.cpu.mem_write(table + 32, first)
        word = int.from_bytes(first, "big")
        for k in range(300):
            size = rng.choice((32, 64, 96, 128, 256, 1024))
            noise = bytearray(b"".join(rng.choice((first[:2], first[2:], first[1:3], b"\0\0", b"\xff\xff")) for _ in range(size // 2)))
            if k % 3:
                noise = bytearray(size)
                noise[(at := rng.randrange(0, size, 2)):at + 4] = first
                del noise[size:]
            wii.cpu.mem_write(DATA, bytes(noise) + first * 8)
            got = wii.call("ag_find_half", DATA, DATA + size, word)[0]
            assert got == wii.call("ref_half", DATA, DATA + size, table + 32)[0], (k, size)

            size = rng.randrange(0, 600)
            noise = bytearray(size + 8)
            for _ in range(rng.randrange(3)):
                at = rng.randrange(0, size + 4, rng.choice((1, 4)))
                noise[at:at + 4] = rng.choice(fives)
            wii.cpu.mem_write(DATA, bytes(noise[:size + 4]))
            got = wii.call("ag_find_five", DATA, DATA + size, table)[0]
            assert got == wii.call("ref_five", DATA, DATA + size, table)[0], (k, size)

        size = 0x10000
        wii.cpu.mem_write(DATA, rng.randbytes(size).replace(b"\x9b\x05", b"\0\0"))
        for name, args in (("half", (word, table + 32)), ("five", (table, table))):
            new = wii.call("ag_find_" + name, DATA, DATA + size, args[0], count=True)
            old = wii.call("ref_" + name, DATA, DATA + size, args[1], count=True)
            assert new[0] == old[0] == DATA + size
            print(f"search {name}, 64 KB without a match: C {old[1]}, PPC {new[1]} instructions")
    print("PASS packed pictures and system software searches")


if __name__ == "__main__":
    main()
