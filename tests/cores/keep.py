"""What the menu leaves in memory for Nintendont: IOS 58's kernel and the font. Damage of any kind must be noticed."""
from pathlib import Path
import os
import random
import struct
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32
from unicorn import ppc_const as P

ROOT = Path(__file__).resolve().parents[2]
ZIG = os.getenv("ZIG", "zig")
NOTE, DATA, TOP = 0x92B70000, 0x92B70040, 0x92E80000
FONT, FONT_SIZE, FONT_NOTE = 0x93100000, 0x50000, 0x93150000
FROM, TO, SHA, SIZE, STACK, STOP = 0x91000000, 0x91800000, 0x80200000, 0x80200100, 0x803F0000, 0x80000100
MAP, ENTRY = 0x80300000, 0x80200200
HEADERS = {
    "gctypes.h": "typedef unsigned int u32; typedef unsigned char u8; typedef _Bool bool;\n#define true 1\n#define false 0\n",
    "stddef.h": "#define offsetof __builtin_offsetof\ntypedef __SIZE_TYPE__ size_t;\n",
    "string.h": "void *memcpy(void *, const void *, __SIZE_TYPE__); void *memset(void *, int, __SIZE_TYPE__); int memcmp(const void *, const void *, __SIZE_TYPE__);\n",
    "ogc/cache.h": '#include "gctypes.h"\nstatic inline void DCFlushRange(void *p, u32 n) {}\nstatic inline void DCInvalidateRange(void *p, u32 n) {}\n',
    "ogc/ipc.h": "int IOS_Read(int fd, void *to, int size);\n",
    "test.c": """#include "keep.h"
u32 ag_ahead_sum(const void *data, u32 size);
void *memcpy(void *t, const void *f, __SIZE_TYPE__ n) { volatile u8 *a = t; const u8 *b = f; while (n--) *a++ = *b++; return t; }
void *memset(void *t, int c, __SIZE_TYPE__ n) { volatile u8 *a = t; while (n--) *a++ = c; return t; }
int memcmp(const void *x, const void *y, __SIZE_TYPE__ n) { const u8 *a = x, *b = y; for (; n--; a++, b++) if (*a != *b) return *a - *b; return 0; }
/* fd is the size of the file, and 0x802FFFFC says how far it has been read */
int IOS_Read(int fd, void *to, int size) {
	u32 *at = (u32*)0x802FFFFC;
	if (size > fd - *at) size = fd - *at;
	memcpy(to, (u8*)0x80300000 + *at, size); *at += size; return size; }
void *all(int i) { void *const f[] = { KeepIOS_Take, KeepIOS_Leave, KeepIOS_Find, KeepFont_Good, KeepFont_Leave, ag_clear, ag_ahead_sum }; return f[i]; }
""",
}


class Wii:
    def __init__(self, tmp):
        for name, text in HEADERS.items():
            (tmp / name).parent.mkdir(exist_ok=True)
            (tmp / name).write_text(text)
        parts = ROOT / "nintendont/loader-parts"
        subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi", "-mcpu=750", "-O2", "-ffreestanding", "-nostdlib", "-static",
                        "-fno-sanitize=all", "-fno-builtin", "-I.", "-I", parts, "-Wl,--image-base=0x80010000", "-Wl,-e,all",
                        "test.c", parts / "keep.c", ROOT / "nintendont/ppc/keep_copy.S", "-o", "all.elf"], cwd=tmp, check=True)
        self.u = Uc(UC_ARCH_PPC, UC_MODE_PPC32 | UC_MODE_BIG_ENDIAN)
        self.u.mem_map(0x80000000, 0x400000)
        self.u.mem_map(0x91000000, 0x2200000)
        with (tmp / "all.elf").open("rb") as f:
            elf = ELFFile(f)
            for s in elf.iter_segments():
                if s["p_type"] == "PT_LOAD":
                    self.u.mem_write(s["p_vaddr"], s.data())
            self.names = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
        self.saved = [getattr(P, f"UC_PPC_REG_{i}") for i in range(13, 32)]

    def call(self, name, *args):
        keep = [0x1111 * i for i in range(19)]
        for reg, value in zip(self.saved, keep):
            self.u.reg_write(reg, value)
        for i, value in enumerate(args):
            self.u.reg_write(getattr(P, f"UC_PPC_REG_{3 + i}"), value)
        self.u.reg_write(P.UC_PPC_REG_1, STACK)
        self.u.reg_write(P.UC_PPC_REG_LR, STOP)
        self.u.emu_start(self.names[name], STOP)
        assert [self.u.reg_read(r) for r in self.saved] == keep and self.u.reg_read(P.UC_PPC_REG_1) == STACK, name
        return self.u.reg_read(P.UC_PPC_REG_3) & 0xFF


def damage(wii, rng, start, size):
    at = start + rng.randrange(size)
    old = wii.u.mem_read(at, 1)[0]
    wii.u.mem_write(at, bytes([old ^ 1 << rng.randrange(8)]))
    return at, old


def swap(wii, rng, start, size):
    """Two words in each other's place: a plain sum would miss that."""
    a, b = (start + rng.randrange(size // 4) * 4 for _ in range(2))
    one, two = bytes(wii.u.mem_read(a, 4)), bytes(wii.u.mem_read(b, 4))
    wii.u.mem_write(a, two)
    wii.u.mem_write(b, one)
    return one != two, lambda: (wii.u.mem_write(a, one), wii.u.mem_write(b, two))


def system(wii, rng):
    sha = rng.randbytes(20)
    wii.u.mem_write(SHA, sha)
    take = lambda version=7: wii.call("KeepIOS_Take", SHA, version, TO, SIZE)
    assert not take(), "nothing was left yet"
    for size in [1, 31, 32, 33, 5000, 0x40000 + 12, TOP - DATA]:
        data = rng.randbytes(size)
        wii.u.mem_write(FROM, data)
        wii.u.mem_write(TO, bytes(size + 64))
        wii.u.mem_write(DATA - 0x80, b"\x55" * 64)
        wii.u.mem_write(TOP, b"\x55" * 64)
        wii.call("KeepIOS_Leave", SHA, 7, FROM, size)
        assert wii.u.mem_read(TOP, 64) == b"\x55" * 64 == wii.u.mem_read(DATA - 0x80, 64), "wrote outside its place"
        assert take() and wii.u.mem_read(SIZE, 4) == struct.pack(">I", size) and wii.u.mem_read(TO, size) == data
        assert wii.u.mem_read(TO + (size + 31) // 32 * 32, 32) == bytes(32), "wrote behind the end"
        if size > 0x50000:
            continue
        assert not take(8), "another version"
        for _ in range(20):
            for where, much in ((DATA, size), (NOTE, 44), (SHA, 20)):
                at, old = damage(wii, rng, where, much)
                assert not take()
                wii.u.mem_write(at, bytes([old]))
            if size > 32:
                differ, undo = swap(wii, rng, DATA, size)
                assert take() != differ
                undo()
        assert take()
    before = bytes(wii.u.mem_read(NOTE, 64))
    wii.call("KeepIOS_Leave", SHA, 7, FROM, TOP - DATA + 1)
    wii.call("KeepIOS_Leave", SHA, 7, FROM, 0)
    assert wii.u.mem_read(NOTE, 64) == before, "too large, or nothing"


def font(wii, rng):
    assert not wii.call("KeepFont_Good")
    data = rng.randbytes(FONT_SIZE)
    wii.u.mem_write(FONT, data)
    wii.call("KeepFont_Leave")
    assert wii.call("KeepFont_Good") and wii.u.mem_read(FONT, FONT_SIZE) == data
    for _ in range(40):
        for where, much in ((FONT, FONT_SIZE), (FONT_NOTE, 44)):
            at, old = damage(wii, rng, where, much)
            assert not wii.call("KeepFont_Good")
            wii.u.mem_write(at, bytes([old]))
    assert wii.call("KeepFont_Good")


def content_map(wii, rng):
    for n in range(120):
        entries = [rng.randbytes(0x1C) for _ in range(rng.choice([0, 1, 63, 64, 65, 128, 200]))]
        wii.u.mem_write(MAP, b"".join(entries))
        wanted = rng.choice(entries + [bytes(0x1C)])
        wii.u.mem_write(SHA, wanted[8:])
        wii.u.mem_write(ENTRY, b"\x55" * 32)
        wii.u.mem_write(MAP - 4, bytes(4))
        found = wii.call("KeepIOS_Find", len(entries) * 0x1C, SHA, ENTRY)
        assert found == (wanted in entries)
        assert wii.u.mem_read(ENTRY, 32) == (wanted + b"\x55" * 4 if found else b"\x55" * 32)


def ahead(wii, rng):
    """AheadDataSum() of Ahead.h, over a game's start that the menu read."""
    for size in [0, 32, 64, 96, 4096, 0x9C40, *(rng.randrange(1, 900) * 32 for _ in range(30))]:
        data = rng.randbytes(size)
        wii.u.mem_write(FROM, data + rng.randbytes(64))
        total = size
        for line in struct.iter_unpack(">8I", data):
            total = ((total << 1 | total >> 31) & 0xFFFFFFFF)
            word = 0
            for w in line:
                word ^= w
            total = (total + word) & 0xFFFFFFFF
        wii.call("ag_ahead_sum", FROM, size)
        assert wii.u.reg_read(P.UC_PPC_REG_3) == total, size


with tempfile.TemporaryDirectory() as tmp:
    wii = Wii(Path(tmp))
    system(wii, random.Random(1))
    font(wii, random.Random(2))
    content_map(wii, random.Random(3))
    ahead(wii, random.Random(4))
    wii.u.mem_write(FROM, b"\xFF" * 0x1000)
    wii.call("ag_clear", FROM + 32, 0x1000 - 64)
    assert wii.u.mem_read(FROM, 0x1000) == b"\xFF" * 32 + bytes(0x1000 - 64) + b"\xFF" * 32
print("What the menu leaves for Nintendont arrives whole or not at all")
