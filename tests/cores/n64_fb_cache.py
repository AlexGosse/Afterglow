"""N64 framebuffer cache operation traces using the actual C++ and PPC bodies."""
from pathlib import Path
import random
import re
import struct
import tempfile
from nes_engine import build, invoke, SRC, DST, DELTA
from n64_triangles import test_source, GFX

def preamble(fb):
    header=(GFX/"FrameBuffer.h").read_text()
    vi=(GFX/"VI.h").read_text()
    regs=(GFX/"N64.h").read_text()
    code=test_source().split("struct Pipeline {")[0]
    code+=header[header.index("struct FrameBuffer\n"):header.index("extern FrameBufferInfo")]
    code+=vi[vi.index("struct VIInfo"):vi.index("extern VIInfo")]
    code+=regs[regs.index("struct N64Regs"):regs.index("extern N64Regs")]
    code+=r"""
#define NULL 0
#define G_IM_SIZ_16b 2
asm(".globl frameBuffer\n.set frameBuffer,0x2c0020");
extern FrameBufferInfo frameBuffer;
u8 *RDRAM=(u8*)0x280020;
u32 RDRAMSize=65536;
VIInfo VI;
gDPInfo gDP;
N64Regs REG;
u32 FB_frame;
static unsigned long origin;
static const u32 fbFingerprint[4]={2,6,4,3};
__attribute__((noinline)) void TextureCache_MoveToTop(CachedTexture *texture){
    *(volatile u32*)0x2c0030=(u32)texture;
    ++*(volatile u32*)0x2c0034;
}
"""
    code+=fb[fb.index("static_assert(sizeof(FrameBuffer)"):fb.index("#else\n// Re-stamp")]
    return code


def source(inline=False):
    fb=(GFX/"FrameBuffer.cpp").read_text()
    code=preamble(fb)+"""
FrameBuffer *fbUnderConstruction;
extern "C" void ag_fb_release(FrameBuffer*, CachedTexture*) { __builtin_trap(); }
"""
    fns=["CopyRdram","RestampMarkers","IsValid","MoveToTop","IncrementVIcount",
         "GetBuffer","FindBuffer","IsTextureLive"]
    native=""
    ref=""
    for name in ["_fbIsAuxiliary","_fbIsLive","_fbFindSubBuffer","_fbFindTarget"]+["FrameBuffer_"+n for n in fns]:
        match=re.search(r"^(?:static )?(?:void |BOOL |FrameBuffer \*)"+name+r"\([^\n;]*\)\n\{",fb,re.M)
        assert match,name
        ref+=fb[match.start():fb.index("\n}",match.start())+2]+"\n"
        if name.startswith("FrameBuffer_") or name=="_fbFindTarget":
            native+=match[0].split("\n")[0].replace("static ","").replace("_fbFindTarget","ag_fb_target")+";\n"
    if not inline:
        ref=re.sub(r"^(void |BOOL |FrameBuffer \*)FrameBuffer_",r"__attribute__((noinline)) \1FrameBuffer_",ref,flags=re.M)
    # Leave private helpers, including _fbFindSubBuffer, free to inline.
    # Externally visible callbacks are called across translation units.
    code+="namespace ref {\n"+ref+"}\n"
    code+='extern "C" {\n'+native+'}\n'
    replay=r"""
extern "C" void NAME(const u32 *cmd,u32 n,u32 screen,u32 render) {
    VI.width=320;
    FB_frame=10;
    origin=screen;
    REG.VI_ORIGIN=screen==0xffffffff ? NULL : &origin;
    gDP.colorImage.address=render;
    auto *out=(u32*)0x2c4020;
    for(u32 i=0;i<n;i++,cmd+=4){
        u32 a=cmd[1],b=cmd[2],c=cmd[3];
        switch(cmd[0]){
        case 0: *out++=(u32)PREFIXFrameBuffer_GetBuffer(a); break;
        case 1: *out++=(u32)PREFIXFrameBuffer_FindBuffer(a); break;
        case 2: *out++=(u32)TARGET(a,b,c); break;
        case 3: *out++=PREFIXFrameBuffer_IsTextureLive((CachedTexture*)a); break;
        case 4: PREFIXFrameBuffer_MoveToTop((FrameBuffer*)a); break;
        case 5: PREFIXFrameBuffer_IncrementVIcount(); break;
        case 6: PREFIXFrameBuffer_CopyRdram((FrameBuffer*)a); break;
        case 7: PREFIXFrameBuffer_RestampMarkers(a,b); break;
        case 8: *out++=PREFIXFrameBuffer_IsValid((FrameBuffer*)a); break;
        case 9: ++FB_frame; RDRAM[a]^=b; break;
        }
    }
}
"""
    return code+replay.replace("NAME","reference").replace("PREFIX","ref::").replace("TARGET","ref::_fbFindTarget")+replay.replace("NAME","native").replace("PREFIX","").replace("TARGET","ag_fb_target")


def trace(rng,n,group):
    state=bytearray(20000)
    ram=rng.randbytes(65536)
    nodes=[DELTA+64+60*i for i in range(n)]
    textures=[DELTA+2048+176*i for i in range(n)]
    entries=[]
    if n:
        struct.pack_into(">IIII",state,0,nodes[0],nodes[-1],nodes[0],n)
    for i,node in enumerate(nodes):
        start=rng.randrange(200)*256
        size=rng.randrange(4)
        width=rng.choice([0,64,128,256,320])
        height=rng.choice([0,1,16,48,100])
        if i==0:
            start,size,width,height=65528,0,2,2
        if i in (1,2,3):
            start,size,width,height=512*i,2,128,64
        end=min(65535,start+((width*height<<size)>>1))
        entries.append((start,size,width))
        struct.pack_into(">9I",state,node-DELTA,nodes[i-1] if i else 0,nodes[i+1] if i+1<n else 0,
                         textures[i],start,end,size,width,height,0)
        struct.pack_into(">4I",state,node-DELTA+44,1,int(i>4 and not i%5),0,0)
        struct.pack_into(">I",state,textures[i]-DELTA+52,rng.getrandbits(32))
    cmds=[]
    def op(index,a=0,b=0,c=0):
        cmds.append(struct.pack(">IIII",index,a,b,c))
    if not n:
        for idx in [0,1,2,3,5,6,7,8]:
            op(idx)
    elif group==0:
        for i in range(60):
            j=rng.randrange(n)
            a,size,width=entries[j]
            op(0,a)
            op(1,a+rng.randrange(96))
            op(2,a+rng.choice([0,1,3,4,width,5*width]),size,width)
            op(3,textures[j])
    elif group==1:
        for i in range(16):
            op(6,nodes[i%n])
            op(7,rng.randrange(16000),65535)
            op(8,nodes[i%n])
            op(9,entries[i%n][0]+3,rng.choice([1,2]))
            op(8,nodes[i%n])
            op(8,nodes[i%n])
    else:
        for i in range(40):
            j=rng.randrange(n)
            a,size,width=entries[j]
            op(4,nodes[j])
            op(2,a,size,width)
            op(5)
            op(3,textures[j])
            op(1,a)
            op(8,nodes[j])
            op(0,rng.randrange(65536))
    return {DELTA:bytes(state),SRC:b"".join(cmds),DST:ram},len(cmds)


def boundary(machine):
    data,_=trace(random.Random(1),1,1)
    node=DELTA+64
    data[SRC]=struct.pack(">8I",8,node,0,0,6,node,0,0)
    for name in ("reference","native"):
        out,_=invoke(machine,name,(SRC,2,0,0),data,False)
        # First reject the stale marker, then decline to stamp past RAM.
        assert out[DELTA][16384:16388]==bytes(4)
        assert out[DELTA][64+44:64+48]==bytes(4)
        assert out[DST]==data[DST]
        edge=bytearray(data[DELTA])
        struct.pack_into(">I",edge,64+12,65536-16)
        out,_=invoke(machine,name,(SRC,2,0,0),{**data,DELTA:bytes(edge)},False)
        assert out[DST]==data[DST][:-16]+struct.pack(">4I",2,6,4,3)
    print("PASS marker at and beyond last safe address")


def main(inline=False):
    with tempfile.TemporaryDirectory() as directory:
        machine=build(Path(directory),False,lambda: source(inline),"native",GFX/"fb_cache.S","FrameBuffer_FindBuffer")
    boundary(machine)
    rng=random.Random(904)
    for group in range(3):
        tally=[0,0]
        for i in range(60):
            data,count=trace(rng,[0,1,4,8,12,24][i%6],group)
            args=(SRC,count,rng.choice([0xffffffff,0xab000800,rng.randrange(65536)]),rng.choice([512,1024,65535]))
            for k,name in enumerate(("reference","native")):
                out,steps=invoke(machine,name,args,data,i<18)
                tally[k]+=steps
                if k==0:
                    ref=out
                    continue
                for a,x in ref.items():
                    y=out[a]
                    if x!=y:
                        pos=next(j for j,v in enumerate(x) if v!=y[j])
                        raise AssertionError((group,i,hex(a),pos,x[pos:pos+8],y[pos:pos+8]))
        assert tally[1]<tally[0],tally
        print("PASS",("lookup","markers","move and scan")[group],"60 traces, 18 measured C++ / PPC",tally)


if __name__=="__main__":
    main()
    print("Allowing C++ inlining in the replay loop")
    main(True)
