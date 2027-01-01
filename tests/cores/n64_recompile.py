"""Convert whole generated MIPS functions with the C recompiler and its PPC port.

Runs both branch passes, all opcode converters and the register cache the way
recompile_block does, then compares every emitted word, the guest entry table
and the converter's state. External functions and tables get the same fixed
addresses in both builds. The emitted code itself is compared, not executed.
"""
from pathlib import Path
import random
import struct
import tempfile

from unicorn.ppc_const import UC_PPC_REG_MSR
from n64_dynacache import build, CORE, CPU, PPC
from nes_engine import invoke, SRC, DST, DELTA

CODE, TABLE, INFO, GUEST = DST, DELTA, DELTA+0x1100, DELTA+0x1200
EXTERNAL = """ag_clock_mem ag_clock_interpret ag_clock_status
    ag_clock_cop1 ag_clock_eret ag_return __udivmoddi4 sqrt ag_sqrtf round roundf ceil ceilf
    floor floorf __fixdfdi __fixsfdi fpr_odd_base tlb_r ag_store_watch code_pages ag_widen""".split()
# Spread the addresses so that both halves and their carries are covered.
ADDRESS = {name: 0x00a07ff0 + i*0x12344 for i, name in enumerate(EXTERNAL)}
SOURCES = ("register_fp.S", "register_gpr.S", "recompile_alu.S", "recompile_cop1.S",
           "recompile_mem.S", "recompile_flow.S", "recompile_pass.S")


def setup(tmp):
    cpu = (CPU/"r4300.h").read_text()
    recompile = (PPC/"Recompile.c").read_text()
    converter = (PPC/"MIPS-to-PPC.c").read_text()
    wrappers = (PPC/"Wrappers.h").read_text()
    head = (PPC/"Recompile.h").read_text()
    cache = (PPC/"Register-Cache.c").read_text()
    (tmp/"env.h").write_text("""
#include <stddef.h>
#include <stdint.h>
#define _BIG_ENDIAN 1
#define HW_RVL 1
#define FASTMEM 1
#define FASTMEM_HOT_NOFLUSH 1
#define FASTMEM_TLB_TIER 1
void *memcpy(void*,const void*,size_t);
void *memset(void*,int,size_t);
#define assert(x) do { if(!(x)) __builtin_trap(); } while(0)
#include "ppc/Recompile.h"
#include "ppc/Register-Cache.h"
#include "../gc_memory/tlb.h"
""" + cpu[cpu.index("typedef struct {"):cpu.index("extern R4300")] + """
extern R4300 r4300;
""" + wrappers[wrappers.index("#define DYNAREG_R4300"):wrappers.index("//cop0 macros")] + """
#include "ppc/MIPS-to-PPC.h"
extern PowerPC_block **block_table[1024];
extern unsigned long ram_size, ram_mask, count_per_op;
extern int dynarec_tlb_tier;
double sqrt(double), round(double), ceil(double), floor(double);
void ag_sqrtf(void);
float roundf(float), ceilf(float), floorf(float);
unsigned int get_src_pc(void);
""")
    (tmp/"routines.c").write_text('#include "env.h"\n' + cache[cache.index("#if defined(__powerpc__)"):])
    begin = converter.index("#define RAM_TOP")
    (tmp/"converter.c").write_text('#include "env.h"\n#include "ppc/Interpreter.h"\n' + converter[begin:])
    begin = recompile.index("#if defined(__powerpc__) && defined(_BIG_ENDIAN)")
    passes = recompile[recompile.index("int is_j_out("):recompile.index("inline unsigned long update_invalid_addr")]
    pad = recompile[recompile.index("static void genJumpPad(void){"):recompile.index("void invalidate_block(", recompile.index("static void genJumpPad(void){"))]
    body = recompile[recompile.index("	const int pad_known = need_pad;"):recompile.index("	// Allocate the func buffers and copy the code")]
    state = recompile[begin:recompile.index("// Funcs whose code was freed")]
    for name in ("PowerPC_instr code_buffer[1024*32];", "PowerPC_instr* code_addr_buffer[1024];"):
        assert state.count("static "+name) == 1
        state = state.replace("static "+name, "extern "+name)
    (tmp/"replay.c").write_text('#include "env.h"\n' + state + """
unsigned long ram_size, ram_mask, count_per_op;
int dynarec_tlb_tier;
static int pass0(PowerPC_block*);
static int ag_widen_wanted(void){
    const unsigned more=ag_wide_wanted&~ag_wide_regs;
    ag_wide_wanted=0;
    ag_wide_regs|=more;
    return more!=0;
}
static void pass2(PowerPC_block*);
static void genJumpPad(void);
void *memcpy(void *to,const void *from,size_t n){
    for(unsigned i=0;i<n;i+=4) *(volatile unsigned*)((char*)to+i)=*(const unsigned*)((const char*)from+i);
    return to;
}
void *memset(void *to,int c,size_t n){
    for(unsigned i=0;i<n;i++) ((volatile char*)to)[i]=c;
    return to;
}
""" + recompile[recompile.index("MIPS_instr get_next_src(void)"):recompile.index("// Converts a sequence of MIPS")] +
        passes + pad + """
void replay(MIPS_instr *page,unsigned addr,unsigned mode){
    PowerPC_block block={page,addr&~0xfff,0}, *ppc_block=&block;
    unsigned *info=(unsigned*)0x2c1120;
    ram_size=mode&1 ? 0x800000 : 0x400000;
    ram_mask=ram_size-1;
    dynarec_tlb_tier=mode&2;
    count_per_op=(mode>>2&3)+1;
    ag_wide_regs=(mode>>4)*17|info[5];
    ag_wide_wanted=0;
    current_func=(PowerPC_func*)0x00b7d6a8;
    src_first=page+((addr&0xfff)>>2);
    addr_first=addr;
    // An earlier function must not influence this one.
    RegCacheState clean;
    memset(&clean,0,sizeof(clean));
    for(int i=0;i<34;i++) clean.regMap[i].map.hi=clean.regMap[i].map.lo=-1;
    for(int i=0;i<32;i++) clean.fprMap[i].map=-1;
    restoreRegisters(&clean);
    int need_pad=pass0(ppc_block);
    code_length=0;
""" + body + """
    info[0]=code_length;
    info[1]=(unsigned)ppc_dst;
    info[2]=current_jump;
    info[3]=(unsigned)src;
    info[4]=addr_last;
    info[5]=ag_wide_regs;
    pass2(ppc_block);
}
""")


def compile_recompiler(tmp, portable):
    link = [f"--defsym={name}={address:#x}" for name, address in ADDRESS.items()]
    link += [f"--defsym=r4300={GUEST:#x}", f"--defsym=code_buffer={CODE:#x}",
             f"--defsym=code_addr_buffer={TABLE:#x}"]
    machine = build(tmp, portable, extra=(tmp/"converter.c", *(CORE/name for name in SOURCES)),
                    linker=link, assembly="register_pool.S", flags=("-I", tmp, "-I", CORE, "-fwrapv", "-w"))
    machine[0].reg_write(UC_PPC_REG_MSR, machine[0].reg_read(UC_PPC_REG_MSR) | 0x2000)
    return machine


def i_type(op, rs, rt, imm):
    return op << 26 | rs << 21 | rt << 16 | imm & 0xffff


def r_type(func, rs=0, rt=0, rd=0, sa=0):
    return rs << 21 | rt << 16 | rd << 11 | sa << 6 | func


def fp_type(fmt, func, ft=0, fs=0, fd=0):
    return 17 << 26 | fmt << 21 | ft << 16 | fs << 11 | fd << 6 | func


INTEGER = (0, 2, 3, 4, 6, 7, 15, 16, 17, 18, 19, 20, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31,
           *range(32, 40), 42, 43, 44, 45, 46, 47, 56, 58, 59, 60, 62, 63)
LOADS = {32: 1, 33: 2, 34: 0, 35: 4, 36: 1, 37: 2, 38: 0, 39: 4, 40: 1, 41: 2, 42: 0, 43: 4, 46: 0,
         26: 0, 27: 0, 44: 0, 45: 0, 48: 0, 56: 0, 49: 4, 53: 8, 57: 4, 61: 8, 55: 8, 63: 8}


def rng_pick(rng):
    return rng.choice([1, 2, 2, 3, 4])


class Workload:
    """Instruction mixes. Registers come from a small set to force reuse."""
    def __init__(self, rng, regs):
        self.rng, self.regs = rng, regs

    def reg(self):
        return self.rng.choice(self.regs)

    def alu(self):
        rng = self.rng
        if rng.random() < .5:
            return [i_type(rng.choice([*range(8, 16), 24, 25]), self.reg(), self.reg(), rng.getrandbits(16))]
        return [r_type(rng.choice(INTEGER), self.reg(), self.reg(), self.reg(), rng.randrange(32))]

    def fields(self):
        """Accesses to one or two structures, which get host pointers."""
        rng, bases, out = self.rng, [self.reg() for _ in range(rng_pick(self.rng))], []
        for _ in range(rng.randrange(3, 9)):
            op = rng.choice(list(LOADS))
            out.append(i_type(op, rng.choice(bases), self.reg(), rng.choice([rng.randrange(-64, 64)*4, 0x7ff8, 0x7ffc])))
            if rng.random() < .3:
                out += self.alu()
        return out

    def memory(self):
        rng = self.rng
        if rng.random() < .25:
            return self.fields()
        op = rng.choice(list(LOADS))
        size = LOADS[op]
        base, rt = self.reg(), self.reg()
        imm = rng.choice([0, 4, -8, 16, 0x7ffc, 0x7ff8, -0x8000, rng.randrange(-256, 256), rng.getrandbits(16)])
        out = []
        kind = rng.randrange(5)
        if kind == 0:
            # A base known at compile time, in or out of RDRAM.
            out.append(i_type(15, 0, base, rng.choice([0x8000, 0x8000, 0x803f, 0x807f, 0xa000, 0xa404, 0xa3f0,
                                                      0xa490, 0xa480, 0x0040, 0x7fff, 0xb000, rng.getrandbits(16)])))
            if rng.random() < .3:
                out.append(i_type(9, base, base, rng.getrandbits(16)))
        out.append(i_type(op, base, rt, imm))
        if size and kind != 1:
            step = 2 if op in (49, 53, 57, 61) else 1
            if rng.random() < .5:
                step, size = -step, -size
            for _ in range(rng.choice([1, 1, 2, 3, 6])):
                rt += step
                imm += size
                if rng.random() < .07:
                    imm += rng.choice([-size, size, 1])
                if not 0 <= rt < 32:
                    break
                out.append(i_type(op, base, rt, imm))
        return out

    def cop1(self):
        rng = self.rng
        kind = rng.randrange(8)
        fs, ft, fd = [rng.choice(range(0, 12)) if rng.random() < .7 else rng.randrange(32) for _ in range(3)]
        if kind == 0:
            return [17 << 26 | rng.choice([0, 1, 2, 4, 5, 6]) << 21 | self.reg() << 16 |
                    rng.choice([fs, fs, 31, 0]) << 11]
        if kind == 1:
            return [fp_type(rng.choice([20, 21]), rng.choice([32, 33, 32, 33, 36]), ft, fs, fd)]
        fmt = rng.choice([16, 16, 17])
        if kind in (2, 3):
            return [fp_type(fmt, 48+rng.randrange(16), ft, fs, 0)]
        if kind == 7 and rng.random() < .3:
            # Nearly always a branch follows, with at most one instruction in between.
            return [fp_type(fmt, 48+rng.randrange(16), ft, fs, 0), *rng.choice([[], [0], self.memory()[:1], self.cop0()]),
                    17 << 26 | 8 << 21 | rng.randrange(4) << 16 | rng.randrange(60), rng.choice([0, fp_type(16, 50, ft, fs, 0)])]
        if kind == 4:
            return [fp_type(fmt, rng.choice([*range(8, 16), 4, 32, 33, 36, 37, 20, 40]), ft, fs, fd)]
        return [fp_type(fmt, rng.randrange(8), ft, fs, fd)]

    def cop0(self):
        rng = self.rng
        kind = rng.randrange(6)
        if kind == 0:
            return [16 << 26 | 16 << 21 | rng.choice([1, 2, 6, 8, 3, 25, 24])]
        if kind == 1:
            return [rng.choice([12, 13, 15, 52, 1, 5, 47 << 26, 28 << 26, 18 << 26, 48 << 26])]
        return [16 << 26 | rng.choice([0, 4, 4, 4, 1]) << 21 | self.reg() << 16 |
                rng.choice([*range(32), 12, 12]) << 11]

    def plain(self):
        roll = self.rng.random()
        return (self.alu() if roll < .4 else self.memory() if roll < .7 else
                self.cop1() if roll < .93 else self.cop0())

    def branch(self, at, count, pc):
        rng = self.rng
        kind = rng.randrange(8)
        # Mostly within the function, sometimes to itself or far away.
        to = rng.choice([rng.randrange(count), rng.randrange(count), at, at+2, rng.randrange(-4000, 4000)])
        imm = to-at-1
        if kind < 3:
            op = rng.choice([4, 5, 6, 7, 20, 21, 22, 23])
            ra, rb = self.reg(), self.reg()
            if op in (6, 7, 22, 23):
                rb = 0
            elif rng.random() < .15:
                rb = ra
            word = i_type(op, ra, rb, imm)
        elif kind == 3:
            word = i_type(1, self.reg(), rng.choice([0, 1, 2, 3, 16, 17, 18, 19]), imm)
        elif kind == 4:
            word = 17 << 26 | 8 << 21 | rng.randrange(4) << 16 | imm & 0xffff
        elif kind == 5:
            word = 3 << 26 | (pc+4*to >> 2) & 0x3ffffff
        elif kind == 6:
            word = r_type(9, self.reg(), 0, rng.choice([31, 31, self.reg()]))
        else:
            word = rng.choice([2 << 26 | (pc+4*to >> 2) & 0x3ffffff, r_type(8, self.reg())])
            if rng.random() < .8:
                # These end the function. Keep most of it.
                word = i_type(4, 0, 0, imm)
        slot = rng.choice([[0], self.alu(), self.plain(), [word]])[-1:]
        return [word, *slot]


def function(rng, label, pc, first):
    regs = list(range(32)) if rng.random() < .3 else rng.sample(range(32), 7) + [0, 26]
    work = Workload(rng, regs)
    size = 1024-first if label == "page end" else rng.randrange(600, 900) if label == "long" else rng.randrange(40, 160)
    page = []
    while len(page) < size:
        if label in ("branches", "page end", "mixed", "mapped") and rng.random() < .18:
            page += work.branch(len(page), size, pc)
        elif label in ("memory", "long"):
            page += work.memory()
        elif label == "COP1":
            page += work.cop1()
        elif label == "COP0":
            page += rng.choice([work.cop0, work.alu])()
        elif label == "integer":
            page += work.alu()
        else:
            page += work.plain()
    page = page[:size]
    if label == "page end":
        # Its delay slot may be mapped somewhere else.
        page[-1] = rng.choice([page[-1], work.branch(size-1, size, pc)[0]])
    if label != "page end":
        if label == "COP0" and rng.random() < .5:
            page.append(16 << 26 | 16 << 21 | 24)
        # The first return can itself sit in the delay slot of a cut off branch.
        page += [r_type(8, 31), rng.choice([0, i_type(9, 29, 29, 32)]), r_type(8, 31), 0, *(rng.getrandbits(32) for _ in range(4))]
    return page


def main():
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        setup(tmp)
        machines = [compile_recompiler(tmp, p) for p in (True, False)]
    rng = random.Random(6464)
    for label in ("integer", "memory", "COP1", "COP0", "branches", "mapped", "page end", "mixed", "long"):
        tally = [0, 0]
        words = guest = 0
        for trial in range(12 if label == "long" else 60):
            first = rng.randrange(900, 1020) if label == "page end" else rng.randrange(0, 100 if label == "long" else 700)
            segment = rng.choice([0x00400000, 0x7f000000, 0xc0008000] if label == "mapped" or
                                 label == "page end" and trial%2 else
                                 [0x80000000, 0x80246000, 0xa0007000, 0x8000f000, 0x00403000])
            pc = segment+first*4
            code = function(rng, label, pc, first)
            page = bytearray(struct.pack(">I", rng.choice([0, i_type(4, 1, 2, 8)]))*1040)
            struct.pack_into(f">{len(code)}I", page, first*4, *code[:1040-first])
            state = bytearray(2824)
            for i in range(1, 32):
                # MIPS keeps 32-bit values sign-extended. k0 and k1 steer the converter.
                value = rng.choice([0x80000000, 0x80123450, 0xa4000010, 0x00400000, rng.getrandbits(32)])
                struct.pack_into(">Q", state, 8+8*i, value | (0xffffffff00000000 if value >> 31 else 0))
            data = {SRC: bytes(page), CODE: bytes(0x20000), TABLE: bytes(0x1000), INFO: bytes(32),
                    GUEST: bytes(state)}
            mode = rng.randrange(4) | (2 if label == "mapped" else 0) | rng.choice([0, 4, 4, 8])
            # Registers that need more than 32 bits.
            mode |= rng.choice([0, 0, rng.getrandbits(28) & rng.getrandbits(28), rng.getrandbits(28), 0xfffffff]) << 4
            for k, machine in enumerate(machines):
                out, steps = invoke(machine, "replay", (SRC, pc, mode), data, trial < 15)
                tally[k] += steps
                if not k:
                    ref = out
                    length = struct.unpack_from(">I", out[INFO])[0]
                    words += length
                    guest += len(code)
                    assert length*4 < 0x20000
                    continue
                for address in (CODE, INFO, TABLE, GUEST):
                    x, y = ref[address], out[address]
                    if x != y:
                        pos = next(i for i, v in enumerate(x) if v != y[i]) & ~3
                        entry = None
                        if address == CODE:
                            table = struct.unpack(">1024I", ref[TABLE])
                            at = max((a, i) for i, a in enumerate(table) if CODE <= a <= CODE+pos)
                            entry = [hex(w) for w in code[at[1]:at[1]+3]], (CODE+pos-at[0])//4
                        raise AssertionError((label, trial, hex(address), pos, entry,
                                              x[max(pos-16, 0):pos+16].hex(" ", 4), y[max(pos-16, 0):pos+16].hex(" ", 4)))
        assert tally[1] < tally[0], (label, tally)
        print("PASS", label, trial+1, "functions,", guest, "MIPS and", words, "PPC words, 15 measured C / PPC", tally)


if __name__ == "__main__":
    main()
