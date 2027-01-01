"""Replay N64 RDRAM writeback, including complete clipped GX fills.

Unicorn executes both PPC versions. A memory hook models the redirected FIFO.
Record flush, redirect, restore, invalidate and framebuffer-marker calls.
This verifies port traffic and order, not cache or hardware timing.
"""
from pathlib import Path
import random
import struct
import tempfile

from unicorn import UC_HOOK_MEM_WRITE
from unicorn.ppc_const import UC_PPC_REG_MSR
from nes_engine import build, invoke, SRC, DST, COEF, DELTA
from n64_graphics import GFX

def source():
    dp = (GFX/"gDP.cpp").read_text()
    body = dp[dp.index("#ifdef AG_MODES_PPC\n// Keep the libogc"):dp.index("// GLideN64's texturedRectBGCopy")]
    clip = dp[dp.index("static void _gDPFillRDRAM"):dp.index("void gDPFillRectangle(")]
    fb=(GFX/"FrameBuffer.cpp").read_text()
    read=fb[fb.index("#if defined(__powerpc__)",fb.index("void FrameBuffer_ActivateBufferTexture(")):
            fb.index("#ifndef AG_MODES_PPC\nvoid FrameBuffer_IncrementVIcount(")]
    code = r"""
typedef unsigned char u8;
typedef unsigned short u16;
#define GX_TF_RGBA8 6
#define FALSE 0
#define _BIG_ENDIAN 1
typedef unsigned u32;
typedef int s32;
typedef double f64;
#define RDRAM ((u8*)0x280020)
#define RDRAMSize (240*640)
#define NULL 0
#define G_CYC_FILL 3
#define G_IM_SIZ_16b 2
union Pipe {u32 U32; f64 F64;};
#define wgPipe ((volatile Pipe*)0x240020)
#define logptr ((volatile u32*)0x2c0020)
extern "C" __attribute__((noinline)) void *memcpy(void *d,const void *s,u32 n) {
    for(u32 i=0;i<n;i++) ((u8*)d)[i]=((const u8*)s)[i];
    return d;
}
#define memcpy __builtin_memcpy
__attribute__((noinline)) void event(u32 type,u32 a,u32 b) {
    unsigned i=*logptr;
    volatile u32 *r=logptr+1+i*3;
    r[0]=type; r[1]=a; r[2]=b;
    *logptr=i+1;
}
void DCFlushRange(u8 *a,u32 n){event(1,(u32)a,n);}
void GX_RedirectWriteGatherPipe(u8 *a){event(2,(u32)a,0);}
void GX_RestoreWriteGatherPipe(){event(3,0,0);}
void DCInvalidateRange(u8 *a,u32 n){event(4,(u32)a,n);}
void FrameBuffer_RestampMarkers(u32 a,u32 b){event(5,a,b);}
struct {
    struct {u32 cycleType;} otherMode;
    struct {u32 size,width,address;} colorImage;
    struct {float ulx,uly,lrx,lry;} scissor;
    struct {u32 color;} fillColor;
} gDP;
struct Texture {u8 *GXtexture; u32 GXtexfmt,width,height,realWidth,textureBytes;};
struct FrameBuffer {Texture *texture; u32 isDepthBuffer,changed;};
static Texture tex;
static FrameBuffer input,output;
__attribute__((noinline)) FrameBuffer *FrameBuffer_GetBuffer(u32 addr){
    return addr==0x800000 ? &input : &output;
}
"""
    for prefix in ("ref","native"):
        code+=("\n#undef AG_MODES_PPC\n" if prefix=="ref" else "\n#define AG_MODES_PPC 1\n")
        if prefix=="ref":
            code+="#define AFTERGLOW_PORTABLE 1\n"
        else:
            code+="#undef AFTERGLOW_PORTABLE\n"
        code+="namespace "+prefix+" {\n"+body+clip+read+r"""
extern "C" void PREFIX_read(u32 address,u32 width,u32 height,u32 tw,u32 th,u32 pitch,u32 bytes,u32 mode) {
    tex={(u8*)0x200020,mode==1?0u:6u,tw,th,pitch,bytes};
    input={mode==2 ? NULL : &tex,0,1};
    output={NULL,mode&1,1};
    FrameBuffer_CopyToRDRAM(0x800000,address,width,height);
    event(6,output.changed,0);
}
extern "C" void PREFIX_write(u32 off,const u8 *s,u32 fill,u32 length) {
    _gDPWriteRDRAM(off,s,fill,length);
}
extern "C" void PREFIX_clip(s32 x,s32 y,s32 right,s32 bottom,u32 fill,u32 off) {
    gDP.otherMode.cycleType=3;
    gDP.colorImage={2,320,off};
    gDP.scissor={0.75f,0.f,320.f,240.5f};
    gDP.fillColor.color=fill;
    _gDPFillRDRAM(x,y,right,bottom);
}
}
""".replace("PREFIX",prefix)
    return code


def readbacks(machine,rng):
    measured=[(320,240,320,240),(160,120,320,240),(256,180,213,137),(160,120,317,240)]
    for i in range(240):
        measure=i<len(measured)
        if measure:
            w,h,tw,th=measured[i]
        else:
            w,h,tw,th=[rng.randrange(1,50) for _ in range(4)]
            if i%2==0:
                tw=w
        pitch=(tw+3)&~3
        if not measure:
            pitch+=rng.randrange(6)
        data=rng.randbytes(((th+3)//4)*((pitch+3)//4)*64)
        addr=0 if measure else 2*rng.randrange(16)
        mode=0 if measure else rng.choice([0,3,3,3,3,1,2])
        if not measure and i%8==0:
            addr=(240*640)-w*h*2+2
        if i==20:
            w=1<<31
        if i==21:
            h=0
        if i==22:
            pitch=2
        expected=bytearray([0xa5])*(240*640)
        valid=w and h and pitch>=4 and mode not in (1,2) and addr+w*h*2<=len(expected)
        if valid:
            for y in range(h):
                sy=y*th//h
                for x in range(w):
                    sx=x*tw//w
                    p=(sy//4*(pitch//4)+sx//4)*64+(sy%4)*8+sx%4*2
                    c=((data[p+1]>>3)<<11)|((data[p+32]>>3)<<6)|((data[p+33]>>3)<<1)|1
                    struct.pack_into(">H",expected,addr+(y*w+x)*2,c)
        args=(addr,w,h,tw,th,pitch,len(data),mode)
        costs=[]
        for prefix in ("ref","native"):
            out,cost=invoke(machine,prefix+"_read",args,
                            {SRC:data,DST:bytes([0xa5])*len(expected),DELTA:bytes(64)},measure)
            assert out[DST]==expected,(i,args,prefix)
            if prefix=="ref":
                ref=out[DELTA]
            else:
                assert ref==out[DELTA]
            costs.append(cost)
        if measure:
            print("GX readback",(tw,th),"to",(w,h),"C++ / PPC",costs)
            assert costs[1]<costs[0]
    print("PASS 240 GX RGBA8 readbacks including scaling, clipping, pitch and marker updates")


def main():
    with tempfile.TemporaryDirectory() as directory:
        machine=build(Path(directory),False,source,"native_write",GFX/"framebuffer_write.S","ag_fb_write")
    cpu=machine[0]
    cpu.reg_write(UC_PPC_REG_MSR,cpu.reg_read(UC_PPC_REG_MSR)|0x2000)
    rng=random.Random(6200)
    readbacks(machine,rng)
    writes=[]
    def pipe(cpu,access,addr,size,value,_):
        assert addr==COEF and size in (4,8),(hex(addr),size)
        n=int.from_bytes(cpu.mem_read(DELTA,4),"big")
        pos=DELTA+4+(n-1)*12
        kind,target,_=struct.unpack(">III",cpu.mem_read(pos,12))
        assert kind==2
        if not writes or writes[-1][0]!=n:
            writes.append((n,bytearray()))
        stream=writes[-1][1]
        data=(value&((1<<(8*size))-1)).to_bytes(size,"big")
        cpu.mem_write(target+len(stream),data)
        stream.extend(data)
    cpu.hook_add(UC_HOOK_MEM_WRITE,pipe,begin=COEF,end=COEF+7)

    def check(label,args,expected,src=None,measure=False,clip=False):
        inputs={DST:bytes([0xaa])*len(expected),DELTA:bytes(12800 if clip else 64)}
        if src is not None:
            inputs[SRC]=src
        costs=[]
        for prefix in ("ref","native"):
            writes.clear()
            output,cost=invoke(machine,prefix+("_clip" if clip else "_write"),args,inputs,measure)
            assert output[DST]==expected,(label,prefix,args)
            events=output[DELTA]
            if prefix=="ref":
                n=struct.unpack_from(">I",events)[0]
                assert n==4*len(writes)+(1 if clip and label!="empty" else 0)
                for i,(_,stream) in enumerate(writes):
                    sequence=struct.unpack_from(">12I",events,4+i*48)
                    target=sequence[1]
                    size=len(stream)
                    assert target%32==size%32==0
                    assert sequence==(1,target,size,2,target,0,3,0,0,4,target,size)
                fifo=[stream for _,stream in writes]
                trace=events
                if src is None:
                    # A fill drops the old lines instead of writing them back, and is done then.
                    words=list(struct.unpack(f">{len(events)//4}I",events))
                    calls=[words[1+3*j:4+3*j] for j in range(n)]
                    keep=[[4,*c[1:]] if c[0]==1 else c for c in calls if c[0]!=4]
                    trace=struct.pack(f">{1+3*len(keep)}I",len(keep),*sum(keep,[])).ljust(len(events),b"\0")
            else:
                assert events==trace and fifo==[stream for _,stream in writes],(label,args)
            costs.append(cost)
        if measure:
            print(label,"C++ / PPC instructions",costs)
        return costs

    def transfer(off,length,alignment,label=None):
        fill=0x7ff00001 if length==128 else rng.getrandbits(32)
        expected=bytearray([0xaa])*(off+length+32)
        src=None
        ptr=0
        if alignment is not None:
            src=rng.randbytes(length+alignment+8)
            ptr=SRC+alignment
            expected[off:off+length]=src[alignment:alignment+length]
        else:
            word=fill.to_bytes(4,"big")
            expected[off:off+length]=bytes(word[k%4] for k in range(off,off+length))
        return check(label,(off,ptr,fill,length),expected,src,bool(label))

    for off in range(32):
        for n in (0,1,2,3,4,7,8,15,16,31,32,33,63,64,65,127,128,129):
            for alignment in (None,off%8,rng.randrange(8)):
                transfer(off,n,alignment)
    for alignment,name in ((0,"aligned"),(3,"unaligned")):
        costs=transfer(0,320*96,alignment,name+" background")
        assert costs[1]<costs[0]
    for x,y,r,b,off,name in [
            (0,0,320,240,0,"320x240 clear"),
            (3,7,311,105,0,"partial fill"),
            (8,30,15,160,32,"narrow strip"),
            (-8,-3,400,300,640,"clipped clear"),
            (30,10,4,6,0,"empty")]:
        expected=bytearray([0xaa])*(320*240*2)
        fill=0xffffffff if name=="320x240 clear" else 0xace13579
        word=fill.to_bytes(4,"big")
        for row in range(max(0,y),min((len(expected)-off)//640,b)):
            for pos in range(off+row*640+max(x,0)*2,off+row*640+min(r,320)*2):
                expected[pos]=word[pos%4]
        costs=check(name,(x,y,r,b,fill,off),expected,measure=True,clip=True)
        if name!="empty":
            assert costs[1]<costs[0]
    print("PASS 1728 edge transfers, two background copies and five clipped fills")


if __name__=="__main__":
    main()
