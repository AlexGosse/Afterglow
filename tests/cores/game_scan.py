"""Starting Wii and GameCube games: the searches through a game's program, GameScan.S (Wii games) and PatchScan (GameCube
games, on the ARM processor), and FatMap, which finds where a GameCube game lies on the drive."""
from pathlib import Path
import os
import random
import re
import shutil
import struct
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM, UC_ARCH_PPC, UC_MODE_ARM, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32
from unicorn import arm_const as A, ppc_const as P

ROOT = Path(__file__).resolve().parents[2]
ZIG = os.getenv("ZIG", "zig")
DATA, END, TOP, STOP = 0x200000, 0x280000, 0x3F0000, 0x3F8000
BLR = 0x4E800020


class Cpu:
    def __init__(self, tmp, name, target, cpu, sources, arm):
        objects = []
        for source in sources:
            objects.append(tmp / (Path(source).stem + name + ".o"))
            subprocess.run([ZIG, "cc", "-target", target, "-mcpu=" + cpu, "-O2", "-ffreestanding", "-fno-sanitize=all",
                            "-I", tmp, "-c", source, "-o", objects[-1]], check=True)
        out = tmp / (name + ".elf")
        subprocess.run([ZIG, "ld.lld", "-m", "armelfb_linux_eabi" if arm else "elf32ppc", "--image-base=0x100000", "-e", "0",
                        "-o", out, *objects], check=True)
        elf = ELFFile(out.open("rb"))
        self.symbols = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
        self.u = Uc(UC_ARCH_ARM, UC_MODE_ARM | UC_MODE_BIG_ENDIAN) if arm else Uc(UC_ARCH_PPC, UC_MODE_PPC32 | UC_MODE_BIG_ENDIAN)
        if arm:
            self.u.ctl_set_cpu_model(A.UC_CPU_ARM_926)
        self.u.mem_map(0, 0x400000)
        for p in elf.iter_segments():
            if p["p_type"] == "PT_LOAD":
                self.u.mem_write(p["p_vaddr"], p.data())
        get = (lambda n: getattr(A, "UC_ARM_REG_" + n)) if arm else (lambda n: getattr(P, "UC_PPC_REG_" + n))
        self.args = [get(f"R{i}") for i in range(4)] if arm else [get(str(i)) for i in range(3, 9)]
        self.saved = [get(f"R{i}") for i in range(4, 12)] if arm else [get(str(i)) for i in range(13, 32)]
        self.sp, self.lr = get("SP" if arm else "1"), get("LR")

    def call(self, name, *args):
        for reg, value in zip(self.args, args):
            self.u.reg_write(reg, value)
        keep = [0x11110000 + i for i in range(len(self.saved))]
        for reg, value in zip(self.saved, keep):
            self.u.reg_write(reg, value)
        self.u.reg_write(self.sp, TOP)
        self.u.reg_write(self.lr, STOP)
        self.u.emu_start(self.symbols[name], STOP, count=200000000)
        assert [self.u.reg_read(r) for r in self.saved] == keep and self.u.reg_read(self.sp) == TOP, name
        return self.u.reg_read(self.args[0])


def first(start, end, step, test):
    while start < end and not test(start):
        start += step
    return start


def wii(cpu, rng):
    home = [0x9A3F005E, 0x801D0060, 0x3AB50001, 0x3CA0CC01]
    for n in range(400):
        words = [rng.choice([rng.getrandbits(32), 0x60000000, 0, 0x94210000 | rng.getrandbits(16), 0x7C0802A6]) for _ in range(rng.choice([1, 20, 90, 700]))]
        for _ in range(rng.randrange(3)):
            words[rng.randrange(len(words))] = rng.choice(home)
        data = struct.pack(f">{len(words)}I", *words) + bytes(16)
        cpu.u.mem_write(DATA, data)
        at = lambda p, size=4: int.from_bytes(data[p - DATA:p - DATA + size], "big")
        p = DATA + rng.randrange(min(len(words) * 4, 64)) // rng.choice([1, 4]) * rng.choice([1, 4]) % (len(words) * 4)
        end = DATA + len(words) * 4 - rng.choice([0, 0, 1, 2, 3])
        for _ in range(12):
            four = [rng.choice(words + [1, 2]) for _ in range(4)]
            got = cpu.call("GameScan_Two", p, end, *four[:2])
            assert got == first(p, end, 4, lambda q: at(q) in four[:2])
            assert cpu.call("GameScan_Four", p, end, *four) == first(p, end, 4, lambda q: at(q) in four)
            mask = rng.choice([0xFFFF0000, 0xFF1F0000])
            assert cpu.call("GameScan_Mask", p, end, mask, four[0] & mask) == first(p, end, 4, lambda q: at(q) & mask == four[0] & mask)
            p = min(got + 4, end)
        want = [q for q in range(DATA, end & ~3, 4) if at(q) in home or at(q) & 0xFFFF8000 == 0x94218000 and at(q + 4) == 0x7C0802A6]
        got, p = [], DATA
        while (p := cpu.call("GameScan_Home", p, end & ~3)) < end & ~3:
            got.append(p)
            p += 4
        assert got == want
    for n in range(300):
        data = bytes(rng.choice([0, 0, 8, 12, 16, 22, 11, 23, 255]) for _ in range(rng.randrange(1, 200))) + bytes(8)
        cpu.u.mem_write(DATA, data)
        end = DATA + len(data) - 8
        assert cpu.call("GameScan_Filter", DATA, end) == first(DATA, end, 1, lambda q: 12 <= data[q - DATA + 3] <= 22 and not data[q - DATA + 7])
    for n in range(400):
        words = [0x94210000 | 0xFFE0, 0x7C0802A6] + [0x60000000] * (rng.choice([0xBE, 0xBF, 0xC0, 0x33E, 0x33F, 0x400]) + rng.randrange(-1, 2)) + [0] * 2
        for _ in range(rng.randrange(4)):
            words[rng.randrange(2, len(words))] = 0x2800FFFF | rng.randrange(32) << 16
        if rng.random() < .5:
            i = rng.choice([rng.randrange(2, len(words) - 1), 0xBF, 0xC0, 0xC1])
            words[i:i + 2] = [0x9421FF00, 0x7C0802A6]
        cpu.u.mem_write(DATA, struct.pack(f">{len(words)}I", *words))
        last, i, none = len(words) - 2, 2, 0
        while i < last and i < 0x340 and not (words[i] & 0xFFFF8000 == 0x94218000 and words[i + 1] == 0x7C0802A6):
            none += words[i] & 0xFFE0FFFF == 0x2800FFFF
            i += 1
        assert cpu.call("GameScan_Pad", DATA, DATA + last * 4) == (i >= 0xC0 and none >= 2)


def gamecube(cpu, rng):
    source = (ROOT / "nintendont/arm/PatchScan.c").read_text()
    known = [int(w, 16) for w in re.findall(r"\{ (0x[0-9A-F]{8}), [A-Z]+ \}", source)]
    assert len(known) > 30
    cpu.call("PatchScan_Init", 0)
    cpu.call("PatchScan_PiReg", 5)
    low = cpu.symbols["PatchScan_Tables"]
    op = low + 256
    keys = {w & 0xFC00FFFF for w in known} | {0x80000005}

    def stop(words, j):
        w, after = words[j], words[j + 1]
        if w < 0x100:
            return after >> 24 == 2
        key = w & 0xFC00FFFF
        if key == 0x38000000:
            return any(x & 0xFFFF == 0x9E34 for x in words[j + 1:j + 33])
        if key == 0x38000008:
            return w & ~0x00E00000 == 0x38000008
        return w & 0xFFFF == 0x6000 or key in keys
    assert all(stop([w, 0, 0x60009E34], 0) for w in known)
    for n in range(500):
        words = [rng.choice([rng.getrandbits(32), 0x60000000, rng.randrange(256), 0x80010000 | rng.getrandbits(8), 0x02800000,
                             rng.choice([0x38000000, 0x38000008]) | rng.randrange(1024) << 16])
                 for _ in range(rng.choice([2, 30, 500]))]
        for _ in range(rng.randrange(8)):
            words[rng.randrange(len(words))] = rng.choice(known + [0x60009E34, 0x029F0000 | rng.getrandbits(16), 0x800D0005 | rng.randrange(32) << 21,
                                                           0x3C00CC00 | rng.randrange(1024) << 16, 0x029E0000 | rng.getrandbits(18), rng.getrandbits(16) << 16 | 0x6000])
        cpu.u.mem_write(DATA, struct.pack(f">{len(words) + 33}I", *words, 0x02000000, *[0] * 32))
        words += [0x02000000] + [0] * 32
        count = len(words) - 33
        end = DATA + count * 4
        i = 0
        while i < count:
            got = (cpu.call("PatchScan_Next", DATA + i * 4, end, low, op) - DATA) // 4
            want = next((j for j in range(i, count) if words[j] >> 16 == 0x029F or stop(words, j)), count)
            # the word before 0x029F is looked at too, unless the search began behind it
            if want < count and words[want] >> 16 == 0x029F and want > i:
                want -= 1
            assert got == want, (got, want, [hex(w) for w in words[i:i + 20]])
            i = got + 1
        p = DATA
        while p < end:
            got = cpu.call("PatchScan_Lis", p, end)
            assert got == first(p, end, 4, lambda q: words[(q - DATA) // 4] & 0xFC00FFFF == 0x3C00CC00)
            p = got + 4
    lengths = cpu.symbols["PatchScan_Lengths"]
    branches = [0x40800000, 0x41800000, 0x40810000, 0x41820000]
    for n in range(300):
        many = rng.choice([None, 0x80010008, 0x90010008, 0x7C0802A6, 0x38600000, 0x48000001, 0x48000000])
        words = [many if many and rng.random() < .98 else rng.choice([rng.getrandbits(32), rng.choice(branches) | rng.randrange(65536),
                 rng.randrange(0x7C, 0x98) << 24, 0x48000000 | rng.getrandbits(26), rng.choice([0x38, 0x3C, 0x40, 0x41]) << 24 | rng.randrange(1 << 18)])
                 for _ in range(rng.choice([5, 100, 1900]))]
        words = [0 if w == BLR else w for w in words] + [BLR, 0, 0]
        length = (len(words) - rng.choice([1, 2, 3, 4])) * 4
        cpu.u.mem_write(DATA, struct.pack(f">{len(words)}I", *words))
        cpu.u.mem_write(END, b"\xFF" * 48)
        cpu.call("MPattern", DATA, length, END)
        loads = stores = calls = branch = moves = i = 0
        while i <= length:
            w = words[i // 4]
            calls += w & 0xFC000003 == 0x48000001
            branch += w & 0xFC000003 == 0x48000000 or w & 0xFFFF0000 in branches
            loads += w & 0xFC000000 == 0x80000000 or w >> 24 in (0x38, 0x3C)
            stores += w & 0xFC000000 in (0x90000000, 0x94000000)
            moves += w >> 24 == 0x7C
            if w == BLR:
                break
            i += 4
        pattern = struct.unpack(">12I", cpu.u.mem_read(END, 48))
        assert pattern == (i, loads, stores, calls, branch, moves, *[0] * 6), (pattern, i, loads, stores, calls, branch, moves)
        # no function that is looked for may be passed over
        cpu.call("PatchScan_Init", 0)
        cpu.u.mem_write(DATA, struct.pack(f">{len(words)}I", *words))
        words_in = words.index(BLR)
        if words_in < 2048:
            assert not cpu.call("PatchScan_Length", DATA, 6128, lengths)
            cpu.call("PatchScan_Add", END, 1)
            assert cpu.call("PatchScan_Length", DATA, 6128, lengths) == (i == words_in * 4 <= 6128)
            assert not words_in or not cpu.call("PatchScan_Length", DATA, words_in * 4 - 4, lengths)
        assert cpu.call("PatchScan_Known", END) & 0xFF == 1


STUBS = {
    "ff_utf8.h": """typedef unsigned char BYTE; typedef unsigned short WORD; typedef u32 DWORD;
#define FS_FAT32 3
typedef struct { u32 fs_type, wflag, ssize, n_fatent, fatbase, drv; } FATFS;
typedef struct { struct { FATFS *fs; u32 sclust; } obj; u32 *cltbl; } FIL;
""",
    "diskio.h": """enum { RES_OK, RES_ERROR };
static u32 Reads, FailAt;
static inline int disk_read(u32 drv, BYTE *to, u32 sector, u32 count) {
	if (++Reads == FailAt || sector < 100 || (sector - 100 + count) * 512 > 0x40000) return RES_ERROR;
	u32 i; for (i = 0; i < count * 128; i++) ((volatile u32*)to)[i] = ((u32*)0x200000 + (sector - 100) * 128)[i];
	return RES_OK; }
u32 Test(FIL *f, u32 fail, u32 heap);
""",
    "syscalls.h": """static u32 Heap, Heaps, NoHeap;
static inline void *heap_alloc(int h, u32 size) { u32 p = Heap; if (++Heaps == NoHeap) return 0; Heap += (size + 31) & ~31; return (void*)p; }
static inline void *heap_alloc_aligned(int h, u32 size, u32 align) { return heap_alloc(h, size); }
""",
    "alloc.h": "static inline void free(void *p) {}\n",
}


def fatmap(cpu, rng):
    """Chains of clusters in up to 2,500 pieces, some of them damaged, against a walk from entry to entry."""
    fs, file = 0x360000, 0x360100
    asked = 0
    for n in range(500):
        size = rng.choice([20, 300, 5000, 30000])
        pieces = rng.choice([1, 2, 5, 50, 2500 if size == 30000 else 9])
        fat = [i + 1 if rng.random() < .7 else rng.choice([0, rng.getrandbits(32)]) for i in range(size)]
        cuts = sorted(rng.sample(range(2, size), min(2 * pieces, (size - 2) // 2 * 2)))
        parts = list(zip(cuts[::2], cuts[1::2]))
        if n % 3:
            rng.shuffle(parts)
        for (a, b), after in zip(parts, parts[1:] + [None]):
            fat[a:b] = [*range(a + 1, b), after[0] if after else rng.choice([0x0FFFFFF8, 0x0FFFFFFF])]
        chain = rng.randrange(2, size)
        fat[chain] |= rng.choice([0, 0xF0000000])   # these four bits don't count
        if n % 10 == 0:
            fat[rng.choice(parts)[0]] = rng.choice([0, 1, parts[0][0], rng.randrange(size)])
        want, at, seen = [], parts[0][0], set()
        while want is not None and at < size:
            if at < 2 or at in seen:
                want = None     # damaged, or it goes round in circles
                break
            seen.add(at)
            if want and want[-2] + want[-1] == at:
                want[-2] += 1
            else:
                want += [1, at]
            at = fat[at] & 0x0FFFFFFF
        cpu.u.mem_write(DATA, struct.pack(f"<{size}I", *fat))
        cpu.u.mem_write(fs, struct.pack(">6I", 3, 0, 512, size, 100, 0))
        cpu.u.mem_write(file, struct.pack(">3I", fs, parts[0][0], 0))
        fail, full = rng.choice([(0, 0)] * 8 + [(1, 0), (0, 1), (0, 2)])
        good = cpu.call("Test", file, fail, full) & 0xFF
        table = int.from_bytes(cpu.u.mem_read(file + 8, 4), "big")
        if fail or full or want is None or len(want) + 2 > 4094:
            assert not good and not table
            continue
        assert good
        want = [len(want) + 2, *want, 0]
        assert list(struct.unpack(f">{len(want)}I", cpu.u.mem_read(table, len(want) * 4))) == want
        asked += 1
    assert asked > 300


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    (tmp / "global.h").write_text("typedef unsigned int u32; typedef unsigned char u8; typedef _Bool bool;\n#define false 0\n#define true 1\n")
    (tmp / "Patch.h").write_text("typedef struct { u32 Length, Loads, Stores, FCalls, Branch, Moves, Rest[6]; } FuncPattern;\n")
    (tmp / "string.h").write_text("static inline void *memset(void *p, int c, __SIZE_TYPE__ n) { volatile unsigned char *b = p; while (n--) *b++ = c; return p; }\n")
    for name, text in STUBS.items():
        (tmp / name).write_text(text)
    (tmp / "global.h").open("a").write("#define NULL ((void*)0)\n")
    (tmp / "string.h").open("a").write("static inline void *memcpy(void *p, const void *q, __SIZE_TYPE__ n) { volatile unsigned char *b = p; const unsigned char *c = q; while (n--) *b++ = *c++; return p; }\n")
    wii(Cpu(tmp, "wii", "powerpc-freestanding-eabi", "750", [ROOT / "nintendont/booter/GameScan.S"], False), random.Random(1))
    arm = ROOT / "nintendont/arm"
    gamecube(Cpu(tmp, "gamecube", "armeb-freestanding-eabi", "arm926ej_s", [arm / "PatchScanAsm.S", arm / "PatchScan.c"], True), random.Random(2))
    shutil.copy(arm / "FatMap.h", tmp)
    (tmp / "Test.c").write_text(f'#include "{arm / "FatMap.c"}"\n'
                                "u32 Test(FIL *f, u32 fail, u32 heap) { Reads = Heaps = 0; FailAt = fail; NoHeap = heap; Heap = 0x300000; return FatMap(f); }\n"
                                "u32 __aeabi_uidiv(u32 a, u32 b) { u32 q = 0; int i; for (i = 31; i >= 0; i--) if (a >> i >= b) { a -= b << i; q |= 1u << i; } return q; }\n")
    fatmap(Cpu(tmp, "fatmap", "armeb-freestanding-eabi", "arm926ej_s", [arm / "FatMapAsm.S", tmp / "Test.c"], True), random.Random(3))
print("Searches through Wii and GameCube programs and FAT32 tables match")
