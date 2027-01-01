"""Run both glN64_GX TMEM paths as big-endian PowerPC with synthetic texture bytes."""
from pathlib import Path
import random
import re
import struct
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32
from unicorn import UC_HOOK_CODE
from unicorn.ppc_const import UC_PPC_REG_MSR, UC_PPC_REG_FPR0, UC_PPC_REG_0
from nes_engine import BASE, STOP, SRC, DST, COEF, invoke
from nes_filter import invoke as invoke_large
from n64 import CORE, ZIG

GFX = CORE / "glN64_GX"


def gx_wrapper():
    """Compile the portable and assembly-backed production loops without GX cache ops."""
    texture = (GFX / "Textures.cpp").read_text()
    convert = (GFX / "convert.h").read_text()
    getters = texture[texture.index("typedef u32 (*GetTexelFunc"):texture.index("inline u32 GetCI4IA_RGBA4444")]
    tables = convert[convert.index("const static unsigned char Three2Four"):convert.index("const static unsigned char One2Eight")]
    rows = texture[texture.index("#if defined(__powerpc__) && defined(__GX__)"):texture.index("void TextureCache_LoadBackground")]
    bg, normal = texture.split("#ifdef AG_GX_ROWS")[1:]
    code = """
#define __GX__ 1
#define min(a,b) ((a)<(b)?(a):(b))
#define NULL 0
#define _sync() ((void)0)
#define TMEM ((u64*)0x200020)
#define RDRAM ((u8*)TMEM)
typedef unsigned short u16;
typedef int s32;
static struct {struct {s32 k0,k1,k2,k3;} convert;} gDP;
struct CachedTexture {u32 realWidth, realHeight, tMem, palette;};
""" + tables + getters + rows + """
extern "C" void GXTEST(u8 *dest, u32 index, u32 bg, const u32 *p) {
    GetTexelFunc functions[] = {
        GXGetIA31_IA4, GXGetI4_IA4, GXGetIA44_IA4,
        GXGetCI4IA_IA8, GXGetCI8IA_IA8, GXGetCI16IA_IA8,
        GXGetCI4RGBA_RGB5A3, GXGetCI8RGBA_RGB5A3, GXGetCI16RGBA_RGB5A3,
        GXGetI8_IA8, GXGetIA88_IA8, GXGetRGBA5551_RGB5A3, GXGetRGBA8888_RGBA8, GXGetUYVY8888_RGBA8
    };
    gDP.convert.k0=p[16]; gDP.convert.k1=p[17]; gDP.convert.k2=p[18]; gDP.convert.k3=p[19];
    u32 GXsize = index < 3 ? 1 : index >= 12 ? 4 : 2;
    GetTexelFunc GetTexel = functions[index];
    CachedTexture tex = {p[0],p[1],p[2],p[3]};
    CachedTexture *texInfo = &tex;
    u32 x,y,i,j,k,l,tx,ty,line=p[4],bpl=p[5],wrapS=p[6],wrapT=p[7];
    u16 clampSClamp=p[8],maskSMask=p[9],mirrorSBit=p[10],postClampS=p[11];
    u16 clampTClamp=p[12],maskTMask=p[13],mirrorTBit=p[14],postClampT=p[15];
    if(bg) {
        u8 *src;
        struct { struct { u32 address; } bgImage; } gSP = {{p[2]}};
#ifdef AG_GX_ROWS
""" + bg[:bg.index("\n\t}\n")] + """
        }
    } else {
        u64 *src;
#ifdef AG_GX_ROWS
""" + normal[:normal.index("\n\t}\n")] + """
        }
    }
}
"""
    return "\n".join(line for line in code.splitlines() if "__asm__ volatile" not in line)


def check_gx(state, rng):
    assert SRC == 0x200020
    count = 0
    # The C++ wrappers omit cache operations. Native counts include
    # dcbz/dcbf. This checks transferred bytes, not physical cache timing.
    totals={}
    for index in range(14):
        for bg in (0, 1):
            for case in range(25):
                width = rng.choice([1, 7, 8, 11, 16, 29])
                height = rng.choice([1, 3, 4, 7, 13])
                axes = []
                for axis in range(2):
                    wrap = rng.choice([2, 4, 8, 16, 32])
                    axes.extend([rng.choice([1, 5, 15, 65535]), wrap-1,
                                 rng.choice([0, wrap]), rng.choice([3, 13, 65535])])
                measure = index in (1, 6, 11, 12, 13) and case in (0,1)
                if measure:
                    width = height = 16
                    axes = ([15, 15, 0, 65535] if case==0 else [9,7,8,6]) * 2
                if case==24:
                    width=height=32
                    axes=[31,31,0,65535]*2
                args = [width, height, rng.randrange(512), rng.randrange(16), rng.randrange(1, 16),
                        128, rng.randrange(1, 32), rng.randrange(1, 16), *axes]
                if case==24:
                    args[2:8]=[0,0,16,128,32,32]
                if measure:
                    args[6:8]=[16,16] if case==0 else [11,7]
                buffers = {SRC: rng.randbytes(8192), DST: rng.randbytes(4096),
                           COEF: struct.pack(">16I4i", *args, *(rng.randrange(-512,512) for _ in range(4)))}
                outputs = [invoke(state, prefix+"_gx", (DST, index, bg, COEF), buffers, True)
                           for prefix in ("ref", "previous", "native")]
                assert outputs[0][0] == outputs[1][0] == outputs[2][0], (index, bg, args)
                label = "32x32" if case==24 else "varied"
                if measure:
                    label="16x16 mapped" if case else "16x16 plain"
                group=("bg" if bg else "TMEM", label)
                tally=totals.setdefault(group,[0,0,0])
                for k,(_,steps) in enumerate(outputs):
                    tally[k]+=steps
                count += 1
    for name,tally in totals.items():
        print("GX",name,"C++ / PPC rows / PPC tiles",tally)
        assert tally[2]<tally[1]<tally[0],(name,tally)
    print("PASS N64 GX", count, "textures, all 14 row kernels, wrap/mirror/clamp and ABI")


def depth_wrapper():
    src = (GFX / "DepthCopy.cpp").read_text()
    decls = src[src.index("#if defined(__powerpc__)"):src.index("// Not sure if these really help")]
    encode = src[src.index("static inline u16 _dcEncode"):src.index("static inline u32 _dcZ24")]
    lut = src[src.index("#ifdef AG_DEPTH_PPC"):src.index("dc.lutValid = TRUE;")]
    convert = src[src.index("static void _dcConvert"):src.index("void DepthCopy_Reset")]
    clear = src[src.index("#ifdef AG_DEPTH_PPC\n\tag_depth_fill"):src.index("FrameBuffer_RestampMarkers")]
    return """
#define DC_LUT_ENTRIES 65536
#define DC_PREFETCH(x) __asm__ volatile("dcbt 0,%0" : : "r"(x))
#define DC_CLAIM(x) __asm__ volatile("dcbz 0,%0" : : "r"(x) : "memory")
typedef int BOOL;
""" + decls + encode + """
extern "C" void LUT(u16 *dcLut, u32 z0, u32 k, u32 zFar, u16 clearWord) {
""" + lut + """
}
static const u16 *dcBuf, *dcLut;
""" + convert + """
extern "C" void CONVERT(u16 *dst, const u16 *src, const u16 *table, u32 width, u32 height) {
    dcBuf = src;
    dcLut = table;
    _dcConvert(dst,width,height);
}
extern "C" void CLEAR(u16 *p, u32 count, u16 word) {
""" + clear + """
}
"""


def check_depth(state, rng):
    count = 0

    def check(name, args, buffers, measure=False):
        nonlocal count
        a, b = [invoke(state, prefix+name, args, buffers, measure)
                for prefix in ("ref_", "native_")]
        assert a[0] == b[0], (name, args)
        if measure:
            print("Depth", name, args, "C++ / PPC", a[1], b[1])
        count += 1

    for near, scale, far in [(0, 66977795, 0xffffff), (0, 0, 0), (0, 0xffffffff, 0xffff00),
                             (0x7fffff, 0x17ffffff, 0xb00080), (0x700000, 99, 0x700000),
                             (0x3000, 45000000, 0x123456), (0x900000, 90000, 0x400080)]:
        # Full 65,536-entry C++ table exceeds the small harness's 2M instruction cap.
        measure = far == 0xffffff
        args = (DST, near, scale, far, 0xfffc)
        a, b = [invoke_large(state, name, args, bytes(131072), measure)
                for name in ("ref_lut", "native_lut")]
        assert a[0] == b[0], args
        if measure:
            print("Depth LUT C++ / PPC", a[1], b[1])
        count += 1
    lut = rng.randbytes(131072)
    for width, height in [(0, 4), (4, 0), (4, 4), (7, 9), (12, 4), (20, 16), (32, 16),
                          (64, 32), (160, 4), (320, 240)]:
        size = width*height*2
        for offset in (0, 2, 8, 24):
            check("convert", (DST+offset, SRC, COEF, width, height),
                  {SRC: rng.randbytes(size), COEF: lut, DST: rng.randbytes(size+offset)},
                  width == 64 and offset == 0)
    for pixels in [*range(34), 255, 256, 4096, 320*240]:
        for offset in (0, 2):
            check("clear", (DST+offset, pixels, rng.randrange(65536)),
                  {DST: rng.randbytes(pixels*2+offset)}, pixels == 4096 and offset == 0)
    print("PASS N64 GX depth", count, "lookup tables, tile conversions and clear spans")


def rsp_wrapper():
    src = (GFX / "RSP.cpp").read_text()
    turbo = (GFX / "Turbo3D.cpp").read_text()
    rdp = turbo[turbo.index("#if defined(__powerpc__)"):turbo.index("static void Turbo3D_LoadGlobState")]
    run = turbo[turbo.index("void RunTurbo3D()"):]
    header = (GFX / "RSP.h").read_text()
    rsp = header[header.index("typedef struct"):header.index("extern RSPInfo")]
    defs = src[src.index("#if defined(__powerpc__)"):src.index("void RSP_ProcessDList()")]
    loop = src[src.index("if (GBI.current && (GBI.current->type == F5Rogue ||"):]
    loop = loop[:loop.index("/*\tif (OGL.frameBufferTextures")]
    return """
#undef RDRAM
#define _SHIFTR(w,s,n) (((w)>>(s))&((1u<<(n))-1))
namespace RSP_NS {
""" + rsp + """
typedef void (*GBIFunc)(u32,u32);
enum { F5Rogue=1, F5Indi_Naboo, Turbo3D };
struct Microcode {u32 type;};
static struct {GBIFunc cmd[256]; Microcode *current;} GBI;
static RSPInfo RSP;
static u8 *RDRAM;
static u32 RDRAMSize;
static u32 *logPtr, events;
static bool factor;
#define RSP_SegmentToPhysical(x) (x)
""" + defs + rdp + """
// Keep the tiny test doubles out of line in both builds. The production
// handlers load complete objects and call into the graphics backend.
static __attribute__((noinline)) void Turbo3D_LoadGlobState(u32 addr) {
    u32 *event = logPtr + (events++)*7;
    event[0] = addr;
    event[1] = RSP.PC[RSP.PCi];
    event[6] = 10;
    Turbo3D_ProcessRDP(addr);
}
static __attribute__((noinline)) void Turbo3D_LoadObject(u32 obj, u32 vertex, u32 tris) {
    u32 *event = logPtr + (events++)*7;
    event[0] = obj;
    event[1] = vertex;
    event[2] = tris;
    event[3] = RSP.PC[RSP.PCi];
    event[6] = 11;
    Turbo3D_ProcessRDP(obj);
}
""" + run + """
static void empty(u32,u32) {}
template<unsigned which> static void record(u32 w0, u32 w1) {
    u32 *log = logPtr + (events++)*7;
    log[0] = w0;
    log[1] = w1;
    log[2] = RSP.PC[RSP.PCi];
    log[3] = RSP.PCi;
    log[4] = RSP.cmd;
    log[5] = RSP.nextCmd;
    log[6] = which;
    switch (RSP.cmd) {
    case 0xfa: RSP.PC[RSP.PCi] = w1 - (factor ? 8 : 0); break;
    case 0xfb: RSP.count = (w0 & 255) + 1; // Counted call, includes current command.
               if (factor) RSP.PC[RSP.PCi] += 8; // Count expiry pops after advancing child.
    case 0xfd: RSP.PC[++RSP.PCi] = w1 - (factor ? 8 : 0); break;
    case 0xfe: --RSP.PCi; break;
    case 0xff: GBI.cmd[w1&255] = record<9>; break;
    case 0xfc: RSP.halt = 1; break;
    }
    if(events >= 512) RSP.halt = 1;
}
extern "C" void DISPATCH(u32 *out, u8 *ram, u32 size, u32 mode, u32 pc, u32 stack, u32 count, u32 halt) {
    RDRAM = ram;
    RDRAMSize = size;
    Microcode ucode = {mode};
    GBI.current = mode ? &ucode : 0;
    factor = mode == F5Rogue || mode == F5Indi_Naboo;
    GBIFunc handlers[4] = { record<0>, record<1>, record<2>, record<3> };
    for (unsigned j=0;j<256;j++) GBI.cmd[j] = handlers[j%4];
    GBI.cmd[0xee] = empty;
    RSP.PCi = stack;
    for (unsigned j=0;j<18;j++) RSP.PC[j] = j==stack ? pc : 0;
    RSP.count = count;
    RSP.cmd = RSP.nextCmd = RSP.busy = 0;
    RSP.halt = halt;
    logPtr = out+25;
    events = 0;
""" + loop + """
    for (unsigned j=0;j<18;j++) out[j] = RSP.PC[j];
    out[18] = RSP.PCi;
    out[19] = RSP.halt;
    out[20] = RSP.cmd;
    out[21] = RSP.nextCmd;
    out[22] = RSP.count;
    out[23] = events;
    out[24] = RSP.busy;
}
}
"""


def check_rsp(state, rng):
    count = 0

    def check(mode, commands, start=0, stack=0, span=0xffffffff, halt=0, measure=False):
        nonlocal count
        data = b"".join(struct.pack(">II", op, arg) for op, arg in commands)
        args = (DST, SRC, len(data), mode, start, stack, span, halt)
        buffers = {SRC: data+bytes(8), DST: bytes((25+512*7)*4)}
        a, b = [invoke(state, prefix+"_dispatch", args, buffers, measure)
                for prefix in ("ref", "native")]
        assert a[0] == b[0], (mode, commands[:4], start, stack, span)
        assert struct.unpack_from(">I", b[0][DST], 23*4)[0] < 512
        if measure:
            print("RSP dispatch mode", mode, "C++ / PPC", a[1], b[1])
        count += 1

    stop = (0xfc000000, 42)
    for mode in (0, 1, 2):
        check(mode, [])
        check(mode, [stop])
        check(mode, [stop], halt=1)
        check(mode, [stop], start=8)
        check(mode, [stop, (0x86000000, 0)], start=8, stack=17)
        check(mode, [(0xff000000, 0x41), (0x41000000, 3), stop])
        check(mode, [(0xfa000000, 16), (0, 0), stop])
        check(mode, [(0xfd000000, 16), stop, (0x20000000, 3), (0xfe000000, 0)])
        check(mode, [(0xfb000002, 16), stop, (0x40000000, 3), (0x31000000, 2)])
        check(mode, [stop, (0x88000000, 7)], start=8, stack=1, span=1)
        check(mode, [(0xee000000, 0)]*512+[stop], measure=mode in (0, 1))
        for n in range(1, 65):
            check(mode, [(rng.randrange(0xfa000000), rng.getrandbits(32)) for _ in range(n)]+[stop],
                  stack=rng.randrange(18))
    # Turbo3D object calls nest RDP lists using a different terminator.
    check(3, [])
    check(3, [stop, stop, stop], start=8, halt=1)
    check(3, [stop, stop, stop], start=8)
    check(3, [stop, (16, 0), stop], start=8)
    for n in range(1, 64):
        packets = [(0, 0)]
        base = 8+16*(n+1)
        for j in range(n):
            packets.extend([(base if j%2 else 0, base+24), (rng.getrandbits(32), rng.getrandbits(32))])
        packets.extend([(0, 0), (0, 0), (0x43000000, 3), (0x21000000, 2), (0, 0),
                        (0x26000000, 66), (0x01000000, 0xff000000)])
        check(3, packets, start=8, stack=n%18, measure=n==48)
    # Malformed list boundaries: the native loop must not wrap the PC or pop
    # below the bottom of the stack. Avoid executing undefined portable accesses.
    for mode in (0, 1):
        for pc, stack, span in [(0xfffffff8, 0, 0xffffffff), (0, 18, 0xffffffff), (0, 0, 1)]:
            out, _ = invoke(state, "native_dispatch", (DST, SRC, 8, mode, pc, stack, span, 0),
                            {SRC: bytes(8), DST: bytes((25+512*7)*4)}, False)
            fields = struct.unpack_from(">25I", out[DST])
            assert fields[18] == stack and fields[21] == 0
            assert fields[23] == int(pc == stack == 0)
    print("PASS N64 RSP", count, "dispatch traces and 6 native boundary cases")


def rdp_wrapper():
    """Use the real gDP.h signatures and capture arguments, including float bits."""
    src = (GFX / "RDP.cpp").read_text()
    gdp = (GFX / "gDP.h").read_text()
    gbi = (GFX / "GBI.h").read_text()
    declarations = gdp[gdp.index("// rdp.S decodes"):gdp.rindex("#endif")]
    handlers = src[src.index("#ifdef AG_RDP_PPC"):src.index("// The stripped S2DEX")]
    calls = re.findall(r"^void (RDP_\w+)\(", handlers, re.M)
    assert len(calls) == 27
    code = """
#undef _SHIFTR
namespace RDP_NS {
typedef float f32;
typedef signed short s16;
static volatile u32 *const results = (volatile u32 *)0x280020;
""" + gbi[gbi.index("#define FIXED2FLOATRECIP1"):gbi.index("static inline f32 GXcastu8f32")]
    code += gbi[gbi.index("#define _SHIFTL("):gbi.index("// BG flags")] + declarations
    for index, (name, params) in enumerate(re.findall(r"void (gDP\w+)\((.*?)\);", declarations)):
        params = params.replace(" = NULL", "")
        code += f"__attribute__((noinline)) void {name}({params}) {{ results[0]={index+1};\n"
        if params.strip():
            for i, param in enumerate(params.split(","), 1):
                var = param.split()[-1].strip("*")
                if param.strip().startswith("f32"):
                    code += f"((volatile f32*)results)[{i}] = {var};\n"
                else:
                    code += f"results[{i}] = (u32){var};\n"
        code += "}\n"
    code += handlers + """
extern "C" void RDPTEST(u32 index, u32 w0, u32 w1, u32 w2, u32 w3) {
    switch(index) {
"""
    for i, name in enumerate(calls):
        code += f"case {i}: {name}(w0,w1); break;\n"
    for i, name in enumerate(("ag_rdp_flip", "ag_rdp_rect"), len(calls)):
        body = src[src.index("#ifdef AG_RDP_PPC\n\t"+name):]
        code += f"case {i}:\n" + body[:body.index("#endif")+6] + "\nbreak;\n"
    return code + "}\n}\n}\n"


def check_rdp(state, rng):
    assert DST == 0x280020
    state[0].reg_write(UC_PPC_REG_MSR, state[0].reg_read(UC_PPC_REG_MSR) | 0x2000)
    cases = [(0,)*4, (0xffffffff,)*4, (0x80007fff,0x7fff8000,0x80007fff,0x7fff8000)]
    cases += [tuple(rng.getrandbits(32) for _ in range(4)) for _ in range(32)]
    totals = [0, 0]
    for index in range(29):
        for words in cases:
            args = (index, *words)
            measure = words == cases[-1]
            a, b = [invoke(state, prefix+"_rdp", args, {DST: bytes(52)}, measure)
                    for prefix in ("ref", "native")]
            assert a[0] == b[0], (args, a[0][DST].hex(), b[0][DST].hex())
            if measure:
                totals[0] += a[1]
                totals[1] += b[1]
    print("RDP synthetic switch and callback capture C++ / PPC", *totals)
    print("PASS N64", 29*len(cases), "RDP commands, integer and floating-point ABI")


def original_projection(normal=False):
    """Encode the GEKKO inline transform as a callable leaf for the callback benchmark."""
    source = (GFX / "3DMath.h").read_text()
    kind = "TransformVector" if normal else "TransformVertex"
    code = source[source.index("inline void " + kind):]
    words = []
    for op, args in re.findall(r'"(ps\w+)\s+([^\\]+)\\n"', code[:code.index("::")]):
        vals = list(map(int, re.findall(r"\d+", args)))
        if op in ("psq_l", "psq_st"):
            d, disp, base, one, quant = vals
            assert base in (0, 1) and quant == 0
            words.append(((56 if op == "psq_l" else 60)<<26) | d<<21 | (3+base)<<16 | one<<15 | disp)
        else:
            d, a, x, *tail = vals
            xo = {"ps_muls0":12, "ps_madds0":14, "ps_add":21}[op]
            b, c = (x, 0) if op == "ps_add" else (tail[0] if tail else 0, x)
            words.append(4<<26 | d<<21 | a<<16 | b<<11 | c<<6 | xo<<1)
    assert len(words) == (17 if normal else 21)
    label = "old_normal" if normal else "old_project"
    return f".text\n.globl {label}\n{label}:\n" + "".join(f".long {w}\n" for w in words) + "blr\n"


def vertex_wrapper():
    gsp = (GFX / "gSP.cpp").read_text()
    head = (GFX / "gSP.h").read_text()
    gbi = (GFX / "GBI.h").read_text()
    layout = head[head.index("struct SPVertex"):head.index("struct gSPInfo")]
    wire = gbi[gbi.rindex("typedef struct", 0, gbi.index("} Vertex;")):gbi.index("} PDVertex;")+11]
    shading = gsp[gsp.index("static inline void ag_shade_vertex"):gsp.index("void gSPProcessVertex(")]
    directional = (shading[:shading.index("if (bPointLighting)")] +
                   shading[shading.index("for (int i", shading.index("if (intensity > 0.0f)")):shading.index("\n\t}\n\n\tgSP.vertices[v].r = min")] +
                   shading[shading.index("gSP.vertices[v].r = min"):shading.index("if (gSP.geometryMode & G_TEXTURE_GEN)")] + "}")
    loaders = gsp[gsp.index("#if defined(__powerpc__) && defined(GEKKO) && defined(_BIG_ENDIAN)"):
                  gsp.index("#ifdef AG_FLOW_PPC")]
    return """
#define GEKKO 1
#define G_LIGHTING 0x20000
#define G_POINT_LIGHTING 0x400000
#undef RSP_SegmentToPhysical
#define RSP_SegmentToPhysical(v) (v)
#define G_ZBUFFER 1
#define CHANGED_MATRIX 2
namespace VTX_NS {
struct VertexStats { u32 GXnumVtxMP; };
#define OGL (*(VertexStats*)(0x280020+256*56+4))
typedef float f32;
typedef short s16;
typedef signed char s8;
""" + layout + wire + """
struct gSPInfo {
    SPVertex *vertices;
    u32 textureCoordScale[2], textureCoordScaleOrg;
    u32 geometryMode, vertexColorBase, changed;
    struct { u32 billboard, modelViewi; f32 combined[4][4], modelView[2][4][4]; } matrix;
    struct { f32 r,g,b,x,y,z; } lights[3];
    int numLights;
    struct { u32 vtx; } DMAOffsets;
};
static gSPInfo gSP;
static u8 *RDRAM;
static u32 RDRAMSize;
static u32 *trace;
static f32 GXcastu8f32(u8 v) { return (f32)v / 256.0f; }
// libogc isn't linked. Preserve normal components for exact comparison,
// and use a deterministic scale at the external dot-product boundary.
typedef float guVector;
static void guVecNormalize(float *) {}
static float guVecDotProduct(float *a, float *b) {
    return (a[0]*b[0]+a[1]*b[1]+a[2]*b[2]) * (1.0f/128);
}

""" + directional.replace("{", "{\n    if (bPointLighting) *trace = *trace*257 + v + (int)objPos[0] + 3*(int)objPos[1] + 5*(int)objPos[2];", 1) + """
extern "C" void old_normal(float *v, float *m);
extern "C" void old_project(float *v, float *m);
static inline float madd(float a, float b, float c) {
    float v;
    asm("fmadds %0,%1,%2,%3" : "=f"(v) : "f"(a),"f"(b),"f"(c));
    return v;
}
static void process_normal(u32 i, const float *at) {
    SPVertex &v=gSP.vertices[i];
    auto m=gSP.matrix.modelView[gSP.matrix.modelViewi];
    if (gSP.geometryMode & 0x20000000)
        old_normal(&v.nx,&m[0][0]);
    else {
        float out[3];
        for (int j=0; j<3; ++j)
            out[j]=madd(m[2][j],v.nz,madd(m[1][j],v.ny,m[0][j]*v.nx));
        v.nx=out[0]; v.ny=out[1]; v.nz=out[2];
    }
    ag_shade_vertex(i,gSP.geometryMode & G_POINT_LIGHTING,at);
}
static __attribute__((noinline)) void gSPProcessVertex(u32 i) {
    // Model the matrix update at the original callback boundary. Include
    // decoded coordinates and index in the trace to detect early flushes.
    if ((gSP.geometryMode & 0x10000000) && (gSP.changed & CHANGED_MATRIX)) {
        *trace = *trace*257 + i + (int)gSP.vertices[i].x;
        gSP.matrix.combined[3][0] += 2.0f;
        gSP.changed &= ~CHANGED_MATRIX;
    }
    // Mirror TransformVertex's f32 operation order, independently per axis.
    if ((gSP.geometryMode & 0x10000000) && !gSP.matrix.billboard && !(gSP.changed & CHANGED_MATRIX)) {
        SPVertex &v=gSP.vertices[i];
        const float at[4]={v.x,v.y,v.z,v.w};
        if (gSP.geometryMode & 0x20000000) {
            old_project(&v.x, &gSP.matrix.combined[0][0]);
            if (!(gSP.geometryMode&1)) v.z=-v.w;
            OGL.GXnumVtxMP++;
            if (gSP.geometryMode&G_LIGHTING) process_normal(i,at);
            return;
        }
        float out[4];
        for (int j=0; j<4; ++j) {
            auto m=gSP.matrix.combined;
            float sum=m[0][j]*v.x;
            sum=madd(m[1][j],v.y,sum);
            sum=madd(m[2][j],v.z,sum);
            out[j]=m[3][j]+sum;
        }
        v.x=out[0]; v.y=out[1]; v.z=(gSP.geometryMode&1)?out[2]:-out[3]; v.w=out[3];
        OGL.GXnumVtxMP++;
        if (gSP.geometryMode&G_LIGHTING) process_normal(i,at);
        return;
    }
    *trace = (*trace * 257) + i + 1;
    // The NI path multiplies this result by the original vertex color.
    if (gSP.geometryMode & G_LIGHTING) {
        gSP.vertices[i].r = 0.375f;
        gSP.vertices[i].g = 0.5f;
        gSP.vertices[i].b = 0.75f;
    }
}
""" + loaders + """
extern "C" void VTXTEST(u32 mode, u32 addr, u32 count, u32 start, u32 lighting, u32 *params) {
    gSP.vertices = (SPVertex*)0x280020;
    trace = (u32*)(gSP.vertices+256);
    RDRAM = (u8*)0x200020;
    RDRAMSize = 8192;
    gSP.geometryMode = lighting;
    gSP.changed = lighting & 0x10000000 ? lighting & CHANGED_MATRIX : CHANGED_MATRIX;
    gSP.matrix.billboard = lighting & 4;
    if (lighting & 0x10000000) {
        memcpy(gSP.matrix.combined, params+3, 64);
        if (lighting & G_LIGHTING) {
            gSP.matrix.modelViewi=1;
            memcpy(gSP.matrix.modelView[1], params+19, 64);
            gSP.numLights=2;
            gSP.lights[0]={0.625f,0.125f,0.25f,0.6f,-0.8f,0};
            gSP.lights[1]={0.125f,0.5f,0.25f,0,0,1.0f};
            gSP.lights[2]={0.125f,0.125f,0.25f,0,0,0};
        }
    }
    gSP.vertexColorBase = 4096;
    gSP.DMAOffsets.vtx = 10;
    gSP.textureCoordScale[0]=params[0];
    gSP.textureCoordScale[1]=params[1];
    gSP.textureCoordScaleOrg=params[2];
#ifdef AG_GX_VERTICES
    // Valid ranges only. Force the pre-batching callback for the benchmark.
    if (lighting & 0x20000000) {
        GXVertexBatch *load = mode==0 ? ag_vtx : mode==1 ? ag_vtx_am :
                              mode==2 ? ag_vtx_ni : mode==3 ? ag_vtx_ci : ag_vtx_dma;
        const void *aux = mode==1 ? (void*)gSP.textureCoordScale :
                          mode==2 || mode==3 ? (void*)(RDRAM+4096) : NULL;
        load(RDRAM+addr+(mode==4 ? 10 : 0), gSP.vertices+start, count, start,
             lighting, gSPProcessVertex, aux, NULL);
        return;
    }
#endif
    switch (mode) {
    case 0: gSPVertex(addr,count,start); break;
    case 1: gSPF3DAMVertex(addr,count,start); break;
    case 2: gSPNIVertex(addr,count,start); break;
    case 3: gSPCIVertex(addr,count,start); break;
    case 4: gSPDMAVertex(addr,count,start); break;
#undef OGL
    }
}
}
"""


def model_paired_transfers(state, kernels=None):
    """Unicorn lacks Broadway PSQ. Decode paired loads, stores and math, replacing
    just those instructions with hooks. Scalar math, loops, callbacks and ABI
    execute on the normal PPC emulator. GQR scales follow n64.c frame().
    This does not validate physical GQR setup, unaligned timing or PSQ hardware.
    """
    cpu, symbols = state
    source = (CORE / "n64.c").read_text()
    for gqr, kind, shift in [(2, "U8", 8), (3, "U16", 16), (4, "U8", 0), (5, "U16", 0), (6, "S8", 0), (7, "S16", 0)]:
        assert f"CAST_SetGQR{gqr}(GQR_TYPE_{kind}, {shift})" in source
    ops = {}
    lane = {}
    for kernel in kernels or ("ag_vtx", "ag_vtx_am", "ag_vtx_ci", "ag_vtx_ni", "ag_vtx_dma", "old_project", "old_normal"):
        whole = kernel.endswith("*")        # up to the next one, not to the first return
        addr = symbols[kernel.rstrip("*")]
        for pc in range(addr, addr+4096, 4):
            word = int.from_bytes(cpu.mem_read(pc, 4), "big")
            if pc > addr and pc in symbols.values() if whole else word == 0x4e800020:
                break
            if word >> 26 in (4, 56, 60):
                ops[pc] = word
                cpu.mem_write(pc, bytes.fromhex("60000000"))
        else:
            raise AssertionError(kernel)
    assert ops

    def paired(cpu, pc, _size, _user):
        if pc not in ops:
            return
        insn = ops[pc]
        reg = UC_PPC_REG_FPR0 + ((insn >> 21) & 31)
        if insn >> 26 == 4:
            def pair(shift):
                r = UC_PPC_REG_FPR0 + ((insn >> shift) & 31)
                return (x := struct.unpack(">d", cpu.reg_read(r).to_bytes(8, "big"))[0]), lane.get(r, x)

            op, xo = (insn >> 1) & 31, (insn >> 1) & 1023
            if op == 12:  # ps_muls0
                vals = [x * pair(6)[0] for x in pair(16)]
            elif op in (14, 15):  # ps_madds0/1
                k = pair(6)[op-14]
                vals = [x*k + y for x, y in zip(pair(16), pair(11))]
            elif op == 13:  # ps_muls1
                vals = [x * pair(6)[1] for x in pair(16)]
            elif op == 29:  # ps_madd
                vals = [x*k + y for x, k, y in zip(pair(16), pair(6), pair(11))]
            elif op == 25:  # ps_mul
                vals = [x*y for x, y in zip(pair(16), pair(6))]
            elif op == 18:  # ps_div
                vals = [x/y for x, y in zip(pair(16), pair(11))]
            elif op == 20:  # ps_sub
                vals = [x-y for x, y in zip(pair(16), pair(11))]
            elif op == 21:
                vals = [x+y for x, y in zip(pair(16), pair(11))]
            elif op == 23:  # ps_sel
                vals = [y if x >= 0 else z for x, y, z in zip(pair(16), pair(6), pair(11))]
            elif op == 26:  # ps_rsqrte, as far off as the Wii's may be
                vals = [x**-.5*(1+2**-12) for x in pair(11)]
            elif op == 30:  # ps_nmsub
                vals = [y-x*k for x, k, y in zip(pair(16), pair(6), pair(11))]
            elif xo == 40:
                vals = [-x for x in pair(11)]
            elif xo == 528:
                vals = [pair(16)[0], pair(11)[0]]
            elif xo == 560:
                vals = [pair(16)[0], pair(11)[1]]
            elif xo == 592:
                vals = [pair(16)[1], pair(11)[0]]
            elif xo == 624:
                vals = [pair(16)[1], pair(11)[1]]
            else:
                raise AssertionError(hex(insn))
            first, lane[reg] = struct.unpack(">ff", struct.pack(">ff", *vals))
            cpu.reg_write(reg, int.from_bytes(struct.pack(">d", first), "big"))
            return
        addr = cpu.reg_read(UC_PPC_REG_0 + ((insn >> 16) & 31)) + (insn & 4095)
        quant = (insn >> 12) & 7
        single = insn & 0x8000
        if insn >> 26 == 56:
            fmt, scale = {0: ("f", 1), 2: ("B", 1/256), 3: ("H", 1/65536), 4: ("B", 1), 5: ("H", 1), 6: ("b", 1), 7: ("h", 1)}[quant]
            fmt = ">" + fmt * (1 if single else 2)
            values = struct.unpack(fmt, cpu.mem_read(addr, struct.calcsize(fmt)))
            bits = struct.pack(">d", values[0] * scale)
            cpu.reg_write(reg, int.from_bytes(bits, "big"))
            lane[reg] = 1.0 if single else values[1] * scale
        else:
            assert quant in (0, 7)
            first, = struct.unpack(">d", cpu.reg_read(reg).to_bytes(8, "big"))
            if quant == 7:
                values = [first] if single else [first, lane[reg]]
                cpu.mem_write(addr, b"".join(struct.pack(">h", max(-32768, min(32767, int(v)))) for v in values))
                return
            data = struct.pack(">f", first)
            if not single:
                data += struct.pack(">f", lane.get(reg, first))
            cpu.mem_write(addr, data)

    cpu.hook_add(UC_HOOK_CODE, paired, begin=min(ops), end=max(ops))


def check_vertices(state, rng):
    assert DST == 0x280020 and SRC == 0x200020
    state[0].reg_write(UC_PPC_REG_MSR, state[0].reg_read(UC_PPC_REG_MSR) | 0x2000)
    model_paired_transfers(state)
    count = 0
    totals = {"unlit": [0,0,0,0], "directional": [0,0,0,0]}
    for mode in range(5):
        for lighting in (0, 0x20000, 0x10000000, 0x10000001, 0x10000002, 0x10000004,
                         0x10020000, 0x10020001, 0x10020002, 0x10420000):
            for case in range(18):
                addr, n, start = [(0, 0, 0), (0, 1, 254), (16, 8, 248), (8176, 1, 0),
                                  (8190, 5, 0), (8, 32, 0), (2, 255, 0)][case] if case < 7 else (
                                      2*rng.randrange(100), rng.randrange(1,33), rng.randrange(224))
                data = rng.randbytes(8192)
                if case in (1, 5):
                    data = bytes.fromhex("80007fffffff000180007fff80817fff") * 512
                buffers = {SRC: data, DST: b"\x55"*(256*56+8), COEF: rng.randbytes(12)}
                if lighting & 0x10000000:
                    matrix = [rng.uniform(-4,4) for _ in range(16)]
                    if case == 5:
                        matrix = [float(j%5 == 0) for j in range(16)]
                    buffers[COEF] += struct.pack(">16f", *matrix)
                    if lighting & 0x20000:
                        buffers[COEF] += struct.pack(">16f", *(rng.uniform(-1,1) for _ in range(16)))
                args = (mode, addr, n, start, lighting, COEF)
                measure = (lighting & ~0x20000) in (0x10000000,0x10000001,0x10000002) and (
                    case == 5 or (case >= 7 and 3 <= n <= 32 and n+start < 256))
                a, b = [invoke(state, prefix+"_vtx", args, buffers, measure)
                        for prefix in ("ref", "native")]
                if a[0] != b[0]:
                    pos = next(i for i, (x,y) in enumerate(zip(a[0][DST], b[0][DST])) if x != y)
                    raise AssertionError((args, pos//56, pos%56, a[0][DST][pos:pos+8], b[0][DST][pos:pos+8]))
                if measure:
                    slow = (mode, addr, n, start, lighting|0x20000000, COEF)
                    old, base = invoke(state, "native_vtx", slow, buffers, True)
                    assert old == a[0]
                    if case == 5:
                        print("32 vertices, mode", mode, "flags", hex(lighting&0x20003),
                              "scalar / paired callback / batched", a[1], base, b[1])
                        assert b[1] < base < a[1]
                    row = totals["directional" if lighting & 0x20000 else "unlit"]
                    for j, delta in enumerate((1, n, base, b[1])):
                        row[j] += delta
                count += 1
    for name, (measured, vertices, prior, optimized) in totals.items():
        assert optimized < prior
        print(name, "projection batches", measured, "vertices", vertices,
              "modeled callback / batched instructions", prior, optimized)
    print("PASS N64", count, "vertex batches (modeled PSQ and projection), callback order and ABI")


def build(tmp):
    gdp = (GFX / "gDP.cpp").read_text()
    tile = gdp[gdp.index("#ifdef AG_TMEM_PPC\n\tag_tmem_tile"):]
    block = gdp[gdp.index("#ifdef AG_TMEM_PPC\n\tag_tmem_block"):]
    decls = gdp[gdp.index("#if defined(__powerpc__) && defined(_BIG_ENDIAN)"):gdp.index("void gDPLoadTile(")]
    code = """
#define __LINUX__ 1
#define _BIG_ENDIAN 1
typedef unsigned int u32;
typedef unsigned long long u64;
typedef unsigned char u8;
struct Tile { u32 size, tmem; };
struct DP { Tile *loadTile; struct { u32 bpl; } textureImage; };
enum { G_IM_SIZ_32b = 1 };
// Use a freestanding word loop in place of the platform's memcpy for reference tests.
static void memcpy(void *p, const void *q, u32 bytes) {
    for (u32 i=0; i<bytes/4; i++)
        ((u32*)p)[i] = ((const u32*)q)[i];
}
static void swapHalves(void *mem, u32 pairs, u32 words) {
    for (u32 *p = (u32*)mem; pairs--; p += 2*words)
        for (u32 i=0; i<words; i++) {
            u32 kept = p[i];
            p[i] = p[i+words];
            p[i+words] = kept;
        }
}
static void DWordInterleave(void *mem, u32 n) { swapHalves(mem, n, 1); }
static void QWordInterleave(void *mem, u32 n) { swapHalves(mem, n>>1, 2); }
""" + decls + """
extern "C" void TILE(u64 *dest, u8 *src, u32 line, u32 height, u32 stride, u32 wide) {
    Tile t = {wide,0};
    DP gDP = {&t,{stride}};
    u32 y, bpl = line << 3;
    void (*Interleave)(void *,u32) = wide ? QWordInterleave : DWordInterleave;
""" + tile[:tile.index("gDP.textureMode")] + """
}
extern "C" void BLOCK(u64 *dest, u64 *src, u32 units, u32 dxt, u32 wide) {
    Tile t = {wide,0};
    DP gDP = {&t,{0}};
    u32 bytes = units << 3;
    u64 *TMEM = dest;
""" + block[:block.index("gDP.textureMode")] + """
}
"""
    (tmp / "wrapper.cpp").write_text(code+gx_wrapper()+depth_wrapper()+rsp_wrapper()+rdp_wrapper()+vertex_wrapper())
    for name, flags in [("ref", ["-DAFTERGLOW_PORTABLE"]), ("native", [])]:
        subprocess.run([ZIG, "c++", "-target", "powerpc-freestanding-eabi", "-ffreestanding",
                        "-O3", "-fno-strict-aliasing", "-fno-exceptions", *flags,
                        f"-DTILE={name}_tile", f"-DBLOCK={name}_block", f"-DGXTEST={name}_gx",
                        f"-DLUT={name}_lut", f"-DCONVERT={name}_convert", f"-DCLEAR={name}_clear",
                        f"-DRSP_NS={name}", f"-DDISPATCH={name}_dispatch",
                        f"-DRDP_NS={name}_commands", f"-DRDPTEST={name}_rdp",
                        f"-DVTX_NS={name}_vertices", f"-DVTXTEST={name}_vtx",
                        "-c", "wrapper.cpp", "-o", name+".o"], cwd=tmp, check=True)
    (tmp / "previous.cpp").write_text(code.split("struct Tile {")[0]+gx_wrapper())
    subprocess.run([ZIG, "c++", "-target", "powerpc-freestanding-eabi", "-ffreestanding",
                    "-O3", "-fno-strict-aliasing", "-fno-exceptions",
                    "-DAG_GX_REFERENCE_ROWS", "-DGXTEST=previous_gx",
                    "-c", "previous.cpp", "-o", "previous.o"], cwd=tmp, check=True)
    (tmp / "original.S").write_text(original_projection()+original_projection(True))
    subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi", "-c",
                    "original.S", "-o", "original.o"], cwd=tmp, check=True)
    for asm in ["tmem", "depth", "display_list", "rdp", "vertices"]:
        subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi", "-c",
                        GFX / (asm+".S"), "-o", asm+".o"], cwd=tmp, check=True)
    subprocess.run([ZIG, "ld.lld", "-m", "elf32ppc", "-Ttext=0x100000", "-e", "native_tile",
                    "ref.o", "native.o", "tmem.o", "depth.o", "display_list.o", "rdp.o",
                    "vertices.o", "previous.o", "original.o", "-o", "test.elf"], cwd=tmp, check=True)
    cpu = Uc(UC_ARCH_PPC, UC_MODE_BIG_ENDIAN | UC_MODE_PPC32)
    cpu.mem_map(BASE, 0x210000)
    with (tmp / "test.elf").open("rb") as f:
        elf = ELFFile(f)
        for sec in elf.iter_sections():
            if sec["sh_flags"] & 2 and sec.data_size:
                assert sec["sh_addr"] + sec.data_size < STOP
                cpu.mem_write(sec["sh_addr"], sec.data())
        symbols = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
    assert "ag_tmem_tile" in symbols and "ag_tmem_block" in symbols
    return cpu, symbols


def main():
    with tempfile.TemporaryDirectory() as tmp:
        state = build(Path(tmp))
    state[0].reg_write(UC_PPC_REG_MSR, state[0].reg_read(UC_PPC_REG_MSR) | 0x2000)
    rng = random.Random(640)
    count = 0

    def check(name, offset, size, args, measure=False):
        nonlocal count
        buffers = {SRC: rng.randbytes(offset+size), DST: rng.randbytes(4096)}
        outputs = [invoke(state, prefix+name, (DST, SRC+offset, *args), buffers, measure)
                   for prefix in ("ref_", "native_")]
        assert outputs[0][0] == outputs[1][0], (name, offset, args)
        if measure:
            print("TMEM", name, args, "C++ (word copy) / PPC", outputs[0][1], outputs[1][1])
        count += 1

    for wide in (0, 1):
        for line in [1, 2, 3, 4, 7, 8, 15, 32, 64, 256]:
            line <<= wide
            for h in {0, 1, min(3, 512//line), min(8, 512//line), 512//line}:
                for offset in range(5):
                    stride = line*8 + offset*3
                    check("tile", offset, stride*h+8, (line, h, stride, wide),
                          line == 8 and h == 64 and offset == 0)
        for n in [1, 2, 3, 4, 5, 8, 11, 21, 127, 512]:
            for dxt in [0, 1, 63, 128, 256, 511, 512, 683, 1024, 2047, 2048, 2049,
                        3072, 4095, *(rng.randrange(4096) for _ in range(20))]:
                check("block", rng.choice((0, 0, 4, 1, 2, 3)), n*8, (n, dxt, wide), n == 512 and dxt == 256)
    print("PASS N64 TMEM", count, "tile/block transfers, RDRAM offsets, odd runs and ABI")
    check_gx(state, rng)
    check_depth(state, rng)
    check_rsp(state, rng)
    check_rdp(state, rng)
    check_vertices(state, rng)


if __name__ == "__main__":
    main()
