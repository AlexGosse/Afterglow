"""Execute the N64 cartridge implementation and its C reference on big-endian PPC."""
import os
from pathlib import Path
import random
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32, UC_HOOK_CODE
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_PC, UC_PPC_REG_LR

ROOT = Path(__file__).resolve().parents[2]
CORE = ROOT / "nintendont/cores/n64"
ZIG = os.getenv("ZIG", "zig")
STOP, STACK = 0x1ff000, 0x2fff00
DST, ROM = 0x300020, 0x400000
PAGE = 65536
KEEP = 256 * PAGE
PRELOAD = 17 * PAGE
GUARD = b"\xcc" * 32
HEADERS = (bytes.fromhex("80371240"), bytes.fromhex("37804012"), bytes.fromhex("40123780"))


def build(tmp):
    src = (CORE / "n64.c").read_text()
    defs = src[src.index("#define PIECE"):src.index("static bool has(")]
    init = src[src.index("int i;\n\tconst u32 first ="):src.index("#endif\n\tmemcpy(&ROM_HEADER")]
    c = """
typedef unsigned char u8;
typedef signed short s16;
typedef unsigned int u32;
typedef _Bool bool;
#define true 1
#define false 0
#define ATTRIBUTE_ALIGN(n) __attribute__((aligned(n)))
#define AFTERGLOW_PORTABLE
#define CORE_N64_KEEP 0x1000000
#define CORE_N64_PRELOAD 0x110000
#define ROMCache_pointer ref_pointer
#define ROMCache_read ref_read
int rom_length;
extern bool Core_Read(u32, void *, u32);
extern void *memset(void *, int, u32);
extern void *memcpy(void *, const void *, u32);
""" + defs + """
int ref_init(u8 *file, u32 size) {
    const char *name = 0;
""" + init + """
    return 1;
}
"""
    (tmp / "reference.c").write_text(c)
    (tmp / "services.S").write_text(
        ".text\n.globl Core_Read,memset,memcpy\nCore_Read: blr\nmemset: blr\nmemcpy: blr\n")
    paths = (tmp / "reference.c", tmp / "services.S", CORE / "cartridge.S", CORE / "rom_order.S")
    for i, path in enumerate(paths):
        subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi", "-ffreestanding",
                        "-O3", "-c", path, "-o", f"{i}.o"], cwd=tmp, check=True)
    subprocess.run([ZIG, "ld.lld", "-m", "elf32ppc", "-Ttext=0x100000", "-e", "ag_cart_init",
                    "0.o", "1.o", "2.o", "3.o", "-o", "test.elf"], cwd=tmp, check=True)


class Cartridge:
    limits = {"timeout": 10_000_000}

    def __init__(self, tmp, reference, image):
        self.cpu = cpu = Uc(UC_ARCH_PPC, UC_MODE_BIG_ENDIAN | UC_MODE_PPC32)
        self.image, self.reads = image, []
        self.fail = None
        self.symbols = (("ref_init", "ref_pointer", "ref_read") if reference else
                        ("ag_cart_init", "ROMCache_pointer", "ROMCache_read"))
        cpu.mem_map(0x10000, ROM + KEEP - 0x10000)
        with (tmp / "test.elf").open("rb") as f:
            elf = ELFFile(f)
            for sec in elf.iter_sections():
                if sec["sh_flags"] & 2 and sec.data_size:
                    assert sec["sh_addr"] + sec.data_size < STOP
                    cpu.mem_write(sec["sh_addr"], sec.data())
            self.sym = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
        for name in ("Core_Read", "memset", "memcpy"):
            addr = self.sym[name]
            cpu.hook_add(UC_HOOK_CODE, self.service, name, begin=addr, end=addr)

    def service(self, cpu, addr, width, name):
        a, b, size = (cpu.reg_read(UC_PPC_REG_0 + i) for i in (3, 4, 5))
        assert size <= 3 * PAGE
        if name == "Core_Read":
            self.reads.append((a, size))
            assert a + size <= len(self.image)
            assert ROM <= b and b + size <= ROM + KEEP
            cpu.mem_write(b, self.image[a:a+size] if a != self.fail else b"\x57"*size)
            cpu.reg_write(UC_PPC_REG_0+3, int(a != self.fail))
        elif size:
            cpu.mem_write(a, bytes(cpu.mem_read(b, size)) if name == "memcpy" else bytes([b & 255])*size)
        # Do not let code accidentally rely on volatile registers surviving a call.
        for r in range(4, 13):
            cpu.reg_write(UC_PPC_REG_0+r, 0x12340000+r)

    def call(self, function, *args):
        cpu = self.cpu
        cpu.reg_write(UC_PPC_REG_LR, STOP)
        cpu.reg_write(UC_PPC_REG_0+1, STACK)
        for i in range(14, 32):
            cpu.reg_write(UC_PPC_REG_0+i, 0x56780000+i)
        for i, value in enumerate(args, 3):
            cpu.reg_write(UC_PPC_REG_0+i, value)
        cpu.emu_start(self.sym[self.symbols[function]], STOP, **self.limits)
        assert cpu.reg_read(UC_PPC_REG_PC) == STOP
        assert cpu.reg_read(UC_PPC_REG_0+1) == STACK
        for i in range(14, 32):
            assert cpu.reg_read(UC_PPC_REG_0+i) == 0x56780000+i
        return cpu.reg_read(UC_PPC_REG_0+3)

    def start(self, size):
        self.cpu.mem_write(ROM, self.image[:min(size, PRELOAD)])
        return self.call(0, ROM, size)

    def read(self, at, n):
        self.cpu.mem_write(DST-32, GUARD + b"\xfa"*n + GUARD)
        self.call(2, DST, at, n)
        result = self.cpu.mem_read(DST-32, n+64)
        assert result[:32] == GUARD and result[-32:] == GUARD
        return result[32:-32]


def main():
    rng = random.Random(44)
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        build(tmp)
        data = rng.randbytes(KEEP + 4*PAGE + 87)
        for mode, header in enumerate(HEADERS):
            image = header + data[4:]
            ref, asm = (Cartridge(tmp, flag, image) for flag in (True, False))
            for size in (4095, 4096, PRELOAD, PRELOAD+1, 3*PAGE*16+5, KEEP if mode == 0 else 0x4000001, len(data)):
                for cart in (ref, asm):
                    assert cart.start(size) == (4096 <= size <= 0x4000000)
                if not 4096 <= size <= 0x4000000:
                    continue
                for at, n in [(0, 64), (size-36, 84), (size, 16), (0xffffffff, 16), (1, 0)]:
                    assert ref.read(at, n) == asm.read(at, n)
                ref.reads, asm.reads = [], []
                if size <= PRELOAD:
                    continue
                if size <= KEEP:
                    # Every piece has its own place and is asked for once.
                    for i in rng.sample(range((size+PAGE-1)//PAGE), (size+PAGE-1)//PAGE)*2:
                        a, b = ref.call(1, i*PAGE), asm.call(1, i*PAGE)
                        assert a == b == ROM + i*PAGE
                        assert ref.cpu.mem_read(a, PAGE) == asm.cpu.mem_read(b, PAGE)
                    assert ref.reads == asm.reads and len(asm.reads) == len(set(asm.reads))
                    continue
                for at in [PRELOAD-7, PRELOAD, size-1, size, 0xffffffff]:
                    a, b = ref.call(1, at), asm.call(1, at)
                    assert ref.cpu.mem_read(a, 1) == asm.cpu.mem_read(b, 1)
                    if at < size:
                        assert a == b
                assert ref.read(PRELOAD-13, PAGE*2+97) == asm.read(PRELOAD-13, PAGE*2+97)
                ref.fail = asm.fail = 100*PAGE
                assert ref.read(ref.fail, 32) == asm.read(asm.fail, 32) == bytes(32)
                if mode == 0:
                    for i in [*range(17, 260), *range(16), *range(249, 260)]:
                        assert ref.call(1, i*PAGE+32) == asm.call(1, i*PAGE+32)
                    assert len(asm.reads) > 192
                assert ref.reads == asm.reads
                assert ref.cpu.mem_read(ROM, KEEP) == asm.cpu.mem_read(ROM, KEEP)
            asm.image = bytes(4096)
            assert not asm.start(4096)
    print("PASS N64 cartridge validation, 3 orders, resident and streamed reads, evictions, failed reads and ABI")


if __name__ == "__main__":
    main()
