"""Compare all eight RSP Audio and NAudio ABIs with portable HLE on emulated big-endian PPC.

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
NAUDIO = ["alist_process_naudio" + suffix for suffix in ("", "_bk", "_dk", "_mp3", "_cbfd")]
CALLS = {"alist_" + op: n for op, n in (
    ("adpcm", 10), ("clear", 3), ("envmix_exp", 15), ("envmix_ge", 15),
    ("load", 4), ("resample", 8), ("save", 4), ("move", 4), ("mix", 5),
    ("interleave", 5), ("polef", 8))}
CALLS.update(load_u16=4, alist_envmix_lin=14, alist_overload=5, alist_iirf=7, mp3_task=3)


def build(tmp, portable, commands_only=False):
    sources = [CORE / "rsp_hle" / name for name in (
        "alist_audio.c", "alist_naudio.c", "alist.c", "audio.c", "memory.c", "mp3.c")]
    sources.extend([CORE / "mixer.S", CORE / "residuals.S", CORE / "audio_commands.S",
                    CORE / "naudio_commands.S", CORE / "mp3_window.S",
                    CORE / "mp3_transform.S", tmp / "support.c"])
    objects = []
    for path in sources:
        objects.append(path.name + ".o")
        reference = portable and (not commands_only or path.name in (
            "alist_audio.c", "alist_naudio.c", "audio_commands.S", "naudio_commands.S"))
        subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi", "-ffreestanding",
                        "-ffunction-sections", "-O3", "-I.", "-I", CORE / "rsp_hle", "-D_BIG_ENDIAN=1",
                        *(["-DAFTERGLOW_PORTABLE"] if reference else []),
                        "-c", path, "-o", objects[-1]], cwd=tmp, check=True)
    subprocess.run([ZIG, "ld.lld", "-m", "elf32ppc", "-Ttext=0x100000", "-e", ENTRIES[0],
                    "--gc-sections", *["--undefined=" + name for name in ENTRIES + NAUDIO],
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


def naudio_list(i):
    # NAUDIO uses packed 12-bit sizes, fixed 184-sample frames and no segments.
    # Opcodes 7/8 are warnings, mixes or MP3 operations depending on the table.
    mp3 = i % len(NAUDIO) >= 3
    return [
        (0x09067fff, 0x7fffffff), (0x09040000, 0xffff0000), (0x09007fff, 0x10001),
        (0x0f000000, 0xff000200), (0x0b000080, 0xff000300), (0x02000000, 0x170),
        (0x01000400, ((i & 3) << 28) | 0x001f0170), (0x04170000, 0xee000500),
        (0x03017fff, 0xff000700), (0x03000000, 0xff000700),
        (0x05000800, 0x40000000 | ((i * 637 & 0xffff) << 14) | (i & 3)),
        (0x0a000000, 0x0170016f), (0x0c008000, 0x017004e0),
        (0x00000000, 0x7fff8000), (0x0700001e, 0xff001000 if mp3 else 0x170),
        (0x08007fff, 0x01700000), (0x0e018000, 0x01000900),
        (0x0b000080, 0x00000b00), (0x0e010000, 0x00000900),
        (0x0d000000, 0), (0x062e0000, 0xee000c00), (0xff000000, 0)]


def random_list(rng, i):
    count = (0, 1, 15, 16, 31, 32, 65504, 65535, rng.getrandbits(16))[i % 9]
    result = [(0x0800ffff, 0xffff0000 | count), (0x0b000000 | count, 0x80000000)]
    for op in [*range(16), *rng.choices(range(16), k=45)]:
        result.append(((op << 24) | (rng.getrandbits(32) & 0x80ffffff), rng.getrandbits(32)))
    return result


def check_mp3(machines):
    # Drive mp3_task directly to isolate the MP3 task from the command decoder
    # and mixer. Chain a full cycle of starting phases for each gain pair.
    rng = random.Random(191)
    totals = [0, 0]
    gains = ((0, 0), (0x10000, 0x10000), (0xffff0000, 0x10000),
             (0x7fffffff, 0x80000000), (0x80000000, 0x7fffffff),
             (0x1ffff, 0xffffffff), (0x0000ffff, 0x00010001), None)
    for group, gain in enumerate(gains):
        state = struct.pack(">I", DELTA) + rng.randbytes(16380)
        for phase in range(0, 32, 2):
            addr = 32 + (phase >> 1) % 4
            dram = bytearray(rng.randbytes(1280))
            if gain is not None:
                struct.pack_into(">II", dram, addr, *gain)
            if phase in (0, 2, 4):
                sample = (0, 0x8000, 0x7fff)[phase >> 1]
                dram[addr+8:addr+8+1152] = struct.pack(">H", sample)*576
            results = []
            for k, machine in enumerate(machines):
                out, steps = invoke(machine, "mp3_task", (DST, phase, addr),
                                    {DST: state, DELTA: bytes(dram)}, phase == 16)
                totals[k] += steps
                results.append(out)
            assert results[0] == results[1], (group, phase)
            state = bytes(results[1][DST])
    print("PASS", len(gains)*16, "MP3 tasks, C/PPC instructions for eight tasks", totals)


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
        machines = [build(tmp, True), build(tmp, False)]
        # A C decoder with the PPC mixer isolates the command conversion.
        mixed = build(tmp, True, commands_only=True)
    check_mp3(machines)
    rng = random.Random(772)
    for trace, cases in ((False, 90), (True, 360)):
        logs = [instrument(m) if trace else [] for m in machines]
        seen = set()
        totals = [[0, 0, 0], [0, 0, 0]]
        for jcase in range(2 * cases):
            naudio, i = divmod(jcase, cases)
            entries = NAUDIO if naudio else ENTRIES
            entry = entries[i % len(entries)]
            if trace:
                commands = random_list(rng, i)
            elif i < len(entries):
                commands = []
            else:
                commands = naudio_list(i) if naudio else valid_list(i)
            state = bytearray(rng.randbytes(16400))
            struct.pack_into(">II", state, 0, DELTA, COEF)
            struct.pack_into(">I", state, 84, DST + 16384)
            state[16384:16396] = bytes(12)
            dmem = bytearray(4096)
            dram = bytearray(rng.randbytes(16384))
            dram[0xb00:0xb04] = bytes(4)  # NAUDIO_14 pole filter
            struct.pack_into(">II", dmem, 0xff0, 0xcc002000, len(commands)*8)
            for j, pair in enumerate(commands):
                struct.pack_into(">II", dram, 0x2000 + j*8, *pair)
            buffers = {DST: bytes(state), COEF: bytes(dmem), DELTA: bytes(dram)}
            results = []
            measure = not trace and len(entries) <= i < 2*len(entries)
            if measure:
                intermediate, steps = invoke(mixed, entry, (DST,), buffers, True)
                totals[naudio][2] += steps
            for k, m in enumerate(machines):
                logs[k].clear()
                out, steps = invoke(m, entry, (DST,), buffers, measure)
                totals[naudio][k] += steps
                results.append(out)
            if measure:
                assert intermediate == results[0]
            assert len(logs[0]) == len(logs[1]), (entry, i)
            for a, b in zip(*logs):
                assert a == b, (entry, i, a, b)
                seen.add(a[0])
            for addr, data in results[0].items():
                other = results[1][addr]
                if data != other:
                    j = next(j for j, (a, b) in enumerate(zip(data, other)) if a != b)
                    raise AssertionError((entry, i, hex(addr), j, data[j:j+8], other[j:j+8]))
            assert struct.unpack_from(">II", results[1][DST], 16388) == (1, 0x200)
        if trace:
            assert seen == set(CALLS)
            print("PASS", 2*cases, "random command lists, all mixer arguments")
        else:
            print("PASS", 2*cases, "real mixer lists, C/PPC/C-decoder-with-PPC-mixer instructions for one list per ABI")
            print("Audio", totals[0], "NAudio", totals[1])


if __name__ == "__main__":
    main()
