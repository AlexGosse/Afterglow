"""Run translated guest functions and compare them with a small MIPS model.

n64_recompile.py shows that the C and assembly converters write the same words.
This runs those words. Every call out of translated code destroys all registers
that C may change, so a guest value that is missing from memory before a call or
not loaded again after it shows up. Stores to pages with compiled code go through
the real ag_store_watch with a stub behind it, and all calls through the real
guest_clock.S: Count has to be right for every C function, for MFC0 and at the
end, and a due interrupt has to end the run at the next branch. Jumps out of the
function run as they are written and as RecompCache_Link() changes them.
"""
from pathlib import Path
import math
import random
import re
import struct
import tempfile

from unicorn import UC_HOOK_CODE
from unicorn.ppc_const import *
import n64_recompile as rc
from n64_dynacache import build, CORE
from nes_engine import invoke, SRC

RAM, RAM_SIZE = 0x01000000, 0x400000
TLB = 0x00bf0000
LRU, OWN, TO, DONE, JUMP = 0x00012345, 0x00b7d6a8, 0x00b7d800, 0x00b7e800, 0x00b7f100
STACK, STATE, STOP = 0x00b70000, rc.GUEST, 0x00b7f000
CODE_PAGES, INVALID, INVALID_TABLE, BLOCKS = 0x00b80000, 0x00b81000, 0x00c00000, 0x00b82000
PLAIN, MI = 0x00b83000, 0x00b83100
FPR_DATA, STATUS, COUNT, NEXT, LAST_PC, EPC, LLBIT = 424, 344, 332, 944, 4, 352, 964
CALLED = ("dyna_mem", "decodeNInterpret", "dyna_cop0_status", "dyna_check_cop1_unusable", "check_interupt",
          "invalidate_func_range", "ag_widen", "ag_widen_regs", "__udivmoddi4")
M32, M64 = 0xffffffff, (1 << 64)-1


def s32(x):
    x &= M32
    return x-(1 << 32) if x >> 31 else x


def sext(x):
    return s32(x) & M64


def s64(x):
    return x-(1 << 64) if x >> 63 else x


class Cop1Off(Exception):
    pass


class Mips:
    """The instructions that generate() uses, on big-endian memory."""
    def __init__(self, gpr, fpr, fr, ram, count=0, limit=0, per_op=2, epc=0, cop1=True):
        # HI and LO follow r31.
        self.r, self.fpr, self.fr, self.ram, self.io = list(gpr), bytearray(fpr), fr, bytearray(ram), {}
        self.stores, self.steps, self.base = [], 0, 0
        self.count, self.limit, self.per_op, self.epc, self.counts = count, limit, per_op, epc, {}
        self.cop1 = self.cop1_first = cop1
        self.tlb, self.fcc, self.fccs = {}, 0, 0

    def single(self, i):
        return 8*i+4 if not i & 1 or self.fr else 8*i-8

    def physical(self, a):
        # Pages that are mapped into RDRAM
        return self.tlb.get(a >> 12, a >> 12) << 12 | a & 0xfff

    def load(self, a, n):
        a = self.physical(a)
        if (a >> 30) == 2 and a & 0x1fffffff < RAM_SIZE:
            a &= 0x1fffffff
            return int.from_bytes(self.ram[a:a+n], "big")
        return int.from_bytes(bytes(self.io.get(a+i, (a+i)*7 & 255) for i in range(n)), "big")

    def store(self, a, n, v):
        a = self.physical(a)
        data = (v & ((1 << 8*n)-1)).to_bytes(n, "big")
        if (a >> 30) == 2 and a & 0x1fffffff < RAM_SIZE:
            a &= 0x1fffffff
            self.ram[a:a+n] = data
        else:
            self.io.update((a+i, b) for i, b in enumerate(data))

    def access(self, op, a, rt):
        r = self.r
        if op in (32, 33, 35, 36, 37, 39, 55):
            n = {32: 1, 36: 1, 33: 2, 37: 2, 35: 4, 39: 4, 55: 8}[op]
            v = self.load(a, n)
            if op in (32, 33, 35):
                v = (v ^ (1 << 8*n-1))-(1 << 8*n-1) & M64
            r[rt] = v
        elif op in (40, 41, 43, 63):
            n = {40: 1, 41: 2, 43: 4, 63: 8}[op]
            self.store(a, n, r[rt])
            # The game's own handlers deal with code in mapped pages.
            if (a >> 30) == 2 and a & 0x1fffffff < RAM_SIZE:
                self.stores.append((a, n, self.base))      # float stores are not watched
        elif op == 49:
            self.fpr[self.single(rt):self.single(rt)+4] = self.load(a, 4).to_bytes(4, "big")
        elif op == 57:
            self.store(a, 4, int.from_bytes(self.fpr[self.single(rt):self.single(rt)+4], "big"))
        elif op == 53:
            self.fpr[8*rt:8*rt+8] = self.load(a, 8).to_bytes(8, "big")
        else:
            assert op == 61
            self.store(a, 8, int.from_bytes(self.fpr[8*rt:8*rt+8], "big"))
        r[0] = 0

    def step(self, w, pc):
        """Returns a branch target, False for a likely branch not taken, or None."""
        r, op, rs, rt, rd = self.r, w >> 26, w >> 21 & 31, w >> 16 & 31, w >> 11 & 31
        imm = (w & 0xffff)-((w & 0x8000) << 1)
        a, b, out = r[rs], r[rt], None
        self.steps += 1
        self.counts[pc] = self.count
        if op in (17, *FP) and not self.cop1:
            raise Cop1Off
        if op == 0:
            f, sa = w & 63, w >> 6 & 31
            if f in (8, 9):
                if f == 9:
                    r[rd] = sext(pc+8)
                return a & M32
            if f in (16, 18):
                r[rd] = r[32+(f >> 1 & 1)]
                r[0] = 0
                return None
            if f in (17, 19):
                r[32+(f >> 1 & 1)] = a
                return None
            if f in (24, 25):
                v = s32(a)*s32(b) if f == 24 else (a & M32)*(b & M32)
                r[32:34] = sext(v >> 32), sext(v)
                return None
            if f in (28, 29):
                v = s64(a)*s64(b) if f == 28 else a*b
                r[32:34] = v >> 64 & M64, v & M64
                return None
            if f in (26, 27):
                x, y = (s32(a), s32(b)) if f == 26 else (a & M32, b & M32)
                v = abs(x)//abs(y)*(-1 if (x < 0) != (y < 0) else 1) if y else 1 if x < 0 else -1
                r[32:34] = sext(x-v*y), sext(v)
                return None
            if f in (30, 31):
                if b:
                    x, y = (s64(a), s64(b)) if f == 30 else (a, b)
                    v = abs(x)//abs(y)*(-1 if (x < 0) != (y < 0) else 1)
                    r[32:34] = x-v*y & M64, v & M64
                else:       # what the processor leaves there
                    r[32:34] = a, 1 if f == 30 and a >> 63 else M64
                return None
            r[rd] = {
                0: lambda: sext(b << sa), 2: lambda: sext((b & M32) >> sa), 3: lambda: sext(s32(b) >> sa),
                4: lambda: sext(b << (a & 31)), 6: lambda: sext((b & M32) >> (a & 31)), 7: lambda: sext(s32(b) >> (a & 31)),
                33: lambda: sext(a+b), 35: lambda: sext(a-b), 36: lambda: a & b, 37: lambda: a | b,
                38: lambda: a ^ b, 39: lambda: ~(a | b) & M64, 42: lambda: int(s64(a) < s64(b)),
                43: lambda: int(a < b), 20: lambda: b << (a & 63) & M64, 22: lambda: b >> (a & 63),
                23: lambda: s64(b) >> (a & 63) & M64, 56: lambda: b << sa & M64, 58: lambda: b >> sa, 59: lambda: s64(b) >> sa & M64,
                60: lambda: b << sa+32 & M64, 62: lambda: b >> sa+32, 63: lambda: s64(b) >> sa+32 & M64, 45: lambda: a+b & M64, 47: lambda: a-b & M64,
            }[f]()
        elif op in (4, 5, 6, 7, 20, 21, 22, 23):
            taken = {0: a == b, 1: a != b, 2: s64(a) <= 0, 3: s64(a) > 0}[op & 3]
            return pc+4+4*imm if taken else False if op >= 20 else None
        elif op in (2, 3):
            if op == 3:
                r[31] = sext(pc+8)
            return pc & 0xf0000000 | (w & 0x3ffffff) << 2
        elif op == 16:
            assert rs == 0 and rd == 9 or rs == 4 and rd in (9, 12)
            if rs == 0:
                r[rt] = sext(self.count)
            elif rd == 9:
                self.count = b & M32
            else:
                self.cop1 = b >> 29 & 1
        elif op == 9:
            r[rt] = sext(a+imm)
        elif op == 10:
            r[rt] = int(s64(a) < imm)
        elif op == 11:
            r[rt] = int(a < imm & M64)
        elif op in (12, 13, 14):
            r[rt] = {12: a & (w & 0xffff), 13: a | w & 0xffff, 14: a ^ w & 0xffff}[op]
        elif op == 15:
            r[rt] = sext(w << 16)
        elif op == 17 and rs == 8:
            taken = self.fcc == rt & 1
            return pc+4+4*imm if taken else False if rt & 2 else None
        elif op == 17 and rs in (16, 17):
            x, y = (struct.unpack_from(">d", self.fpr, 8*i) if rs == 17 else struct.unpack_from(">f", self.fpr, self.single(i))
                    for i in (rd, rt))
            x, y, rule = x[0], y[0], w & 7
            before = self.fcc
            self.fcc = int(rule & 4 and x < y or rule & 2 and x == y or rule & 1 and (x != x or y != y) and not w & 8)
            self.fccs += 1
            if w & 63 == 4:
                self.fcc, self.fccs = before, self.fccs-1
                fs, fd = self.single(rd), self.single(w >> 6 & 31)
                x, = struct.unpack_from(">f", self.fpr, fs)
                self.fpr[fd:fd+4] = struct.pack(">f", math.sqrt(x)) if x >= 0 else bytes.fromhex("7fc00000") if x < 0 else \
                    (int.from_bytes(self.fpr[fs:fs+4], "big") | 1 << 22).to_bytes(4, "big")
        elif op == 17:
            fs = self.single(rd)
            if rs == 0:
                r[rt] = sext(int.from_bytes(self.fpr[fs:fs+4], "big"))
            else:
                assert rs == 4
                self.fpr[fs:fs+4] = (b & M32).to_bytes(4, "big")
        else:
            self.base = rs
            self.access(op, a+imm & M32, rt)
        r[0] = 0
        return out

    def run(self, code, pc, at=None, stop=None):
        at = at or pc
        # The translated function ends with the page, except for a last delay slot.
        while pc <= at < min(pc+4*len(code), (pc | 0xfff)+1):
            w = code[(at-pc) >> 2]
            if stop == (at, self.count):
                break
            if w == ERET:
                self.counts[at+4] = self.count = self.count+self.per_op & M32
                return self.epc
            link = self.r[31]
            to = self.step(w, at)
            self.count = self.count+self.per_op & M32
            at += 4
            if to is None and w >> 26 not in BRANCHES and w >> 21 != 17 << 5 | 8:
                continue
            if to is not False:
                try:
                    self.step(code[(at-pc) >> 2], at)
                except Cop1Off:
                    # JAL sets its link after the slot. It runs again anyway.
                    self.r[31] = link
                    raise
            self.count = self.count+self.per_op & M32
            at = at+4 if to is None or to is False else to
            # JR ends the function, wherever it goes.
            if not w >> 26 or stop is None and s32(self.count-self.limit) >= 0:
                break
        return at


    def go_on(self, code, pc, at=None):
        try:
            self.end = self.run(code, pc, at or self.end)
        except Cop1Off:
            self.end = VECTOR


VECTOR = 0x80000180
PINS = {int(a): int(b) for a, b in re.findall(r"\\do (\d+),(\d+)", (CORE/"pins.inc").read_text())}
ERET, BRANCHES = 0x42000018, (2, 3, 4, 5, 6, 7, 20, 21, 22, 23)
TYPES = {0: 35, 1: 33, 2: 32, 3: 55, 4: 39, 5: 37, 6: 36, 7: 49, 8: 53, 14: 43, 15: 41, 16: 40, 17: 63, 18: 57, 19: 61}
SIZE = {32: 1, 36: 1, 40: 1, 33: 2, 37: 2, 41: 2, 35: 4, 39: 4, 43: 4, 49: 4, 57: 4, 55: 8, 63: 8, 53: 8, 61: 8}
WIDE = (12, 13, 14, 15)
FP = (49, 57, 53, 61)
BASES = (16, 17, 18, 30, 29, 28)        # the last two are never checked


def generate(rng, size, pc):
    """Bases stay pointers, r12 to r15 take 64 bits, the rest 32 bits.
    The converter narrows a 64-bit value that a 32-bit instruction reads, which
    games do not do. Singles and doubles do not share registers, as the converter does not keep the other half."""
    free = rng.sample([*range(2, 12), *range(19, 26)], rng.choice([4, 7, 12]))+[0]
    code = []

    def plain():
        reg = lambda: rng.choice(free)
        kind = rng.random()
        if kind < .35:
            if rng.random() < .5:
                return [rc.i_type(rng.choice([9, 9, 10, 11, 12, 13, 14, 15]), reg(), rng.choice(free[:-1]), rng.getrandbits(16))
                       ]
            return [rc.r_type(rng.choice([0, 2, 3, 4, 6, 7, 33, 33, 35, 36, 37, 38, 39, 42, 43]),
                              reg(), reg(), rng.choice(free[:-1]), rng.randrange(32))]
        if kind < .37 and rng.random() < .5:
            # Another base, or the same one moved.
            base = rng.choice(BASES)
            return [rc.i_type(9, base, base if base in BASES[4:] else rng.choice(BASES[:4]), rng.randrange(-8, 8)*8)]
        if kind < .39:
            return [rc.r_type(rng.choice([36, 37, 38, 39, 45, 47, 20, 22, 23, 56, 58, 59, 60, 62, 63, 63]), rng.choice(WIDE), rng.choice(WIDE),
                              rng.choice(WIDE), rng.choice([0, rng.randrange(32), rng.randrange(32)]))]
        if kind < .395:
            return [rc.r_type(rng.choice([17, 19, 24, 25, *range(26, 32)]), rng.choice((*WIDE, *free)), rng.choice((*WIDE, *free[:-1])))]
        if kind < .4:
            return [rc.r_type(rng.choice([16, 18]), 0, 0, rng.choice(WIDE))]
        if kind < .41:
            rt = rng.choice(free[:-1])
            return [16 << 26 | rng.choice([rt << 16 | 9 << 11, rt << 16 | 9 << 11, 4 << 21 | rt << 16 | 9 << 11,
                                           4 << 21 | rt << 16 | 12 << 11])]
        if kind < .415:
            return [17 << 26 | 16 << 21 | rng.randrange(12, 24) << 11 | rng.randrange(12, 24) << 6 | 4]
        if kind < .44:
            return [17 << 26 | rng.choice([0, 4]) << 21 | rng.choice(free[:-1]) << 16 | rng.randrange(12, 24) << 11]
        op = rng.choice([32, 33, 35, 35, 36, 37, 39, 55, 40, 41, 43, 43, 43, 63, 49, 57, 53, 61])
        n, base = SIZE[op], rng.choice(BASES)
        rt = rng.choice(WIDE if op in (39, 55, 63) else free if op >= 40 else free[:-1]) if op not in FP else rng.randrange(6)*2 if n == 8 else rng.randrange(12, 24)
        imm = rng.randrange(-12, 12)*n
        out = [rc.i_type(op, base, rt, imm)]
        while rng.random() < .4:
            rt += 2 if op in FP else 1
            imm += n
            if rt > 30 or (rt in WIDE) != (op in (39, 55, 63)) and op not in FP or rt in BASES and op not in FP or op in (53, 61) and rt > 10:
                break
            out.append(rc.i_type(op, base, rt, imm))
        return out

    def compare():
        wide = rng.random() < .3
        reg = lambda: rng.randrange(6)*2 if wide else rng.randrange(12, 24)
        return 17 << 26 | 16+wide << 21 | reg() << 16 | reg() << 11 | 48 | rng.randrange(16)

    while len(code) < size:
        if rng.random() < .05 and len(code) < size-12:
            # Sometimes one in the delay slot of another branch.
            code += [compare()] if rng.random() < .8 else [rc.i_type(5, rng.choice(free), 0, rng.randrange(3, 7)), compare()]
            code += rng.choice([[0], [0], [], plain(), plain()])
            ahead = rng.randrange(1, max(2, size-len(code)-2))
            code.append(17 << 26 | 8 << 21 | rng.randrange(4) << 16 | ahead)
            code.append(rng.choice([0, plain()[0], compare()]))
        elif rng.random() < .15 and len(code) < size-8:
            op = rng.choice([4, 5, 6, 7, 20, 21, 22, 23])
            rt = rng.choice(free) if op & 3 < 2 else 0
            ahead = rng.randrange(1, size-len(code)-2)
            if rng.random() < .1:
                code.append(3 << 26 | pc+4*(len(code)+1+ahead) >> 2 & 0x3ffffff)
            else:
                code.append(rc.i_type(op, rng.choice(free), rt, ahead if rng.random() < .9 else 0x1000+rng.randrange(0x6000)))
            code.append(rng.choice([[0], plain(), plain(), [compare()]])[0])
        else:
            code += plain()
    # A forward branch may end anywhere before the return.
    code = code[:size]
    if code[-1] >> 26 in BRANCHES:
        code[-1] = 0
    if rng.random() < .3:
        # To an address in any register, also one that the delay slot changes.
        to = rng.choice(free[:-1])
        slot = rng.choice([[0], plain(), plain(), [rc.r_type(33, rng.choice(free), rng.choice(free), to)],
                           [rc.i_type(9, rng.choice(free), to, rng.getrandbits(16))], [rc.i_type(35, rng.choice(BASES), to, 4)]])[:1]
        return code+[rc.r_type(8, to) if rng.random() < .6 else rc.r_type(9, to, 0, rng.choice([31, to]) if not slot[0] else 31), *slot]
    return code+rng.choice([[rc.r_type(8, 31), 0], [rc.r_type(8, 31), 0], plain()[:1]+[rc.r_type(8, 31)]+plain()[:1],
                            [2 << 26 | rng.getrandbits(26), 0], [ERET, 0]])


class Machine:
    def __init__(self, tmp):
        names = dict(rc.ADDRESS)
        for name in [n for n in names if n.startswith("ag_")]:
            del names[name]
        names.update((n, 0x00b7e000+16*i) for i, n in enumerate(CALLED))
        names["ag_return"] = JUMP
        names.update(ag_plain_registers=PLAIN, code_pages=CODE_PAGES, invalid_code=INVALID, block_table=BLOCKS)
        link = [f"--defsym={n}={a:#x}" for n, a in names.items()]
        link += [f"--defsym=r4300={rc.GUEST:#x}", f"--defsym=code_buffer={rc.CODE:#x}",
                 f"--defsym=code_addr_buffer={rc.TABLE:#x}"]
        self.state = build(tmp, False, extra=(tmp/"converter.c", *(CORE/n for n in rc.SOURCES), CORE/"store_watch.S", CORE/"guest_clock.S", CORE/"arithmetic.S"),
                           linker=link, assembly="register_pool.S",
                           flags=("-I", tmp, "-I", CORE, "-fwrapv", "-w"))
        cpu = self.cpu = self.state[0]
        cpu.reg_write(UC_PPC_REG_MSR, cpu.reg_read(UC_PPC_REG_MSR) | 0x2000)
        cpu.mem_map(0x00a00000, 0x300000)
        cpu.mem_map(RAM, RAM_SIZE)
        self.rng = random.Random(5)
        self.freed, self.followed, self.resumed = [], 0, 0
        self.odd = names["fpr_odd_base"]
        for name in CALLED:
            cpu.mem_write(names[name], bytes.fromhex("4e800020"))
            cpu.hook_add(UC_HOOK_CODE, getattr(self, name if name[0] != "_" else "_Machine"+name), begin=names[name], end=names[name])
        cpu.mem_write(INVALID, struct.pack(">I", INVALID_TABLE))
        cpu.mem_write(JUMP, bytes.fromhex("4e800020"))
        at = self.state[1]["ag_clock_status"]
        cpu.hook_add(UC_HOOK_CODE, self.new_status, begin=at, end=at)
        # No interrupt waits in MI, but other bits of Cause may be set.
        cpu.mem_write(MI, struct.pack(">II", 0x3f, 0))
        cpu.mem_write(PLAIN+6*8, struct.pack(">II", 0xa4300008, MI))
        cpu.hook_add(UC_HOOK_CODE, self.ag_return, begin=JUMP, end=JUMP)
        cpu.hook_add(UC_HOOK_CODE, self.linked, begin=DONE, end=DONE+0x7fc)

    def destroy(self):
        for i in (0, *range(3, 13)):
            self.cpu.reg_write(UC_PPC_REG_0+i, self.rng.getrandbits(32))
        for i in range(14):
            self.cpu.reg_write(UC_PPC_REG_FPR0+i, self.rng.getrandbits(64))
        self.cpu.reg_write(UC_PPC_REG_CTR, self.rng.getrandbits(32))
        # cr2 to cr4 are kept.
        keep = 0x00fff000
        self.cpu.reg_write(UC_PPC_REG_CR, self.cpu.reg_read(UC_PPC_REG_CR) & keep | self.rng.getrandbits(32) & ~keep)

    def float_off(self):
        return self.cpu.reg_read(UC_PPC_REG_CR) >> 1 & 1

    def ag_return(self, cpu, *_):
        to, due = (cpu.reg_read(UC_PPC_REG_3+i) for i in range(2))
        cpu.reg_write(UC_PPC_REG_0+17, due-(to >> 2 & 1023)*self.expected.per_op & M32)

    def linked(self, cpu, at, *_):
        # The next function's code. It does not get its address in r3.
        assert struct.unpack(">I", cpu.mem_read(TO+12, 4))[0] == LRU
        cpu.reg_write(UC_PPC_REG_3, self.links[at])
        # A due interrupt comes first.
        assert s32(cpu.reg_read(UC_PPC_REG_0+17)+(self.links[at] >> 2 & 1023)*self.expected.per_op) < 0
        self.followed += 1

    def link(self, words):
        """Do to some jumps what RecompCache_Link() does."""
        self.links = {}
        cpu = self.cpu
        code = struct.unpack(f">{words}I", cpu.mem_read(rc.CODE, 4*words))
        for i, w in enumerate(code):
            if w != 0x4e800021 or self.rng.random() < .5:
                continue
            at, to = rc.CODE+4*i, DONE+4*len(self.links)
            assert code[i-9] == code[i-8] == code[i-6] == 0x60000000 and len(self.links) < 512
            assert code[i-3] >> 16 == 0x3c60 and code[i-2] >> 16 == 0x3863
            self.links[to] = (code[i-3] << 16)+s32(code[i-2] << 16)//65536 & M32
            cpu.mem_write(at-36, struct.pack(">II", 0x3c600000 | TO+12+0x8000 >> 16, 0x91e30000 | TO+12 & 0xffff))
            cpu.mem_write(at-24, struct.pack(">I", 0x48000000 | to-(at-24) & 0x03fffffc))
            cpu.mem_write(to, struct.pack(">I", 0x48000000 | STOP-to & 0x03fffffc))
        cpu.ctl_flush_tb()

    def invalidate_func_range(self, cpu, *_):
        self.freed.append((cpu.reg_read(UC_PPC_REG_3), cpu.reg_read(UC_PPC_REG_4)))
        self.destroy()

    def word(self, offset, value=None):
        if value is not None:
            self.cpu.mem_write(STATE+offset, struct.pack(">I", value & M32))
        return struct.unpack(">I", self.cpu.mem_read(STATE+offset, 4))[0]

    def clock(self, pc, after=0):
        """What C code sees. It may also move Count and the next interrupt."""
        got = self.word(LAST_PC), self.word(COUNT)-self.moved & M32
        count = self.expected.counts[pc-after]+(after and self.expected.per_op) & M32
        assert got == (pc, count), (hex(pc), got, count)
        if self.move:
            by = self.rng.randrange(-4, 0x100)*2
            self.moved += by
            self.word(COUNT, self.word(COUNT)+by)
            self.word(NEXT, self.word(NEXT)+by)

    def ag_widen(self, cpu, *_):
        # The dispatcher comes next, and translates everything again.
        to = cpu.reg_read(UC_PPC_REG_3)
        count = cpu.reg_read(UC_PPC_REG_0+17)+self.word(NEXT)+(to >> 2 & 1023)*self.expected.per_op-self.moved & M32
        self.widened = (to, count), cpu.reg_read(UC_PPC_REG_4)
        self.destroy()
        cpu.reg_write(UC_PPC_REG_3, to)

    def ag_widen_regs(self, cpu, *_):
        # The interpreter left more than 32 bits somewhere. It goes on behind that instruction.
        w, pc, slot = self.calls
        regs = cpu.reg_read(UC_PPC_REG_3)
        assert not slot and regs & ~self.word_at(self.state[1]["ag_wide_regs"]) == regs != 0, (hex(w), slot, hex(regs))
        self.widened = (pc+4, self.word(COUNT)+self.expected.per_op-self.moved & M32), regs.bit_length()-1
        cpu.mem_write(self.state[1]["ag_wide_regs"], struct.pack(">I", regs | self.wide))
        self.destroy()

    def __udivmoddi4(self, cpu, *_):
        a, b, c, d, rest = (cpu.reg_read(UC_PPC_REG_3+i) for i in range(5))
        v = divmod(a << 32 | b, c << 32 | d) if c | d else 1/0
        cpu.mem_write(rest, struct.pack(">Q", v[1]))
        self.destroy()
        cpu.reg_write(UC_PPC_REG_3, v[0] >> 32)
        cpu.reg_write(UC_PPC_REG_4, v[0] & M32)

    def word_at(self, at):
        return struct.unpack(">I", self.cpu.mem_read(at, 4))[0]

    def pins_in(self):
        """The dispatcher's part. Translated code must not look for these registers in memory."""
        unpinned = self.word_at(self.state[1]["ag_unpinned"])
        for guest, host in PINS.items():
            if not unpinned >> guest & 1:
                self.cpu.reg_write(UC_PPC_REG_0+host, self.word(12+8*guest))
                self.word(12+8*guest, self.rng.getrandbits(32))

    def pins_out(self):
        unpinned = self.word_at(self.state[1]["ag_unpinned"])
        for guest, host in PINS.items():
            if not unpinned >> guest & 1:
                self.word(12+8*guest, self.cpu.reg_read(UC_PPC_REG_0+host))

    def registers(self):
        """The guest's registers, where only some have an upper half in memory."""
        regs = struct.unpack(">34Q", self.cpu.mem_read(STATE+8, 272))
        return [r if self.wide >> i % 32 & 1 | (i == 33 and self.wide & 1) else sext(r) for i, r in enumerate(regs)]

    def decodeNInterpret(self, cpu, *_):
        w, pc = (cpu.reg_read(UC_PPC_REG_3+i) for i in range(2))
        if w >> 26 == 0:
            self.calls = w, pc, cpu.reg_read(UC_PPC_REG_5)
            assert self.registers() == list(struct.unpack(">34Q", cpu.mem_read(STATE+8, 272)))
            self.clock(pc)
            self.model.r = self.registers()
            self.model.step(w, pc)
            cpu.mem_write(STATE+8, struct.pack(">34Q", *self.model.r))
            self.destroy()
            cpu.reg_write(UC_PPC_REG_3, 0)
            return
        assert w >> 21 == 16 << 5 | 4 and w >> 11 & 31 == 9
        self.clock(pc)
        self.word(COUNT, self.word(8+8*(w >> 16 & 31)+4))
        self.destroy()
        cpu.reg_write(UC_PPC_REG_3, 0)

    def new_status(self, cpu, *_):
        assert cpu.reg_read(UC_PPC_REG_4) == self.status
        self.status = cpu.reg_read(UC_PPC_REG_5) & ~0x80000

    def dyna_cop0_status(self, cpu, *_):
        # Only when something may be due. n64_clock.py checks that choice.
        self.clock(cpu.reg_read(UC_PPC_REG_3))
        assert cpu.reg_read(UC_PPC_REG_5) == self.status
        self.word(STATUS, self.status)
        self.word(LAST_PC, self.word(LAST_PC)+4)
        self.word(COUNT, self.word(COUNT)+self.expected.per_op)
        self.destroy()
        cpu.reg_write(UC_PPC_REG_3, 0)

    def dyna_check_cop1_unusable(self, cpu, *_):
        assert not self.status >> 29 & 1
        self.clock(cpu.reg_read(UC_PPC_REG_3))
        self.word(LAST_PC, VECTOR)
        self.destroy()
        cpu.reg_write(UC_PPC_REG_3, VECTOR)

    def check_interupt(self, cpu, *_):
        assert self.word(LLBIT) == 0 and self.word(STATUS) == self.status & ~2
        self.clock(self.word(LAST_PC))
        self.destroy()

    def dyna_mem(self, cpu, *_):
        addr, rt, count, kind, pc, slot, reverse = (cpu.reg_read(UC_PPC_REG_3+i) for i in range(7))
        op, model = TYPES[kind], self.model
        self.clock(pc, 4)           # it gets the address after the access
        model.r = list(struct.unpack(">34Q", cpu.mem_read(STATE+8, 272)))
        model.fpr = bytearray(cpu.mem_read(STATE+FPR_DATA, 256))
        model.ram = self.view
        before = len(model.stores)
        for i in reversed(range(count)) if reverse else range(count):
            model.access(op, addr+i*SIZE[op] & M32, rt+i*(2 if op in FP else 1))
        # write_mem() looks for functions there by itself.
        self.by_c += [s[:2] for s in model.stores[before:]]
        del model.stores[before:]
        cpu.mem_write(STATE+8, struct.pack(">34Q", *model.r))
        cpu.mem_write(STATE+FPR_DATA, bytes(model.fpr))
        self.destroy()
        cpu.reg_write(UC_PPC_REG_3, 0)
        self.slow += 1

    def run(self, code, pc, gpr, fpr, fr, ram, pages, count, expected, start, move, wide):
        cpu = self.cpu
        table = bytearray(4096)
        for page, to in expected.tlb.items():
            struct.pack_into(">I", table, page*4, to << 12)
        cpu.mem_write(TLB, bytes(table))
        cpu.mem_write(rc.ADDRESS["tlb_r"], struct.pack(">I", TLB)+struct.pack(">I", TLB+4096)*1023)
        page = bytearray(4*1120)
        struct.pack_into(f">{len(code)}I", page, pc & 0xfff, *code)
        state = bytearray(2824)
        struct.pack_into(">34Q", state, 8, *(r if not i or wide >> i % 32 & 1 or i == 33 and wide & 1 else r & M32 | self.rng.getrandbits(32) << 32
                                             for i, r in enumerate(gpr)))
        self.widened = None
        state[FPR_DATA:FPR_DATA+256] = fpr
        per_op = expected.per_op
        self.expected, self.move, self.moved, self.status = expected, move, 0, expected.cop1_first << 29 | 2 | fr << 26
        for offset, value in {STATUS: self.status, NEXT: expected.limit, EPC: expected.epc, LLBIT: 1,
                              COUNT: 0xbad0bad0, LAST_PC: 0xbad0bad0}.items():
            struct.pack_into(">I", state, offset, value)
        data = {SRC: bytes(page), rc.CODE: bytes(0x20000), rc.TABLE: bytes(0x1000), rc.INFO: struct.pack(">5I", 0, 0, 0, 0, 0)+struct.pack(">3I", wide, 0, 0),
                STATE: bytes(state)}
        out, _ = invoke(self.state, "replay", (SRC, pc, per_op-1 << 2 | (2 if expected.tlb else 0)), data, False)
        words = struct.unpack_from(">I", out[rc.INFO])[0]
        # The converter may have found more of them, which are written nowhere yet.
        self.wide, = struct.unpack_from(">I", out[rc.INFO], 20)
        for i in range(1, 34):
            if self.wide & ~wide & (1 << i if i < 32 else 1):
                self.word(8+8*i, gpr[i] >> 32)
        entry, = struct.unpack_from(">I", out[rc.TABLE], 0)
        assert entry == rc.CODE
        self.link(words)

        class View:
            """RDRAM as the model's bytearray."""
            def __getitem__(_, s):
                return cpu.mem_read(RAM+s.start, s.stop-s.start)

            def __setitem__(_, s, v):
                cpu.mem_write(RAM+s.start, bytes(v))
        self.view, self.model, self.slow, self.freed, self.by_c = View(), Mips(gpr, fpr, fr, b""), 0, [], []
        self.model.tlb = expected.tlb
        cpu.mem_write(RAM, ram)
        self.pages(pages)
        keep = {i: 0xabc00000+i for i in (16, 18)}
        cpu.mem_write(self.state[1]["ag_unpinned"], struct.pack(">I", self.wide))
        self.pins_in()
        for i, v in keep.items():
            cpu.reg_write(UC_PPC_REG_0+i, v)
        odd = STATE+FPR_DATA-(0 if fr else 12)
        cpu.mem_write(self.odd, struct.pack(">I", odd))
        for i, v in {1: STACK, 14: RAM_SIZE, 15: LRU, 17: start-expected.limit-(pc >> 2 & 1023)*per_op & M32, 27: odd, 28: STATE, 29: RAM, 30: 0x00b7d000, 31: 0}.items():
            cpu.reg_write(UC_PPC_REG_0+i, v)
        cpu.mem_write(STACK+12, struct.pack(">I", STOP))
        cpu.reg_write(UC_PPC_REG_LR, STOP)
        cpu.reg_write(UC_PPC_REG_CR, self.rng.getrandbits(32) & ~2 | (~self.status >> 29 & 1) << 1)
        steps = 0

        def one(*_):
            nonlocal steps
            steps += 1
        hook = cpu.hook_add(UC_HOOK_CODE, one, begin=rc.CODE, end=rc.CODE+0x20000) if count else None
        try:
            cpu.emu_start(entry, STOP, count=1_000_000)
            # Interrupts come back, to code that finds only the guest's state as it was.
            while not self.widened and (end := cpu.reg_read(UC_PPC_REG_3)) == expected.end and cpu.reg_read(UC_PPC_REG_LR) == STOP \
                    and VECTOR != end and pc <= end < pc+4*len(code) and expected.count != expected.counts.get(end):
                entry, = struct.unpack_from(">I", out[rc.TABLE], end-pc)
                if not entry & 1:
                    break
                later = self.rng.choice([1, 9, 200])*per_op
                later += expected.count-expected.limit & M32
                cpu.mem_write(STATE+NEXT, struct.pack(">I", self.word(NEXT)+later & M32))
                cpu.reg_write(UC_PPC_REG_0+17, cpu.reg_read(UC_PPC_REG_0+17)-later & M32)
                expected.limit = expected.limit+later & M32
                expected.go_on(code, pc)
                self.pins_out()
                self.pins_in()
                self.destroy()
                for i in (23, 24, 25):
                    cpu.reg_write(UC_PPC_REG_0+i, self.rng.getrandbits(32))
                cpu.reg_write(UC_PPC_REG_CR, self.rng.getrandbits(32) & ~2 | (~self.status >> 29 & 1) << 1)
                self.resumed += 1
                cpu.emu_start(entry & ~1, STOP, count=1_000_000)
        except Exception as e:
            at = cpu.reg_read(UC_PPC_REG_PC)
            raise AssertionError((hex(at), str(e), hex(pc), hex(expected.end), hex(expected.limit-start & M32), [hex(w) for w in code], cpu.mem_read(at-16, 20).hex(" ", 4),
                                  [hex(cpu.reg_read(UC_PPC_REG_0+i)) for i in range(32)]))
        if hook:
            cpu.hook_del(hook)
        self.pins_out()
        if self.widened:
            return None
        assert cpu.reg_read(UC_PPC_REG_PC) == STOP and cpu.reg_read(UC_PPC_REG_0+1) == STACK
        assert all(cpu.reg_read(UC_PPC_REG_0+i) == v for i, v in keep.items())
        assert self.float_off() == ~self.status >> 29 & 1
        end = cpu.reg_read(UC_PPC_REG_3)
        # The dispatcher reads which function wants to be linked.
        back = cpu.reg_read(UC_PPC_REG_LR)
        assert back == STOP or cpu.mem_read(back-4, 4) == bytes.fromhex("4e800021") and cpu.reg_read(UC_PPC_REG_30) == OWN
        clock = cpu.reg_read(UC_PPC_REG_0+17)+self.word(NEXT)+(end >> 2 & 1023)*per_op-self.moved & M32
        state = cpu.mem_read(STATE, 2824)
        return (self.registers(), bytes(state[FPR_DATA:FPR_DATA+256]),
                bytes(cpu.mem_read(RAM, RAM_SIZE)), end, steps, words, clock,
                struct.unpack_from(">I", state, 940)[0] >> 23 & 1)

    def pages(self, pages):
        """Give each listed page a tree of functions, and flag it as recompile_block() does."""
        cpu = self.cpu
        flags, table, slots = bytearray(2048), bytearray(b"\1"*0x100000), bytearray(4096)
        at, heap = 0x00b90000, bytearray()
        block = {}

        def put(data):
            heap.extend(data)
            return at+len(heap)-len(data)
        for page, functions in pages.items():
            root = 0
            for start, end in functions:
                func = put(struct.pack(">II", start, end))
                node = put(struct.pack(">III", func, 0, 0))
                if not root:
                    root = node
                    continue
                here = root
                while True:
                    other, = struct.unpack_from(">I", heap, here-at)
                    side = 4 if start < struct.unpack_from(">I", heap, other-at)[0] else 8
                    child, = struct.unpack_from(">I", heap, here-at+side)
                    if not child:
                        struct.pack_into(">I", heap, here-at+side, node)
                        break
                    here = child
            block[page] = put(struct.pack(">III", 0, page << 12, root))
            table[page] = 0
            index = page & 2047
            flags[index] = 1
            if index:
                flags[index-1] = 1
        for high in {p >> 10 for p in block}:
            entries = [block.get(high << 10 | i, 0) for i in range(1024)]
            struct.pack_into(">I", slots, high*4, put(struct.pack(">1024I", *entries)))
        cpu.mem_write(at, bytes(heap))
        cpu.mem_write(CODE_PAGES, bytes(flags))
        cpu.mem_write(INVALID_TABLE, bytes(table))
        cpu.mem_write(BLOCKS, bytes(slots))


def main():
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        rc.setup(tmp)
        machine = Machine(tmp)
    rng = random.Random(64)
    guest = host = slow = freed = cleared = early = widened = 0
    for trial in range(1500):
        pc = rng.choice([0x80000000, 0x80246000, 0xa0007000])+4*rng.randrange(600)
        if rng.random() < .15:
            pc = (pc & ~0xfff)+0x1000-4*rng.randrange(1, 40)
        size = rng.randrange(6, 60)
        if not trial % 25:          # long enough to get rare code in several places
            pc, size = pc & ~0xfff, 900
        code = generate(rng, size, pc)
        ram = bytearray(RAM_SIZE)
        gpr = [0]+[rng.choice([sext(rng.getrandbits(32)), rng.getrandbits(64 if i in WIDE else 31), rng.randrange(4), M64])
                   for i in range(1, 32)]+[rng.choice([sext(rng.getrandbits(32)), rng.getrandbits(64)]) for i in (0, 1)]
        gpr[31] = sext(0x80001000)
        spots = []
        for base in BASES:
            spot = rng.choice([0x80000000, 0xa0000000])+8*rng.randrange(20, RAM_SIZE//8-20)
            if rng.random() < .2:
                spot = (spot & ~0xfff)+rng.choice([0, 8, 16])+0x1000*(spot & 0x3fffff < 0x1000)
            if rng.random() < .15:
                spot = 0xa4001000+8*rng.randrange(100)
            else:
                spots.append(spot)
                low = (spot & 0x1fffffff)-128
                ram[low:low+256] = rng.randbytes(256)
            gpr[base] = sext(spot)
            if rng.random() < .5 and spot != 0xa4001000:        # 64-bit loads that find 32 bits
                for at in range(0 if spot not in spots else low, 0 if spot not in spots else low+256, 8):
                    ram[at:at+4] = bytes([ram[at+4] >> 7]*4).replace(b"\1", b"\xff")
        # Some games keep data in mapped pages. Two of them next to each other need not be so in RDRAM.
        tlb = {}
        if rng.random() < .25:
            for base in BASES[:4]:
                spot = gpr[base] & M32
                if spot >> 30 == 2 and spot & 0x1fffffff < RAM_SIZE:
                    page = rng.randrange(8, 1000)
                    apart = rng.choice([1, 1, 5])
                    tlb.update((page+i, (spot >> 12)+i*apart & 0x3ff | 0x80000) for i in (-1, 0, 1)
                               if rng.random() < .8)
                    gpr[base] = page << 12 | (spot & 0xfff if rng.random() < .5 else 8*rng.randrange(3))
                    for to in tlb.values():         # runs that go on in the other page
                        low = (to & 0x3ff) << 12
                        ram[low:low+64], ram[low+4032:low+4096] = rng.randbytes(64), rng.randbytes(64)
        # Compiled functions around some of those places.
        pages = {}
        for spot in spots:
            if rng.random() < .5:
                for page in (spot >> 12, (spot >> 12)+1 if rng.random() < .3 else spot >> 12):
                    cuts = sorted(rng.sample(range(0, 0x1001, 4), 8))
                    if rng.random() < .5:
                        low = max(0, (spot & 0xfff)-40)
                        cuts = sorted({low, low+4, low+28, *cuts})
                    pairs = [(page*0x1000+a, page*0x1000+b) for a, b in zip(cuts[::2], cuts[1::2])]
                    rng.shuffle(pairs)
                    other = page ^ 0x20000 if rng.random() < .2 else page
                    pages[other] = pairs if rng.random() < .85 else []
        fpr, fr = bytearray(rng.randbytes(256)), rng.randrange(2)
        for i in range(12):         # something to compare: equal, zeros and not a number
            struct.pack_into(">I", fpr, 4*rng.randrange(64), rng.choice([0, 1 << 31, 0x7fc00000, 0x3f800000, 0x3f800000]))
        fpr = bytes(fpr)
        # Count starts anywhere, and the next interrupt is far away or soon.
        start, per_op = rng.getrandbits(32), rng.choice([1, 2, 2, 3])
        limit = start+(rng.randrange(-20, 100) if rng.random() < .3 else 0x40000000) & M32
        epc, cop1 = 0x80000000+4*rng.getrandbits(20), rng.random() > .15
        # Registers that need more than 32 bits. Others are found on the way.
        wide = rng.choice([0, 0, 0, rng.getrandbits(32)])
        for i, r in enumerate(gpr):
            wide |= (r != sext(r)) << (i if i < 32 else 0)
        while True:
            model = Mips(gpr, fpr, fr, ram, start, limit, per_op, epc, cop1)
            model.tlb = tlb
            model.go_on(code, pc, pc)
            # MFC0 and MTC0 would show that Count was moved.
            move = not any(w >> 26 == 16 and w >> 11 & 31 == 9 for w in code)
            got = machine.run(code, pc, gpr, fpr, fr, bytes(ram), pages, trial < 300, model, start, move, wide)
            if got:
                break
            # It left behind a load. Everything has to be as it is there.
            at, reg = machine.widened
            assert not machine.wide >> reg & 1
            half = Mips(gpr, fpr, fr, ram, start, limit, per_op, epc, cop1)
            half.tlb = tlb
            half.run(code, pc, stop=at)
            machine.wide |= 1 << reg
            assert half.r == machine.registers() and any(half.r[i] != sext(half.r[i]) for i in ((reg,) if reg else (32, 33))), (trial, hex(pc), hex(at[0]), reg)
            wide, widened = machine.wide, widened+1
        early += limit != start+0x40000000 & M32
        where, end = (trial, hex(pc), [hex(w) for w in code]), model.end
        for i, (x, y) in enumerate(zip(model.r, got[0])):
            assert x == y, (*where, "r%d" % i, hex(x), hex(y), "ends", hex(end), hex(got[3]), hex(limit-start & M32), per_op)
        for i in range(0, 256, 4):
            assert model.fpr[i:i+4] == got[1][i:i+4], (*where, "fpr word", i//4, "FR", fr,
                                                       model.fpr[i:i+4].hex(), got[1][i:i+4].hex())
        assert bytes(model.ram) == got[2], (*where, "ram")
        assert model.io == machine.model.io and end == got[3], (hex(end), hex(got[3]), *where)
        assert got[7] == model.fcc, (*where, "compared", model.fcc)
        assert got[6] == model.count, (*where, "count", hex(got[6]), hex(model.count))
        # Whatever was stored over a function must have been reported, unless
        # the base is one that never points at code.
        for a, n, base in model.stores:
            if any(a < e and a+n > f for f, e in pages.get(a >> 12, ())):
                covered = any(x <= a and a+n <= x+m for x, m in machine.freed) or (a, n) in machine.by_c
                assert covered or base in BASES[4:], (*where, "unwatched", hex(a), n)
        for a, n in machine.freed:
            assert any(a < e and a+n > f for p in (a >> 12, a+n-1 >> 12) for f, e in pages.get(p, ())), \
                (*where, "reported without need")
        # A page is only left unwatched when no function can be near it.
        flags = machine.cpu.mem_read(CODE_PAGES, 2048)
        for page, functions in pages.items():
            index = page & 2047
            assert not functions or flags[index] and (not index or flags[index-1]), (*where, "flag", hex(page))
            cleared += not flags[index]
        freed += len(machine.freed)
        slow += machine.slow
        if trial < 300:
            guest += model.steps
            host += got[4]
    assert slow and freed and cleared and machine.followed and machine.resumed and widened
    print("PASS 1500 functions,", slow, "slow accesses,", freed, "stores over compiled code,", machine.followed, "linked jumps,", machine.resumed, "interrupts returned,", widened, "registers widened.",
          f"300 measured: {host} PPC for {guest} MIPS instructions ({host/guest:.2f} each)")


if __name__ == "__main__":
    main()
