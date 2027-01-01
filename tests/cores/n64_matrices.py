"""Check matrix command sequences against scalar and original paired Wii math."""
from fractions import Fraction
from pathlib import Path
import random
import re
import struct
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32
from unicorn.ppc_const import UC_PPC_REG_MSR
from nes_engine import BASE, STOP, SRC, DST, COEF, invoke
from n64_graphics import GFX, ZIG, model_paired_transfers


def original_kernels():
    """Encode the 3DMath.h and RSP.cpp loops as callable leaves for LLVM."""
    out = ".text\n"
    for name, unit, marker, regs in [("old_mul","3DMath.h","inline void MultMatrix",[5,4,3]),
                                      ("old_load","RSP.cpp","void RSP_LoadMatrix",[4,4,3])]:
        src = (GFX/unit).read_text()
        src = src[src.index("#elif defined(GEKKO)",src.index(marker)):]
        ops = re.findall(r'"(ps\w+)\s+([^\\]+)\\n"', src[:src.index("::")])
        assert len(ops) == (22 if name=="old_mul" else 8)
        out += f".globl {name}\n{name}:\n"
        for row in range(4):
            for op,args in ops:
                if op in ("psq_l","psq_st"):
                    args = args.replace("(%3*8+4)",str(row*8+4)).replace("(%3*8)",str(row*8))
                    args = args.replace("(%3*16+8)",str(row*16+8)).replace("(%3*16)",str(row*16))
                    d,off,idx,one,gqr = map(int,re.findall(r"\d+",args))
                    if name=="old_mul" and idx!=1:
                        off += 16*row
                    if name=="old_load" and idx==0:
                        off += 32
                    word = (56 if op=="psq_l" else 60)<<26 | d<<21 | regs[idx]<<16 | one<<15 | gqr<<12 | off
                else:
                    d,a,x,*tail = map(int,re.findall(r"\d+",args))
                    b,c = (x,0) if op=="ps_add" else (tail[0] if tail else 0,x)
                    word = 4<<26 | d<<21 | a<<16 | b<<11 | c<<6 | {"ps_add":21,"ps_muls0":12,"ps_madds0":14}[op]<<1
                out += f".long {word}\n"
        out += "blr\n"
    return out


def harness():
    g = (GFX/"gSP.cpp").read_text()
    return """
#define __GX__ 1
#define GEKKO 1
#define _BIG_ENDIAN 1
#define CHANGED_MATRIX 2
#define RSP_SegmentToPhysical(x) (x)
typedef float f32;
typedef unsigned u32;
typedef unsigned char u8;
struct State {
    struct { u32 modelViewi, stackSize; float modelView[32][4][4], projection[4][4], combined[4][4]; } matrix;
    struct { u32 mtx; } DMAOffsets;
    u32 changed, updates;
};
#define gSP (*(State*)0x280020)
static u8 *RDRAM=(u8*)0x200020;
static u32 RDRAMSize=8192;
static u32 G_MTX_PROJECTION, G_MTX_PUSH, G_MTX_LOAD=2;
static void _gSPUpdateCombW() { ++gSP.updates; }
static void CopyMatrix(float d[4][4],const float m[4][4]){
    for(int j=0;j<16;++j) d[j/4][j%4]=m[j/4][j%4];
}
extern "C" void old_load(float dst[4][4],const u8 *source);
extern "C" void old_mul(float dst[4][4],float a[4][4],float b[4][4]);
static void RSP_LoadMatrix(float d[4][4],u32 addr) {
#ifdef SCALAR
    const short *hi=(short*)(RDRAM+addr);
    const unsigned short *lo=(unsigned short*)(hi+16);
    for(int j=0;j<16;++j) d[j/4][j%4]=float(hi[j])+float(lo[j])/65536.f;
#else
    old_load(d,RDRAM+addr);
#endif
}
static void MultMatrix(float a[4][4],float b[4][4]) {
    float tmp[4][4];
#ifdef SCALAR
    for(int i=0;i<4;i++) for(int j=0;j<4;j++){
        float v=a[0][j]*b[i][0];
        for(int k=1;k<4;k++)
            asm("fmadds %0,%1,%2,%3" : "=f"(v) : "f"(a[k][j]),"f"(b[i][k]),"f"(v));
        tmp[i][j]=v;
    }
#else
    old_mul(tmp,a,b);
#endif
    CopyMatrix(a,tmp);
}
""" + g[g.index("f32 identityMatrix"):g.index("void gSPLoadUcodeEx(")] + (
        g[g.index("#if defined(__powerpc__) && defined(__GX__)"):g.index("#ifdef AG_GX_MATRICES\n#define AG_LIGHT_PPC")]) + (
        g[g.index("void gSPMatrix("):g.index("#if !defined(AG_MODES_PPC)\nvoid gSPViewport(")]) + """
typedef double f64;
#define GXprojZScale 0.125
#define GXprojZOffset -0.125
#define fabs __builtin_fabs
""" + g[g.index("static int matrixDepth("):g.index("static void _gSPUpdateCombW()")] + """
struct Depth {int ok; f32 row[2];};
extern "C" void depths(const f32 (*m)[4][4],Depth *out,u32 count){
    for(u32 j=0;j<count;j++) out[j].ok=matrixDepth(m[j],out[j].row);
}
extern "C" void replay(const u32 *ops,u32 count,u32 depth,u32 modern) {
    G_MTX_PROJECTION=modern ? 4 : 1;
    G_MTX_PUSH=modern ? 1 : 4;
    gSP.matrix.stackSize=depth;
    gSP.DMAOffsets.mtx=16;
    CopyMatrix(gSP.matrix.projection,identityMatrix);
    CopyMatrix(gSP.matrix.modelView[0],identityMatrix);
    gSP.changed=0x81;
    for(u32 j=0;j<count;j++){
        u32 op=ops[j], addr=op>>16;
        if(op&0x100) gSPDMAMatrix(addr,(op>>3)&31,op&1);
        else if(op&0x200) gSPCombineMatrices(op&1);
        else gSPMatrix(addr,op&7);
    }
}
"""


def build(tmp):
    (tmp/"old.S").write_text(original_kernels())
    (tmp/"test.cpp").write_text(harness())
    for path in (tmp/"test.cpp", tmp/"old.S", GFX/"vertices.S"):
        for name, flags in ([("scalar",["-DSCALAR","-DAFTERGLOW_PORTABLE"]),
                             ("old",["-DAFTERGLOW_PORTABLE"]),("native",[])]
                            if path.suffix==".cpp" else [(path.stem,[])]):
            subprocess.run([ZIG,"cc","-target","powerpc-freestanding-eabi","-O3","-ffreestanding",
                            "-fno-strict-aliasing","-fno-exceptions",*flags,"-c",path,"-o",name+path.suffix+".o"],
                           cwd=tmp,check=True)
    states = []
    for name in ("scalar","old","native"):
        subprocess.run([ZIG,"ld.lld","-m","elf32ppc","-Ttext=0x100000","-e","replay",
                        name+".cpp.o","old.S.o","vertices.S.o","-o","test.elf"],cwd=tmp,check=True)
        cpu=Uc(UC_ARCH_PPC,UC_MODE_BIG_ENDIAN|UC_MODE_PPC32)
        cpu.reg_write(UC_PPC_REG_MSR,cpu.reg_read(UC_PPC_REG_MSR)|0x2000)
        cpu.mem_map(BASE,0x210000)
        with (tmp/"test.elf").open("rb") as f:
            elf=ELFFile(f)
            for sec in elf.iter_sections():
                if sec["sh_flags"]&2 and sec.data_size:
                    assert sec["sh_addr"]+sec.data_size<STOP
                    cpu.mem_write(sec["sh_addr"],sec.data())
            symbols={s.name:s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
        states.append((cpu,symbols))
        model_paired_transfers(states[-1],("ag_matrix_mul","ag_matrix_fixed","old_mul","old_load"))
    return states


def depth_rows(state, rng):
    """The depth row against exact fractions, for the matrices that games use and others."""
    def mul(a, b):
        return [[sum(a[i][k]*b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]

    def f32(x):
        return struct.unpack(">f", struct.pack(">f", x))[0]
    identity = [[float(i == j) for j in range(4)] for i in range(4)]
    cases = []
    for i in range(400):
        near, far = rng.uniform(1, 50), rng.uniform(200, 20000)
        x, y = rng.uniform(.5, 3), rng.uniform(.5, 3)
        projection = [[x, 0, 0, 0], [0, y, 0, 0], [0, 0, (near+far)/(near-far), -1.], [0, 0, 2*near*far/(near-far), 0]]
        if i % 5 == 1:
            projection = [[.01, 0, 0, 0], [0, .01, 0, 0], [0, 0, -2/(far-near), 0], [0, 0, -(far+near)/(far-near), 1.]]
        model = [[rng.uniform(-2, 2) for _ in range(3)]+[0.] for _ in range(3)]+[[rng.uniform(-900, 900) for _ in range(3)]+[1.]]
        m = mul(model, projection)
        if i % 5 == 2:
            m = [[rng.uniform(-2, 2) for _ in range(4)] for _ in range(4)]
        if i % 20 == 3:
            m[rng.randrange(4)] = [0.]*4
        if i % 20 == 8:
            m[1] = m[0]
        if i == 13:
            m[1][2] = float("nan")
        cases.append([[f32(v) for v in row] for row in (identity if i == 9 else m)])
    data = struct.pack(f">{16*len(cases)}f", *(v for m in cases for row in m for v in row))
    out, cost = invoke(state, "depths", (SRC, DST, len(cases)), {SRC: data, DST: bytes(12*len(cases))}, True)
    used = 0
    for i, m in enumerate(cases):
        row = struct.unpack_from(">iff", out[DST], 12*i)
        if i == 13:
            assert not row[0]
            continue
        f = [[Fraction(v) for v in row] for row in m]

        def det(rows, cols):
            if not rows:
                return Fraction(1)
            return sum((-1)**k*f[rows[0]][col]*det(rows[1:], cols[:k]+cols[k+1:]) for k, col in enumerate(cols))
        minors = [det([0, 1, 2], [c for c in range(4) if c != k]) for k in range(4)]
        whole = det([0, 1, 2, 3], [0, 1, 2, 3])
        ok = whole != 0 and minors[2] != 0 and max(abs(minors[0]), abs(minors[1])) <= abs(minors[2])*Fraction(1, 10000)
        assert row[0] == ok, (i, m, row)
        if ok:
            want = Fraction(1, 8)-minors[3]/minors[2]/8, -whole/minors[2]/8
            assert all(abs(Fraction(a)-b) <= max(abs(b), Fraction(1, 100))/1000000 for a, b in zip(row[1:], want)), (i, row, list(map(float, want)))
        used += ok
    assert 150 < used < 390
    print("PASS depth rows of", len(cases), "matrices,", used, "usable,", cost//len(cases), "instructions each")


def main():
    with tempfile.TemporaryDirectory() as td:
        states=build(Path(td))
    depth_rows(states[-1],random.Random(7))
    rng=random.Random(42)
    total=0
    costs=[0,0,0]
    for i in range(120):
        data=bytearray(rng.randbytes(8192))
        for j in range(0,8192,2):
            struct.pack_into(">h",data,j,rng.randrange(-2,3))
        data[0:64]=bytes.fromhex("80007fff0000ffff")*8
        ops=[]
        depth=rng.choice((1,4,8,32))
        for j in range(rng.randrange(4,56)):
            k=rng.randrange(12)
            addr=rng.choice([0,8128,8190,2*rng.randrange(32,3900)]) if i<30 else 2*rng.randrange(32,3900)
            cmd=(rng.randrange(8) if k<8 else 0x200+rng.randrange(2) if k<10
                 else 0x100+rng.randrange(32)*8+rng.randrange(2))
            ops.append(addr<<16|cmd)
        ops.append(0x201)
        buffers={SRC:bytes(data),COEF:struct.pack(">%dI"%len(ops),*ops),DST:bytes(2304)}
        results=[invoke(state,"replay",(COEF,len(ops),depth,i&1),buffers,True) for state in states]
        for j,(result,count) in enumerate(results):
            if result!=results[0][0]:
                off=next(k for k,(x,y) in enumerate(zip(result[DST],results[0][0][DST])) if x!=y)
                raise AssertionError((i,j,off))
            costs[j]+=count
        total+=len(ops)
    assert costs[2]<costs[1]<costs[0]
    print("PASS",total,"matrix commands, complete stack, flags and callbacks. Scalar / paired / fused",costs)


if __name__=="__main__":
    main()
