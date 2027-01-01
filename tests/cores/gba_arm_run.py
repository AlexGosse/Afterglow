"""Random ARM programs in the GBA's work RAM and BIOS: arm.S with GBA-arm.cpp against GBA-arm.cpp alone.

Both run the same programs from event to event. Registers, flags, the two fetched instructions, the time and all of
the memory have to be the same after each.
"""
from pathlib import Path
import random
import struct
import sys
from tempfile import TemporaryDirectory

from unicorn import UC_HOOK_CODE
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_LR, UC_PPC_REG_PC
from gba_arm import alu
from gba_gb_render import CODE, INPUT, OUT, STACK
from gba_thumb import STOP, build_interpreter

WORK, INNER, FLAGS, IO, PROGRAM, ROM, BIOS = INPUT, INPUT + 0x40000, 0x3d0000, 0x3e0000, 0x3c0000, 0x500000, 0x3f0000
WORDS, ALL = 25, 0x81000  # with the video memory

source = alu + """
extern "C" void PREF_run(u32 steps) {
    const u32 *in = (const u32*)0x3c0000;
    u32 *p = (u32*)0x300000;
    ioMem=(u8*)0x3e0000;
    for (unsigned i=0; i<1024; ++i) ioReadable[i]=1;
    for (unsigned i=0; i<256; ++i) cpuBitsSet[i]=__builtin_popcount(i);
    GBA_InitMemoryPages();
    bios=(u8*)0x3f0000; map[0]={bios,0x3fff};
    map[2]={workRAM,0x3ffff}; map[3]={internalRAM,0x7fff}; map[4]={ioMem,0x3ff}; map[8]={rom,0x1ffffff};
    for (unsigned r=0; r<16; ++r) reg[r].I=in[r];
    gbaFlags.N=in[16]&1; gbaFlags.Z=in[17]&1; gbaFlags.C=in[18]&1; gbaFlags.V=in[19]&1;
    armNextPC=reg[15].I; reg[15].I+=4;
    ARM_PREFETCH;
    armState=true; holdState=false; SWITicks=0; cheatsEnabled=false; hooks=smc=0;
    busPrefetch=false; busPrefetchCount=0; busPrefetchEnable=in[20]&1;
    cpuTotalTicks=0;
    for (u32 n=0; n<steps; ++n) {
        cpuNextEvent=cpuTotalTicks+in[21+n];
        *p++=armExecute();
        for (unsigned r=0; r<16; ++r) *p++=reg[r].I;
        *p++=(gbaFlags.N<<3)|(gbaFlags.Z<<2)|(gbaFlags.C<<1)|gbaFlags.V;
        *p++=armNextPC; *p++=cpuPrefetch[0]; *p++=cpuPrefetch[1]; *p++=cpuTotalTicks;
        *p++=busPrefetchCount; *p++=armState; *p++=hooks;
    }
}
"""


def program(rng, length, cartridge):
    """r0 to r3 and r13 point somewhere, r11 is small; the rest holds anything. r3 is only read in the cartridge."""
    free = [4, 5, 6, 7, 8, 9, 10, 12, 14]
    some = lambda: rng.randrange(16)
    out = []
    for i in range(length - 1):
        cond = 14 if rng.random() < .75 else rng.randrange(16)
        kind = rng.random()
        rd = rng.choice(free)
        if kind < .45:
            op = rng.randrange(16)
            s = 1 if 8 <= op < 12 else rng.randrange(2)
            code = op << 21 | s << 20 | some() << 16 | (rd if not 8 <= op < 12 else 0) << 12
            form = rng.randrange(4)
            if form == 0:
                code |= 1 << 25 | rng.randrange(4096)
            elif form == 1:
                # ROR by more than 32 isn't defined in the C++ of GBA-arm.cpp; r11 is less
                shift = rng.randrange(4)
                code |= shift << 5 | some() | 1 << 4 | (11 if shift == 3 else rng.choice([11, 11, some()])) << 8
            elif form == 2:
                code |= some()
            else:
                code |= rng.randrange(256) << 4 & 0xfe0 | some()
        elif kind < .53:
            op = rng.choice([0, 1, 4, 5, 6, 7])
            lower = rng.choice([r for r in free if r != rd])
            code = op << 21 | rng.randrange(2) << 20 | rd << 16 | lower << 12 | rng.randrange(15) << 8 | 9 << 4 | rng.randrange(15)
        elif kind < .88:
            pre, up, load = rng.randrange(2), rng.randrange(2), rng.randrange(2)
            write = rng.randrange(2) if pre else 0
            rn = rng.choice([0, 1, 2, 3, 13])
            load |= rn == 3 and cartridge
            if load and rng.random() < .05 and (write or not pre):
                write, pre = 0, 1           # Rn is never lost: another one is loaded
            reg = rd if load else some() % 15
            code = pre << 24 | up << 23 | write << 21 | load << 20 | rn << 16 | reg << 12
            if rng.random() < .65:
                code |= 1 << 26 | rng.randrange(2) << 22
                if rng.randrange(2):
                    code |= 1 << 25 | 11 | rng.choice([0, 1, 1, 2, 3]) << 7 | rng.choice([0, 0, 1, 2]) << 5
                    if not code >> 7 & 31:
                        code &= ~(3 << 5)   # LSR and ASR by 0 stand for 32
                else:
                    code |= rng.randrange(40) * rng.choice([1, 4])
            else:
                half = rng.choice([1, 2, 3]) if load else 1
                code |= 0x90 | half << 5
                if rng.randrange(2):
                    offset = rng.randrange(64) * rng.choice([1, 2])
                    code |= 1 << 22 | offset >> 4 << 8 | offset & 15
                else:
                    code |= 11
        elif kind < .96:
            load = rng.randrange(2)
            code = 4 << 25 | rng.randrange(4) << 23 | rng.randrange(2) << 21 | load << 20
            code |= rng.choice([0, 1, 2, 13] if cartridge else [0, 1, 2, 3, 13]) << 16
            code |= sum(1 << r for r in (free if load else range(15)) if rng.randrange(3) == 0) or 1 << 4
        else:
            target = rng.randrange(length)
            code = 5 << 25 | rng.randrange(2) << 24 | (target - i - 2) & 0xffffff
        out.append(cond << 28 | code)
    out.append(0xea000000 | (-length - 1) & 0xffffff)
    return out


def main(count=250, start=0, single=0):
    # single=1 goes one instruction at a time, to find the first wrong one
    with TemporaryDirectory() as tmp:
        cpu, symbols = build_interpreter(Path(tmp), source)
    image = bytes(cpu.mem_read(CODE, STOP - CODE))
    fill = random.Random(5).randbytes(ALL)
    cpu.mem_write(ROM, random.Random(6).randbytes(0x20000))
    steps, total, skipped = 600 if single else 40, 0, 0
    for seed in range(start, start + count):
        rng = random.Random(seed)
        base = rng.choice([0x03000000, 0x02000000]) + rng.choice([0x1000, 0x7f000, 0x6000 + rng.randrange(64) * 4, 0x7ff0])
        if seed % 5 == 4:
            base = 0x100
        code = program(rng, rng.choice([8, 30, 120]), seed % 2)
        places = [0x03002000, 0x03003000, 0x02010000, 0x02020000, 0x07000100, 0x03007f00, 0x0203fff8, 0x05000080, 0x06000400]
        regs = [rng.choice([0, 1, 0x80000000, 0xffffffff, rng.randrange(1 << 32)]) for _ in range(16)]
        for r in (0, 1, 2, 3, 13):
            regs[r] = rng.choice(places[:4] if rng.random() < .6 else places) + rng.choice([0, 0, 0, 2, 1])
        if seed % 2:
            regs[3] = rng.choice([0x080000c0, 0x08000200, 0x0800c0c0, 0x09000000, 0x0a000300]) + rng.randrange(5)
        regs[11] = rng.randrange(33)
        regs[15] = base
        slices = [rng.choice([1, 2, 7, 60, 300, 1200]) for _ in range(steps)]
        if single:
            slices = [1] * steps
        state = struct.pack(">21I", *regs, *(rng.randrange(2) for _ in range(5))) + struct.pack(f">{steps}I", *slices)
        flags = bytes(rng.randrange(40) == 0 for _ in range(1024)) * 64 if seed % 4 == 0 else bytes(65536)
        memory = bytearray(fill)
        cpu.mem_write(BIOS, struct.pack(f"<{len(code)}I", *code))
        for i, word in enumerate(code):
            if not base >> 24:
                break
            at = base + i * 4
            at = at & 0x7ffc | 0x40000 if base >> 24 == 3 else at & 0x3fffc
            memory[at:at + 4] = word.to_bytes(4, "little")
        seen = []
        for variant in ("ref_run", "ppc_run"):
            cpu.mem_write(CODE, image)
            cpu.mem_write(WORK, bytes(memory))
            cpu.mem_write(FLAGS, flags)
            cpu.mem_write(IO, bytes(1024))
            cpu.mem_write(PROGRAM, state)
            cpu.mem_write(OUT, bytes(steps * WORDS * 4))
            kept = {r: 0xbb000000 + r for r in range(14, 32)}
            for r, value in kept.items():
                cpu.reg_write(UC_PPC_REG_0 + r, value)
            cpu.reg_write(UC_PPC_REG_0 + 1, STACK)
            cpu.reg_write(UC_PPC_REG_0 + 3, steps)
            cpu.reg_write(UC_PPC_REG_LR, STOP)
            try:
                cpu.emu_start(symbols[variant], STOP, timeout=5000000)
                assert cpu.reg_read(UC_PPC_REG_PC) == STOP, "stuck"
            except Exception as error:
                if variant == "ref_run":
                    break               # a program that ran into its own stores
                raise AssertionError((seed, variant, hex(cpu.reg_read(UC_PPC_REG_PC)), str(error)))
            assert all(cpu.reg_read(UC_PPC_REG_0 + r) == v for r, v in kept.items())
            seen.append((struct.unpack(f">{steps * WORDS}I", cpu.mem_read(OUT, steps * WORDS * 4)), bytes(cpu.mem_read(WORK, ALL))))
        if not seen:
            skipped += 1
            continue
        (a, am), (b, bm) = seen
        for n in range(steps):
            if a[n * WORDS:n * WORDS + WORDS] != b[n * WORDS:n * WORDS + WORDS]:
                before = a[max(n - 1, 0) * WORDS:max(n - 1, 0) * WORDS + WORDS]
                print("seed", seed, "base", hex(base), "slice", n, slices[n])
                for name, line in (("before", before), ("ref", a[n * WORDS:][:WORDS]), ("asm", b[n * WORDS:][:WORDS])):
                    print(f"{name:7}", " ".join(f"{v:08x}" for v in line))
                at = (before[18] - 4 - base) // 4
                print("next", [f"{w:08x}" for w in code[max(at, 0):at + 8]])
                sys.exit("FAIL")
        assert am == bm, (seed, [hex(i) for i in range(ALL) if am[i] != bm[i]][:8])
        total += a[(steps - 1) * WORDS + 21]
    assert skipped < count / 5, skipped
    print(f"PASS {count - skipped} random ARM programs in work RAM and the BIOS, {total} cycles: registers, flags, time and memory")


if __name__ == "__main__":
    main(*map(int, sys.argv[1:]))
