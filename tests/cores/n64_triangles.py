"""Run complete GX triangle assembly and C++ paths on emulated PowerPC.

Both paths include the original geometry checks and dynamic combiner switches.
State update and draw callbacks record vertices instead of touching hardware.
"""
from pathlib import Path
import random
import struct
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32
from unicorn.ppc_const import UC_PPC_REG_MSR
from nes_engine import BASE, STOP, SRC, DST, COEF, invoke
from n64_graphics import model_paired_transfers
from n64_modes import source, GFX, ZIG


def test_source():
    code = source()[0].split("gSPInfo gSP;")[0]
    ogl = (GFX/"OpenGL.cpp").read_text()
    h = (GFX/"OpenGL.h").read_text()
    c = (GFX/"Combiner.h").read_text()
    t = (GFX/"Textures.h").read_text()
    code += """
#define __LINUX__ 1
#define TRUE 1
#define FALSE 0
#define G_ZBUFFER 1
typedef u8 BYTE,GLubyte;
typedef u16 WORD;
typedef u32 DWORD,GLuint,GXColor;
typedef int BOOL;
typedef u32 GXTexObj[8];
typedef float Mtx44[4][4],Mtx[3][4];
""" + h[h.index("struct GLVertex"):h.index("extern GLInfo OGL")] + (
        t[t.index("struct CachedTexture"):t.index("extern TextureCache cache")]) + (
        c[c.index("#define COMBINED\t"):c.index("struct CombinerOp")]) + (
        c[c.index("struct CachedCombiner"):c.index("void Combiner_Init()")])
    code += r"""
struct Pipeline {
    GLInfo gl;
    gSPInfo sp;
    gDPInfo dp;
    CombinerInfo cmb;
    TextureCache tc;
    CachedTexture textures[2];
    unsigned microcode[8], updates, draws, count, flags;
    unsigned gbi[0x408/4], *current;     // GBIInfo
    GLVertex submitted[512];
    unsigned dmaCount, cullState[16];
};
static_assert(sizeof(Pipeline)<0x38000,"bounded pipeline");
#define pipe ((Pipeline*)0x280020)
#define OGL (pipe->gl)
#define gDP (pipe->dp)
#define gSP (pipe->sp)
#define combiner (pipe->cmb)
#define cache (pipe->tc)
#define GBI_IsNoN() (pipe->microcode[4])
#define GBI_IsTexturePersp() (pipe->microcode[7])
static inline double fmod(double a, double b) {return a-int(a/b)*b;}
__attribute__((noinline)) void OGL_DrawTriangles() {
    pipe->draws++;
    if(pipe->count+OGL.numVertices>512) __builtin_trap();
    for(unsigned i=0;i<OGL.numVertices;i++){
        const u32 *src=(const u32*)&OGL.vertices[i];
        u32 *dst=(u32*)&pipe->submitted[pipe->count++];
        for(unsigned j=0;j<17;j++) dst[j]=src[j];
    }
    OGL.numVertices=OGL.numTriangles=0;
}
// Three of four changes are there without a flag, for the path that does not look at the state again.
static void touch(unsigned i){
    if(i&3){
        combiner.usesT0=pipe->flags&1;
        combiner.usesT1=pipe->flags&2;
    }else if(i&4) gDP.changed=1;
    else gSP.changed=2;
}
void OGL_AddTriangle(SPVertex*,int,int,int);
extern "C" void ag_add_triangle(SPVertex*,int,int,int);
// What triangle.S calls the parts of the pipeline
__attribute__((used)) static void names(){
#define NAME(n,m) __asm__(".globl " #n "\n .set " #n ",%0"::"i"(0x280020+__builtin_offsetof(Pipeline,m)));
    NAME(OGL,gl) NAME(gDP,dp) NAME(gSP,sp) NAME(combiner,cmb) NAME(cache,tc) NAME(GBI,gbi)
}
__attribute__((noinline)) void OGL_UpdateStates(){
    pipe->updates++;
    gSP.changed=gDP.changed=0;
    combiner.usesT0=pipe->flags&1;
    combiner.usesT1=pipe->flags&2;
}
"""
    triangle = ogl[ogl.index("#if defined(AG_MODES_PPC)"):ogl.index('\n#ifdef AG_MODES_PPC\nextern "C" void ag_send_vertices')]
    for prefix in ("ref_",""):
        code += "\n#undef AG_MODES_PPC\n" if prefix else "\n#define AG_MODES_PPC 1\n"
        code += triangle.replace("void OGL_AddTriangle(",f"void {prefix}OGL_AddTriangle(")
        code += r"""
extern "C" void PREFIXreplay(SPVertex *vertices,const u32 *commands,unsigned n,unsigned config,
                             const float *params) {
    OGL.GXcombWok=!!(config&4);
    OGL.GXuseCombW=commands[0]>>7&1;
    OGL.GXcombW[2][2]=0.5625f;
    OGL.GXcombW[2][3]=-2.1875f;
    pipe->current=pipe->microcode;
    pipe->microcode[4]=!!(config&8);
    pipe->microcode[7]=!!(config&16);
    gDP.otherMode.texturePersp=!!(config&32);
    gSP.geometryMode=!!(config&64);
    gSP.texture.scales=params[0];
    gSP.texture.scalet=params[1];
    combiner.vertex.color=SHADE;
    combiner.vertex.alpha=SHADE_ALPHA;
    combiner.vertex.secondaryColor=ENVIRONMENT;
    gDP.envColor={0.8125f,0.03125f,0.75f,0.5f};
    gDP.primColor={0,0.6875f,0.625f,0.25f,0.125f,0.375f};
    combiner.usesT0=config&1;
    combiner.usesT1=config&2;
    for(unsigned i=0;i<2;i++){
        auto *tex=&pipe->textures[i];
        cache.current[i]=tex;
        auto *tile=&gDP.tiles[i];
        gSP.textureTile[i]=tile;
        tex->offsetS=params[2+i*8]; tex->offsetT=params[3+i*8];
        tex->scaleS=params[4+i*8]; tex->scaleT=params[5+i*8];
        tex->shiftScaleS=params[6+i*8]; tex->shiftScaleT=params[7+i*8];
        tile->fuls=params[8+i*8]; tile->fult=params[9+i*8];
        tile->masks=(config&256) ? 0 : 3;
        tile->maskt=(config&512) ? 0 : 2;
    }
    for(unsigned i=0;i<n;i++){
        unsigned cmd=commands[i];
        if(config&128){
            OGL.EXT_secondary_color=!!(cmd&(1<<24));
            pipe->textures[0].frameBufferTexture=!!(cmd&(1<<25));
            combiner.vertex.color=(cmd>>26)&1 ? PRIMITIVE : SHADE;
            combiner.vertex.alpha=(cmd>>27)&1 ? ONE : SHADE_ALPHA;
            pipe->flags=cmd>>28;
            touch(i);
        }
        if(config&1024){
            OGL.EXT_secondary_color=(cmd>>16)&1;
            combiner.vertex.color=cmd&31;
            combiner.vertex.alpha=(cmd>>8)&31;
            combiner.vertex.secondaryColor=(cmd>>18)&31;
            pipe->textures[0].frameBufferTexture=1;
            pipe->flags=3;
            touch(i);
        }
        PREFIXADD(vertices,cmd&31,(cmd>>8)&31,(cmd>>16)&31);
    }
    if(OGL.numTriangles) OGL_DrawTriangles();
}
""".replace("PREFIXADD","ref_OGL_AddTriangle" if prefix else "ag_add_triangle").replace("PREFIX",prefix)
    # Execute the original DMA loop with the real OGL_AddTriangle() path.
    # Capture culling at each submission before the GX state callback.
    gbi=(GFX/"GBI.h").read_text()
    sp=(GFX/"gSP.cpp").read_text()
    end=gbi.index("} DKRTriangle;")+len("} DKRTriangle;")
    code+="\n"+gbi[gbi.rindex("typedef struct",0,end):end]+r"""
#define _FIXED2FLOAT(x,b) ((float)(x)*(1.f/(1<<(b))))
#define RSP_SegmentToPhysical(x) (x)
#define RDRAM ((u8*)0x200020)
#define RDRAMSize 256
#define G_CULL_BOTH 0x3000
#define G_CULL_BACK 0x2000
#define G_CULL_FRONT 0x1000
#define gSPFlushTriangles() if(OGL.numTriangles) OGL_DrawTriangles()
__attribute__((noinline)) void submit(s32 a,s32 b,s32 c) {
    pipe->cullState[pipe->dmaCount++]=gSP.geometryMode;
    OGL_AddTriangle(gSP.vertices,a,b,c);
}
"""
    batch=sp[sp.index("#if defined(AG_MODES_PPC)\nstatic_assert(sizeof(DKRTriangle)"):sp.index("void gSP1Quadrangle(")]
    for prefix in ("ref_", ""):
        code+="\n#undef AG_MODES_PPC\n" if prefix else "\n#define AG_MODES_PPC 1\n"
        code+=batch.replace("gSPTriangle","submit").replace("gSPDMATriangles",prefix+"batch")
        code+=r"""
extern "C" void PREFIXdma(const SPVertex *src,u32 n,u32 viewport,u32 mode,u32 start) {
    for(unsigned i=0;i<32;++i) gSP.vertices[i].w=src[i].w;
    gSP.geometryMode=mode;
    gSP.viewport.vscale[0]=__builtin_bit_cast(float,viewport);
    PREFIXbatch(start,n);
}
""".replace("PREFIX",prefix)
    return code


def build(tmp):
    (tmp/"pipeline.cpp").write_text(test_source())
    for name in (tmp/"pipeline.cpp",GFX/"triangle.S"):
        subprocess.run([ZIG,"cc","-target","powerpc-freestanding-eabi","-ffreestanding",
                        "-O3","-fno-exceptions","-fno-strict-aliasing","-ffp-contract=fast",
                        "-c",name,"-o",name.name+".o"],cwd=tmp,check=True)
    subprocess.run([ZIG,"ld.lld","-m","elf32ppc","-Ttext=0x100000","-e","replay",
                    "pipeline.cpp.o","triangle.S.o","-o","test.elf"],cwd=tmp,check=True)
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
    return cpu,symbols


def close(a,b,at):
    """Whether these are two texture coordinates that differ by rounding."""
    gl=0x88
    if at<gl+68*255 and (at<gl or (at-gl)%68 not in range(48,64)):
        return False
    x,y=(struct.unpack_from(">f",v,at)[0] for v in (a,b))
    return abs(x-y)<=max(1e-5*abs(x),2e-4)


def main():
    with tempfile.TemporaryDirectory() as folder:
        state=build(Path(folder))
    rng=random.Random(3104)
    model_paired_transfers(state,("ag_dma_triangles","ag_emit_triangle","ag_add_triangle*"))
    totals={n:[0,0] for n in (1,2,4,8,16)}
    for i in range(200):
        n=(1,2,4,8,16)[i//20] if i<100 else rng.randrange(17)
        start=2 if i>=100 and i%3==0 else 0
        commands=bytearray(rng.randbytes(272))
        for j in range(n):
            off=start+16*j+1
            commands[off:off+3]=bytes(rng.randrange(32 if i%4 else 256) for _ in range(3))
            if j==3:
                commands[off:off+7]=bytes.fromhex("01010180007fff")
        vertices=b"".join(struct.pack(">13fI",*([1.0]*13),0) for _ in range(32))
        args=(COEF,n,(0,0x80000000,0x3f800000,0xbf800000,0x7fc00000)[i%5],rng.getrandbits(32),start)
        inputs={SRC:bytes(commands),COEF:vertices,DST:bytes(0x38000)}
        out=[invoke(state,p+"dma",args,inputs,i<100) for p in ("ref_","")]
        assert out[0][0]==out[1][0],("dma",i)
        if i<100:
            for k in range(2):
                totals[n][k]+=out[k][1]
    print("PASS 200 DMA lists, 20 measured per batch size C++ / paired PPC",totals)
    assert all(native<ref for ref,native in totals.values())
    rng=random.Random(3104)
    count=0
    for trial in range(320):
        measure=trial<4 or trial in (128,129,256,272,288,304)
        n=128 if measure else rng.randrange(1,160)
        config=trial if trial<256 else 1024+((trial-256)//16)*256+(trial%16)*4
        vertices=b""
        for _ in range(32):
            fields=[rng.uniform(-1000,1000) for _ in range(13)]
            fields[3]=rng.uniform(0.1,12) if trial<4 or rng.randrange(5) else -1.
            if trial%5==4 and rng.randrange(4)==0:
                fields[3]=5.   # exactly where the own projection begins
            fields[7:11]=[rng.uniform(0,1) for _ in range(4)]
            if rng.randrange(4)==0:
                fields[2]=-fields[3]
            vertices+=struct.pack(">13fI",*fields,0)
        params=[rng.randrange(65536)/65536 for _ in range(2)]
        for _ in range(2):
            params += [rng.uniform(-1,1),rng.uniform(-1,1),1/64,1/32,
                       2.**rng.randrange(-10,5),2.**rng.randrange(-10,5),
                       rng.randrange(-4096,4096)/4,rng.randrange(-4096,4096)/4]
        commands=rng.randbytes(n*4)
        if trial==129:
            # Change texture units frequently, request special blending or
            # framebuffer sampling on only one in eight submissions.
            commands=bytes((byte&0xf0 if i%4==0 and i%32 else byte)
                           for i,byte in enumerate(commands))
        if trial>=256:
            # Exercise all selector values, both primary and secondary,
            # and all combinations of masked framebuffer coordinates.
            commands=b"".join(struct.pack(">I", (i&31)|(((i+trial)&31)<<8)|
                                          (((i//32)&1)<<16)|(((3*i+trial)&31)<<18))
                              for i in range(n))
        inputs={SRC:vertices,COEF:commands+struct.pack(">18f",*params),DST:bytes(0x38000)}
        args=(SRC,COEF,n,config,COEF+n*4)
        out=[invoke(state,p+"replay",args,inputs,measure) for p in ("ref_","")]
        a,b=[row[0][DST] for row in out]
        # Texture coordinates may differ in their last bits, all else is the same.
        off=next((i for i in range(0,len(a),4) if a[i:i+4]!=b[i:i+4] and not close(a,b,i)),None)
        if off is not None:
            raise AssertionError((trial,off,a[off:off+12],b[off:off+12]))
        if measure:
            label={128:"special colors and wrapping",129:"mixed state"}.get(trial,"texture mask "+str(trial))
            if trial>=256:
                label="framebuffer disabled axes "+str((trial-256)//16)
            print(label,"128 triangles C++ / PPC",out[0][1],out[1][1])
        count+=n
    print("PASS",count,"triangle submissions with state changes, clipping and draw callbacks")


if __name__=="__main__":
    main()
