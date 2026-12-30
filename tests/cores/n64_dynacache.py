"""Replay Wii64 compiled-function cache operations and page alias changes on PPC.

Use real C structures and portable functions, with a deterministic allocator
and address translator. No generated guest code or game data is executed.
"""
from pathlib import Path
import random
import struct
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32
from nes_engine import BASE, STOP, SRC, DST, invoke
from n64 import CORE, ZIG

CPU = CORE / "r4300"
PPC = CPU / "ppc"
TABLE = 0x400020


def prepare(tmp):
    head = (PPC / "Recompile.h").read_text()
    tree = (PPC / "FuncTree.c").read_text()
    comp = (PPC / "Recompile.c").read_text()
    cpu = (CPU / "r4300.c").read_text()
    (tmp/"types.h").write_text("""
#include <stddef.h>
typedef unsigned int PowerPC_instr;
#define start_section(n)
#define end_section(n)
void *MetaCache_Alloc(unsigned);
void MetaCache_Free(void*);
unsigned long virtual_to_physical_address(unsigned long, int);
void clear_freed_funcs(void);
""" + head[head.index("typedef struct hole_node"):head.index("typedef struct _PowerPC_block")] + """
void note_freed_func(PowerPC_func*);
int func_was_freed(PowerPC_func*);
unsigned long update_invalid_addr(unsigned long);
""")
    (tmp/"routines.c").write_text("""
#include "types.h"
#include "Invalid_Code.h"
""" + tree[tree.index("#if defined(__powerpc__)"):] +
        comp[comp.index("#define FREED_FUNCS_MAX"):comp.index("static int pass0(")] +
        comp[comp.index("#if !defined(__powerpc__)", comp.index("void invalidate_block(")):] +
        cpu[cpu.index("#if !defined(__powerpc__)"):cpu.index("unsigned int fpr_odd_base;")].rsplit("#ifdef", 1)[0])
    (tmp/"replay.c").write_text("""
#include "types.h"
unsigned char *const invalid_code = (unsigned char*)0x400020;
typedef struct {
    PowerPC_func *results[1536];
    PowerPC_func_node *root;
    PowerPC_func functions[128];
    PowerPC_func_node nodes[512];
    PowerPC_func_node *released[512];
    unsigned n, freed, translated, physical, error;
} State;
#define state ((State*)0x280020)
_Static_assert(sizeof(State) < 20480, "test state size");
void *MetaCache_Alloc(unsigned size) {
    if (size != sizeof(PowerPC_func_node) || state->n >= 512) __builtin_trap();
    return state->nodes + state->n++;
}
void MetaCache_Free(void *ptr) {
    if (state->freed >= 512) __builtin_trap();
    state->released[state->freed++] = ptr;
}
unsigned long virtual_to_physical_address(unsigned long addr, int mode) {
    if (mode != 2) __builtin_trap();
    state->translated ^= addr;
    return state->physical;
}
void replay(const unsigned *trace, unsigned n) {
    clear_freed_funcs();
    for (unsigned i=0; i<n; ++i) {
        unsigned op = trace[i*3], arg = trace[i*3+1], extra = trace[i*3+2];
        PowerPC_func *func = state->functions + (arg & 127);
        switch (op) {
        case 0: state->results[i] = find_func(&state->root, arg); break;
        case 1:
            func->start_addr = 0x80001000 + arg*32;
            func->end_addr = func->start_addr + 24;
            insert_func(&state->root, func);
            break;
        case 2: remove_func(&state->root, func); break;
        case 3: note_freed_func(func); break;
        case 4: state->results[i] = (PowerPC_func*)func_was_freed(func); break;
        case 5: clear_freed_funcs(); break;
        case 6:
            state->physical = extra;
            state->results[i] = (PowerPC_func*)update_invalid_addr(arg);
            break;
        case 7:
            // Typical trampoline hit after a branch to a compiled block.
            if (update_invalid_addr(arg) && !invalid_code[arg>>12]) {
                PowerPC_func *hit = find_func(&state->root, arg);
                if (hit && !func_was_freed(hit)) state->results[i] = hit;
            }
            clear_freed_funcs();
            break;
        }
    }
}
""")


def build(tmp, portable, extra=(), linker=(), assembly="dynacache.S", flags=()):
    objs = []
    for src in (tmp/"routines.c", tmp/"replay.c", CORE/assembly, *extra):
        objs.append(src.name + ".o")
        subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi", "-ffreestanding",
                        "-O3", "-std=gnu11", "-fgnu89-inline", "-I", CPU, *flags,
                        *(["-DAFTERGLOW_PORTABLE"] if portable else []),
                        "-c", src, "-o", objs[-1]], cwd=tmp, check=True)
    subprocess.run([ZIG, "ld.lld", "-m", "elf32ppc", "-Ttext=0x100000", "-e", "replay",
                    *linker, *objs, "-o", "test.elf"], cwd=tmp, check=True)
    cpu = Uc(UC_ARCH_PPC, UC_MODE_BIG_ENDIAN | UC_MODE_PPC32)
    cpu.mem_map(BASE, 0x410000)
    with (tmp/"test.elf").open("rb") as f:
        elf = ELFFile(f)
        for sec in elf.iter_sections():
            if sec["sh_flags"] & 2 and sec.data_size:
                assert sec["sh_addr"] + sec.data_size < STOP
                cpu.mem_write(sec["sh_addr"], sec.data())
        symbols = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
    return cpu, symbols


def main():
    with tempfile.TemporaryDirectory() as path:
        tmp = Path(path)
        prepare(tmp)
        machines = [build(tmp, p) for p in (True, False)]
    rng = random.Random(4300)
    traces = 0
    total = 0

    def check(ops, table=None, label=None):
        nonlocal traces, total
        assert len(ops) <= 1536
        data = b"".join(struct.pack(">III", *args) for args in ops)
        buffers = {SRC: data, DST: bytes(20480)}
        if table is not None:
            buffers[TABLE] = table
        out = [invoke(m, "replay", (SRC, len(ops)), buffers, bool(label)) for m in machines]
        for addr, lhs in out[0][0].items():
            rhs = out[1][0][addr]
            if lhs != rhs:
                off = next(j for j,(x,y) in enumerate(zip(lhs,rhs)) if x != y)
                raise AssertionError((traces, hex(addr), off, lhs[off:off+8], rhs[off:off+8]))
        if label:
            print(label, "C/PPC instructions", out[0][1], out[1][1])
        traces += 1
        total += len(ops)

    for n in (0, 1, 2, 63, 64, 65, 97):
        check([(3, i, 0) for i in range(n)] + [(4, i, 0) for i in range(128)] +
              [(5, 0, 0), (4, 0, 0)])
    for i in range(64):
        indices = list(range(128))
        if i:
            rng.shuffle(indices)
        ops = [(1, idx, 0) for idx in indices]
        for j in range(768):
            idx = rng.choice(indices)
            kind = rng.choice([0, 0, 0, 0, 1, 2, 3, 4, 5])
            arg = 0x80001000 + idx*32 + rng.choice([0,4,20,23,24,31]) if kind == 0 else idx
            ops.append((kind, arg, 0))
        ops.extend((2, idx, 0) for idx in indices)
        check(ops)
    # Common cached and uncached guest pages, TLB misses, alias crossings,
    # translated addresses misaligned relative to the guest page.
    for i in range(12):
        table = bytearray(1 << 20)
        ops = []
        for j in range(512):
            addr = rng.getrandbits(32)
            phys = rng.choice([0, 0x80000000 | (addr & 4095), rng.getrandbits(32)])
            page = addr >> 12
            first = (phys - (addr & 4095)) & 0xffffffff
            for index in (page, page ^ 0x20000, first >> 12,
                          ((first+4092) & 0xffffffff) >> 12, (phys >> 12) ^ 0x20000):
                table[index] = rng.choice([0, 0, 1, 255])
            ops.append((6, addr, phys))
        check(ops, bytes(table), "mixed page aliases" if i == 0 else None)
    indices = list(range(64))
    rng.shuffle(indices)
    ops = [(1, idx, 0) for idx in indices]
    for j in range(1024):
        idx = rng.choice(indices[:12] if j%8 else indices)
        if j%64 == 0:
            ops.extend([(3, idx, 0), (2, idx, 0), (1, idx, 0)])
        ops.append((7, 0x80001000 + idx*32 + (j%6)*4, 0))
    check(ops, bytes(1 << 20), "compiled-block trampoline model")
    print("PASS", traces, "cache traces,", total, "operations")


if __name__ == "__main__":
    main()
