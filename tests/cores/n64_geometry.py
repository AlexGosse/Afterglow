"""Compare geometry setup commands on PPC with modeled Broadway paired transfers.

The libogc normalization boundary records its argument and leaves the vector
untouched so that all input components can be compared exactly.
"""
from pathlib import Path
import random
import re
import struct
import tempfile

from unicorn.ppc_const import UC_PPC_REG_MSR
from nes_engine import build, invoke, SRC, DST, COEF, DELTA
from n64_graphics import GFX, model_paired_transfers

NAMES = ("Viewport", "Light", "LightAcclaim", "LookAt", "ModifyVertex",
         "LightColor", "NumLights", "PopMatrix", "PopMatrixN")


def source():
    sp, gbi, rsp = [(GFX / (n + ".h")).read_text() for n in ("gSP", "GBI", "RSP")]
    cpp = (GFX / "gSP.cpp").read_text()
    code = r"""
typedef signed char s8;
typedef unsigned char u8;
typedef signed short s16;
typedef unsigned short u16;
typedef unsigned u32;
typedef int s32;
typedef float f32;
typedef float guVector;
struct gDPTile;
#define _BIG_ENDIAN 1
#define __GX__ 1
#define NULL 0
#define _SHIFTR(v,s,n) (((v)>>(s))&((1u<<(n))-1))
#define _FIXED2FLOAT(v,b) ((float)(v)*FIXED2FLOATRECIP##b)
// GBI.h uses one scalar GQR2 load per channel. LLVM lacks the mnemonic.
static inline float GXcastu8f32(u8 x) {
    float y;
    asm(".long (56<<26)|(%0<<21)|(%1<<16)|(1<<15)|(2<<12)" : "=f"(y) : "b"(&x) : "memory");
    return y;
}
__attribute__((noinline)) void guVecNormalize(guVector *v) {
    *(volatile unsigned*)0x2c0020=(unsigned)v;
}
"""
    code += sp[sp.index("#define CHANGED_VIEWPORT"):sp.index('#include "gbi_abi.h"')]
    code += gbi[gbi.index("struct Light\n"):gbi.index("extern GBIInfo")]
    code += "\n".join(re.findall(r"^#define (?:FIXED2FLOATRECIP\d+|G_MWO_POINT_\w+)\s+.*$", gbi, re.M))
    code += "\n" + re.search(r"^#define RSP_SegmentToPhysical.*", rsp, re.M).group()
    code += r"""
asm(".globl gSP,GBI\n.set gSP,0x280020\n.set GBI,0x240020");
extern "C" {
extern gSPInfo gSP;
extern GBIInfo GBI;
u8 *RDRAM=(u8*)0x200020;
u32 RDRAMSize=4096;
"""
    code += cpp[cpp.index("static_assert(__builtin_offsetof(gSPInfo, segment) == 0 &&"):
                cpp.index("#else\nvoid gSPLight(")]
    for name in NAMES:
        start = cpp.index("void gSP"+name+"(")
        code += "\n" + cpp[start:cpp.index("\n}",start)+2].replace("void gSP","void ref_gSP")
    return code + "\n}\n"


def main():
    with tempfile.TemporaryDirectory() as tmp:
        state = build(Path(tmp), False, source, "gSPLight", GFX/"geometry.S", "gSPViewport")
    cpu, symbols = state
    assert symbols["gSP"] == DST and symbols["GBI"] == COEF
    cpu.reg_write(UC_PPC_REG_MSR, cpu.reg_read(UC_PPC_REG_MSR) | 0x2000)
    model_paired_transfers(state, ["gSP"+name for name in NAMES[:6]] +
                           ["ref_gSP"+name for name in ("Light", "LightAcclaim", "ModifyVertex", "LightColor")])
    rng = random.Random(510)
    totals = {name:[0,0] for name in NAMES}
    for i in range(150):
        ram = bytearray(rng.randbytes(4096))
        gbi = bytearray(1152)
        sp = bytearray(rng.randbytes(17228))
        struct.pack_into(">I", gbi, 1032, COEF+1088 if i%3 else 0)
        struct.pack_into(">I", gbi, 1108, i%2)
        struct.pack_into(">16I", sp, 0, *[rng.randrange(4096) for _ in range(16)])
        struct.pack_into(">I", sp, 64, i%32)
        struct.pack_into(">ff", sp, 17044, (0.,0.5,1.,0.75)[i%4],rng.uniform(-2,2))
        seg = rng.randrange(16)
        target = (rng.randrange(512)*8 if i<60 else
                  (4080,4084,4085,4095,1,rng.randrange(4096))[i%6])
        base = struct.unpack_from(">I",sp,seg*4)[0]
        addr = (0xc0+seg)<<24 | ((target-base)&0xffffff)
        if i%5==1 and target<=4084:
            ram[target+8:target+10] = bytes(2)
        inp = {DST:bytes(sp),SRC:bytes(ram),COEF:bytes(gbi),DELTA:bytes(4)}
        color = rng.getrandbits(32)
        slot = i%8 if i<60 else rng.randrange(-2,11)
        cases = [(addr,), (addr,slot+1), (addr,slot), (addr,i%2),
                 (rng.randrange(256),16+4*(i%(2 if i<60 else 5)),color),
                 (slot+1,color), (slot,), (0,), (0,(i%8 if i<60 else rng.randrange(40)))]
        for name, args in zip(NAMES,cases):
            out = [invoke(state, prefix+"gSP"+name, args, inp, i<60) for prefix in ("ref_","")]
            for a,x in out[0][0].items():
                y=out[1][0][a]
                if x!=y:
                    pos=next(j for j,v in enumerate(x) if v!=y[j])
                    raise AssertionError((name,i,hex(a),pos,x[pos:pos+8],y[pos:pos+8]))
            for k in range(2):
                totals[name][k] += out[k][1]
    print("PASS",len(NAMES)*150,"geometry commands, first 60 each C++ / PPC",totals)
    assert sum(x[1] for x in totals.values()) < sum(x[0] for x in totals.values())


if __name__ == "__main__":
    main()
