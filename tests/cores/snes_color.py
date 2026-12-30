"""Compare the actual SNES scanline and field routines, compiled both ways for PPC.
Requirements: Zig cc, pyelftools, unicorn. Set ZIG for a non-default compiler path.
"""
from itertools import product
import os
from pathlib import Path
from random import Random
from struct import pack, unpack
import subprocess
from tempfile import TemporaryDirectory

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_PPC32, UC_MODE_BIG_ENDIAN, UC_HOOK_BLOCK
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_PC, UC_PPC_REG_LR, UC_PPC_REG_CR

SNES = Path(__file__).resolve().parents[2] / "nintendont/cores/snes"
ZIG = os.environ.get("ZIG", "zig")
OUTPUT, STACK, STOP = 0x300020, 0x4f0000, 0x4ff000
PAD = b"\xa5" * 32
WRAPPERS = """
#include "engine.c"
const void *inputs[] = {AT(V.pix[0]), AT(V.pix[1]), AT(V.lay), AT(V.win[5]), V.pal, V.wide};
void math(U16 *to, U32 flags, U32 which, U32 fixed)
{
    const U32 sel = flags & 1 ? 2 : 0;
    P.fixed = fixed;
    R(31) = (flags & 6) << 5;
    DISPATCH
}
void slow(U16 *to, U32 config, U32 fixed, U32 win)
{
    P.fixed = fixed;
    V.winAny[5] = win;
    R(30) = config >> 8;
    R(31) = config;
    slowLine(to, !!(config & 0x20000), !!(config & 0x10000));
}
void dim(U16 *to, U32 w, U32 bright) { dimLine(to, w, bright); }
void finish(U16 *to, U32 flags)
{
    V.out = to;
    P.overscan = flags & 1;
    P.interlace = flags >> 1 & 1;
    P.odd = flags >> 2 & 1;
    V.anyWide = !!(flags & 8);
    ppu_finish((int*)(to+480*512), (int*)(to+480*512+2));
}
void swap(U16 *to)
{
    U32 i;
    for (i = 0; i < 65536; ++i)
        to[i] = turn(i);
}
"""


def build(tmp, portable):
    ppu = (SNES / "ppu.c").read_text()
    dispatch = ppu[ppu.index("switch ((sel & 2)"):ppu.index("\n\t}\nbrightness:")]
    return build_ppu(tmp, portable, WRAPPERS.replace("DISPATCH", dispatch), "color.S",
                     ("math", "slow", "dim", "finish", "swap"), "ag_snes_math")


def build_ppu(tmp, portable, code, asm, entries, required, *, roundtrip=False):
    src = tmp / "wrappers.c"
    src.write_text(code)
    objects = []
    files = [src]
    if not portable:
        files.extend(SNES / name for name in asm.split())
    for file in files:
        obj = tmp / (file.stem + ".o")
        target = [ZIG, "cc", "-target", "powerpc-linux-musl"]
        flags = ["-fno-pic", "-DHW_RVL", "-std=gnu11", "-I", str(SNES), "-ffreestanding",
                 "-ffunction-sections", "-fdata-sections", "-fno-stack-protector",
                 "-fno-strict-aliasing", "-O3"]
        if portable:
            flags.append("-DAFTERGLOW_PORTABLE")
        if roundtrip and file == src:
            listing = tmp / "compiler.s"
            subprocess.run([*target, *flags, "-S", str(file), "-o", str(listing)], check=True)
            file = listing
            flags = ["-fno-pic"]
        subprocess.run([*target, *flags, "-c", str(file), "-o", str(obj)], check=True)
        objects.append(str(obj))
    exe = tmp / "test.elf"
    subprocess.run([ZIG, "ld.lld", "-m", "elf32ppc", "-Ttext=0x100000", "--gc-sections",
                    "-e", entries[0], *("-u" + name for name in entries[1:]),
                    "-u", "inputs", *objects, "-o", str(exe)], check=True)
    u = Uc(UC_ARCH_PPC, UC_MODE_PPC32 | UC_MODE_BIG_ENDIAN)
    u.mem_map(0x10000, 0x500000)
    with exe.open("rb") as f:
        elf = ELFFile(f)
        for s in elf.iter_sections():
            if s["sh_flags"] & 2 and s.data_size:
                assert s["sh_addr"] + s.data_size < OUTPUT - 32
                u.mem_write(s["sh_addr"], s.data())
        table = elf.get_section_by_name(".symtab")
        names = {s.name: s["st_value"] for s in table.iter_symbols()}
        size = table.get_symbol_by_name("inputs")[0]["st_size"]
    assert (required in names) != portable
    return u, names, unpack(f">{size//4}I", u.mem_read(names["inputs"], size))


def run(state, name, args, data, inputs, count, mutable=()):
    u, symbols, ptrs = state
    assert len(ptrs) >= len(inputs)
    for addr, buf in zip(ptrs, inputs):
        u.mem_write(addr, buf)
    u.mem_write(OUTPUT - 32, PAD + data + PAD)
    u.reg_write(UC_PPC_REG_0 + 1, STACK)
    u.reg_write(UC_PPC_REG_LR, STOP)
    u.reg_write(UC_PPC_REG_CR, 0x005a5000)
    for i in range(13, 32):
        u.reg_write(UC_PPC_REG_0 + i, 0x600 + i)
    for i, arg in enumerate((OUTPUT, *args), 3):
        u.reg_write(UC_PPC_REG_0 + i, arg)
    blocks = []
    if count:
        hook = u.hook_add(UC_HOOK_BLOCK, lambda cpu, addr, n, user: blocks.append(n // 4))
        u.ctl_flush_tb()
    u.emu_start(symbols[name], STOP, count=3000000)
    if count:
        u.hook_del(hook)
        u.ctl_flush_tb()
    assert u.reg_read(UC_PPC_REG_PC) == STOP and u.reg_read(UC_PPC_REG_0 + 1) == STACK
    assert u.reg_read(UC_PPC_REG_CR) & 0x00fff000 == 0x005a5000
    for i in range(13, 32):
        assert u.reg_read(UC_PPC_REG_0 + i) == 0x600 + i
    result = u.mem_read(OUTPUT, len(data))
    for i, (addr, buf) in enumerate(zip(ptrs, inputs)):
        if i in mutable:
            result.extend(u.mem_read(addr, len(buf)))
        else:
            assert u.mem_read(addr, len(buf)) == buf
    assert u.mem_read(OUTPUT-32, 32) == PAD and u.mem_read(OUTPUT + len(data), 32) == PAD
    return result, sum(blocks)


def main():
    with TemporaryDirectory() as tmp:
        kernels = [build(Path(tmp), portable) for portable in (True, False)]
    rng = Random(38)
    tests = 0

    def compare(name, args, data, inputs=(), count=False):
        nonlocal tests
        calls = [run(k, name, args, data, inputs, count) for k in kernels]
        a, b = calls[0][0], calls[1][0]
        if a != b:
            i = next(i for i in range(len(a)) if a[i] != b[i])
            raise AssertionError((name, args, i, a[i:i+8], b[i:i+8]))
        if count:
            print(f"{name} {args} PPC instructions: C {calls[0][1]}, asm {calls[1][1]}")
        tests += 1

    compare("swap", (), bytes(65536*2))
    palette = pack(">256H", 0x7c1f, 0, 32767, *(rng.randrange(32768) for _ in range(253)))
    for mode in range(8):
        for mask in (0, 1, 0x15, 0x3f):
            for sub in (bytes(256), rng.randbytes(256)):
                inputs = [rng.randbytes(256), sub, bytes(1 << (i % 6) for i in range(256)),
                          bytes(256), palette]
                compare("math", (mode, mask, rng.randrange(32768)), bytes(512), inputs,
                        mode == 3 and mask == 0x15 and sub[0] != 0)
    for wide, direct, sub, win, black, none, op in product(range(2), range(2), range(2),
                                                         range(2), range(4), range(4), range(4)):
        config = (wide << 17 | direct << 16 | black << 14 | none << 12 | sub << 9
                  | op << 6 | 0x17)
        inputs = [bytes(range(256)), bytes([0, 1, 2, 0]) * 64, bytes([1, 2, 8, 1]) * 64,
                  bytes([0, 0, 1, 255]) * 64, palette]
        compare("slow", (config, rng.randrange(32768), win), bytes(512 << wide), inputs,
                config == 0x392d7 and win)
    # Exercise every direct index on the direct-colour layer, plus
    # irregular masks and window patterns that defeat four-dot runs.
    compare("slow", (0x10000, 0, 0), bytes(512),
            [bytes(range(256)), bytes(256), b"\x01" * 256, bytes(256), palette])
    for mode in range(8):
        for mask in (2, 4, 8, 16, 32, 0x3f):
            inputs = [rng.randbytes(256) for _ in range(4)] + [palette]
            compare("math", (mode, mask, 32767), bytes(512), inputs)
            config = rng.randrange(0x40000)
            compare("slow", (config, 32767, 1), bytes(512 << (config >> 17)), inputs)
    for level in range(16):
        for width in (256, 512):
            compare("dim", (width, level), rng.randbytes(width * 2), count=level == 7 and width == 512)
    frame = rng.randbytes(480 * 1024 + 8)
    for flags in range(16):
        inputs = [bytes(1)] * 5 + [bytes([0, 1, 2, 0]) * 60]
        compare("finish", (flags,), frame, inputs, count=flags == 8)
    print(f"PASS: {tests} SNES color, brightness and field comparisons with ABI and buffer checks.")


if __name__ == "__main__":
    main()
