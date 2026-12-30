"""Compare all three RSP audio ABIs with portable HLE on emulated big-endian PPC.

Run valid lists with the real mixer first, then record arguments at mixer
entry for arbitrary commands without dereferencing invalid synthetic addresses.
"""
from pathlib import Path
import random
import struct
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32, UC_HOOK_CODE
from unicorn.ppc_const import UC_PPC_REG_MSR, UC_PPC_REG_0
from nes_engine import BASE, STOP, COEF, DST, DELTA, invoke
from n64 import CORE, ZIG

ENTRIES = ["alist_process_audio" + suffix for suffix in ("", "_ge", "_bc")]
CALLS = {"alist_" + op: n for op, n in (
    ("adpcm", 10), ("clear", 3), ("envmix_exp", 15), ("envmix_ge", 15),
    ("load", 4), ("resample", 8), ("save", 4), ("move", 4), ("mix", 5),
    ("interleave", 5), ("polef", 8))}
CALLS["load_u16"] = 4


def build(tmp, portable):
    sources = [CORE / "rsp_hle" / name for name in ("alist_audio.c", "alist.c", "audio.c", "memory.c")]
    sources.extend([CORE / "mixer.S", CORE / "residuals.S", CORE / "audio_commands.S", tmp / "support.c"])
    objects = []
    for path in sources:
        objects.append(path.name + ".o")
        subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi", "-ffreestanding",
                        "-ffunction-sections", "-O3", "-I.", "-I", CORE / "rsp_hle", "-D_BIG_ENDIAN=1",
                        *(["-DAFTERGLOW_PORTABLE"] if portable else []),
                        "-c", path, "-o", objects[-1]], cwd=tmp, check=True)
    subprocess.run([ZIG, "ld.lld", "-m", "elf32ppc", "-Ttext=0x100000", "-e", ENTRIES[0],
                    "--gc-sections", *["--undefined=" + name for name in ENTRIES],
                    *objects, "-o", "test.elf"], cwd=tmp, check=True)
    cpu = Uc(UC_ARCH_PPC, UC_MODE_BIG_ENDIAN | UC_MODE_PPC32)
    cpu.reg_write(UC_PPC_REG_MSR, cpu.reg_read(UC_PPC_REG_MSR) | (1 << 13))
    cpu.mem_map(BASE, 0x210000)
    with (tmp / "test.elf").open("rb") as f:
        elf = ELFFile(f)
        for sec in elf.iter_sections():
            if sec["sh_flags"] & 2 and sec.data_size:
                assert sec["sh_addr"] + sec.data_size < STOP
                cpu.mem_write(sec["sh_addr"], sec.data())
        symbols = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
    return cpu, symbols


def instrument(machine):
    cpu, symbols = machine
    log = []

    def capture(cpu, addr, size, name):
        n = CALLS[name]
        args = [cpu.reg_read(UC_PPC_REG_0 + 3 + i) for i in range(min(n, 8))]
        if n > 8:
            stack = cpu.reg_read(UC_PPC_REG_0 + 1)
            args.extend(struct.unpack(f">{n-8}I", cpu.mem_read(stack + 8, 4*(n-8))))
        log.append((name, args))

    for name in CALLS:
        addr = symbols[name]
        cpu.mem_write(addr, bytes.fromhex("4e800020"))  # blr
        cpu.hook_add(UC_HOOK_CODE, capture, name, addr, addr)
    cpu.ctl_flush_tb()
    return log


def valid_list(i):
    seg = 0x03000000
    return [
        (0, 0), (0x07000000, seg + 0x100), (0x0f000000, seg + 0x100),
        (0x08000000, 0x00800020), (0x08080100, 0x01800200),
        (0x09088000, 0x7fff), (0x09063fff, 0), (0x09048000, 0),
        (0x09027fff, 0x10001), (0x09000000, 0xffff0000),
        (0x0b000080, seg + 0x200), (0x02000000, 31),
        (0x01000000 | ((i & 3) << 16), seg + 0x300),
        (0x04000000, seg + 0x400), (0x03090000, seg + 0x500),
        (0x03000000, seg + 0x500), (0x05010000 | (i * 1999 & 65535), seg + 0x600),
        (0x0e010000 | (i * 977 & 65535), seg + 0x700),
        (0x0a000080, 0x0100001f), (0x0c008000, 0x00800100),
        (0x0d000000, 0x00000100), (0x06000000, seg + 0x800),
        (0x08000000, 0), (0x04000000, 0x3f000000), (0x06000000, 0),
        (0x0c000000, 0), (0x0d000000, 0), (0x0e000000, 0),
        (0x07000000, 0x10000000), (0x7f000000, 0)]


def random_list(rng, i):
    count = (0, 1, 15, 16, 31, 32, 65504, 65535, rng.getrandbits(16))[i % 9]
    result = [(0x0800ffff, 0xffff0000 | count), (0x0b000000 | count, 0x80000000)]
    for op in [*range(16), *rng.choices(range(16), k=45)]:
        result.append(((op << 24) | (rng.getrandbits(32) & 0x80ffffff), rng.getrandbits(32)))
    return result


def main():
    with tempfile.TemporaryDirectory() as path:
        tmp = Path(path)
        (tmp / "sys").mkdir()
        (tmp / "sys/types.h").write_text("#include <stddef.h>\n")
        (tmp / "assert.h").write_text("#define assert(c) ((void)0)\n")
        (tmp / "string.h").write_text("""
#include <stddef.h>
void *memcpy(void*, const void*, size_t);
void *memset(void*, int, size_t);
""")
        (tmp / "support.c").write_text("""
#include "hle_internal.h"
void *memset(void *d, int value, unsigned n) {
    for(unsigned i=0;i<n;i++) ((unsigned char*)d)[i]=value;
    return d;
}
void *memcpy(void *d, const void *s, unsigned n) {
    for(unsigned i=0;i<n;i++) ((unsigned char*)d)[i]=((const unsigned char*)s)[i];
    return d;
}
void HleWarnMessage(void *user, const char *message, ...) {
    ((unsigned *)user)[0]++;
}
void rsp_break(struct hle_t *h, unsigned bits) {
    unsigned *p = h->user_defined;
    p[1]++;
    p[2] |= bits;
}
""")
        machines = [build(tmp, p) for p in (True, False)]
    rng = random.Random(772)
    for trace, cases in ((False, 90), (True, 360)):
        logs = [instrument(m) if trace else [] for m in machines]
        seen = set()
        totals = [0, 0]
        for i in range(cases):
            entry = ENTRIES[i % 3]
            commands = random_list(rng, i) if trace else ([] if i < 3 else valid_list(i))
            state = bytearray(rng.randbytes(8192))
            struct.pack_into(">II", state, 0, DELTA, COEF)
            struct.pack_into(">I", state, 84, DST + 7800)
            state[7800:7812] = bytes(12)
            dmem = bytearray(4096)
            dram = bytearray(rng.randbytes(16384))
            struct.pack_into(">II", dmem, 0xff0, 0xcc002000, len(commands)*8)
            for j, pair in enumerate(commands):
                struct.pack_into(">II", dram, 0x2000 + j*8, *pair)
            buffers = {DST: bytes(state), COEF: bytes(dmem), DELTA: bytes(dram)}
            results = []
            for k, m in enumerate(machines):
                logs[k].clear()
                out, steps = invoke(m, entry, (DST,), buffers, not trace and 3 <= i < 6)
                totals[k] += steps
                results.append(out)
            assert len(logs[0]) == len(logs[1]), (entry, i)
            for a, b in zip(*logs):
                assert a == b, (entry, i, a, b)
                seen.add(a[0])
            for addr, data in results[0].items():
                other = results[1][addr]
                if data != other:
                    j = next(j for j, (a, b) in enumerate(zip(data, other)) if a != b)
                    raise AssertionError((entry, i, hex(addr), j, data[j:j+8], other[j:j+8]))
            assert struct.unpack_from(">II", results[1][DST], 7804) == (1, 0x200)
        if trace:
            assert seen == set(CALLS)
            print("PASS", cases, "random command lists, all mixer arguments")
        else:
            print("PASS", cases, "real mixer lists, three-list instruction counts C/PPC", totals)


if __name__ == "__main__":
    main()
