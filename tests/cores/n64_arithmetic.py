"""Roots of singles for translated N64 code: exact, and no register lost."""
from pathlib import Path
import math
import random
import struct
import tempfile

from unicorn.ppc_const import UC_PPC_REG_MSR

from n64_dynacache import CORE, build
from nes_engine import SRC, DST, invoke


def step(x, error):
    """The same steps with an estimate as far off as the Wii's may be."""
    y = 1/math.sqrt(x)*(1+error)
    g, h = x*y, y*.5
    for _ in range(2):
        r = math.fma(-g, h, .5)
        g, h = math.fma(g, r, g), math.fma(h, r, h)
    return math.fma(math.fma(-g, g, x), h, g)


def main():
    rng = random.Random(64)
    single = lambda v: struct.unpack(">f", struct.pack(">f", v))[0]
    bits = lambda v: struct.unpack(">f", struct.pack(">I", v))[0]
    # Squares next to the middle of two singles are the hardest ones.
    hard = []
    for _ in range(40000):
        m = rng.randrange(1 << 23, 1 << 24)*2+1
        near = m*m >> 25 if m*m >> 49 else m*m >> 24
        hard += [float(near), float(near+1)]
    hard += [bits(rng.randrange(1, 0x7f800000)) for _ in range(40000)]
    for x in hard:
        for error in (-2**-12, 2**-12, rng.uniform(-2**-12, 2**-12)):
            assert single(step(x, error)) == single(math.sqrt(x)), (x, error)
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        (tmp/"routines.c").write_text("")
        (tmp/"replay.c").write_text("void roots(const float*,float*,unsigned,double*);\n"
                                    "void replay(const float *from,float *to,unsigned n,double *kept){roots(from,to,n,kept);}")
        (tmp/"roots.S").write_text("""
    .globl roots
roots:
    stwu 1,-32(1)
    mflr 0
    stw 0,36(1)
    stw 30,16(1)
    mtctr 5
    addi 3,3,-4
    addi 4,4,-4
    lfs 1,4(3)
    lfs 2,8(3)
    lfs 3,12(3)
    lfs 4,16(3)
1:  lfsu 0,4(3)
    bl ag_sqrtf
    stfsu 0,4(4)
    bdnz 1b
    stfs 1,0(6)
    stfs 2,4(6)
    stfs 3,8(6)
    stfs 4,12(6)
    lwz 30,16(1)
    lwz 0,36(1)
    mtlr 0
    addi 1,1,32
    blr
""")
        machine = build(tmp, False, (tmp/"roots.S",), assembly="arithmetic.S", linker=("--defsym=__udivmoddi4=0",))
        cpu = machine[0]
        cpu.reg_write(UC_PPC_REG_MSR, cpu.reg_read(UC_PPC_REG_MSR) | 0x2000)
    total = steps = 0
    special = [1., 2., 3., 4., 0., -0., math.inf, -math.inf, -1., -bits(1), bits(1), bits(0x7fffff), bits(0x7f7fffff), bits(0x00800000)]
    while hard:
        data, hard = struct.pack(">1000f", *(special+hard)[:1000]), hard[1000-len(special):]
        if len(hard) < 1000:
            break
        keep = 0x00260020
        out, n = invoke(machine, "replay", (SRC, DST, 1000, keep), {SRC: data, DST: bytes(4000), keep: bytes(16)}, True)
        assert out[keep] == data[:16]
        for x, got in zip(struct.unpack(">1000f", data), struct.unpack(">1000I", out[DST])):
            want = struct.unpack(">I", struct.pack(">f", math.sqrt(x)))[0] if x >= 0 else 0x7fc00000
            assert got == want, (x, hex(got), hex(want))
        total, steps = total+1000, steps+n
    print("PASS", total, "roots,", steps//total, "instructions each")


if __name__ == "__main__":
    main()
