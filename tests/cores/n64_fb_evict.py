"""Compare N64 framebuffer eviction, intersection clipping and release order."""
from n64_fb_cache import preamble, GFX, build, invoke, SRC, DELTA
from pathlib import Path
import random
import re
import struct
import tempfile


def source():
    fb=(GFX/"FrameBuffer.cpp").read_text()
    code=preamble(fb)
    code+=r"""
FrameBuffer *fbUnderConstruction;
static void (*on_release)(CachedTexture*);
static volatile u32 *events;
__attribute__((noinline)) void TextureCache_Remove(CachedTexture *tex) {
    *events++=(u32)tex;
    on_release(tex);
}
__attribute__((noinline)) void free(FrameBuffer *buf) {
    *events++=(u32)buf;
    *events++=(u32)buf->texture;
    *events++=frameBuffer.numBuffers;
}
"""
    code+=fb[fb.index('extern "C" void ag_fb_release'):fb.index("#else\nstatic BOOL _fbIsLive")]
    ref=""
    native=""
    for name in ["_fbIsLive","_fbIsAuxiliary","_fbIsOverlapping","_fbMayEvict"]+[
            "FrameBuffer_"+n for n in ["Remove","RemoveBottom","InvalidateBuffer",
            "RemoveBufferForTexture","RemoveBuffersOfWidth","RemoveIntersections","Destroy"]]:
        match=re.search(r"^(?:static )?(?:void |BOOL )"+name+r"\([^\n;]*\)\n\{",fb,re.M)
        assert match,name
        ref+=fb[match.start():fb.index("\n}",match.start())+2]+"\n"
        if name.startswith("FrameBuffer_"):
            native+=match[0].split("\n")[0]+";\n"
    code+="namespace ref {\n"+ref+"}\n"
    code+='extern "C" {\n'+native+'}\n'
    replay=r"""
extern "C" void NAME(const u32 *cmd,u32 n,u32 screen,u32 render,u32 pending) {
    VI.width=320;
    origin=screen;
    REG.VI_ORIGIN=screen==0xffffffff ? NULL : &origin;
    gDP.colorImage.address=render;
    fbUnderConstruction=(FrameBuffer*)pending;
    events=(u32*)0x2c4020;
    on_release=PREFIXFrameBuffer_RemoveBufferForTexture;
    for(u32 i=0;i<n;i++,cmd+=2){
        u32 a=cmd[1];
        switch(cmd[0]){
        case 0: PREFIXFrameBuffer_Remove((FrameBuffer*)a); break;
        case 1: PREFIXFrameBuffer_RemoveBottom(); break;
        case 2: PREFIXFrameBuffer_RemoveBufferForTexture((CachedTexture*)a); break;
        case 3: PREFIXFrameBuffer_InvalidateBuffer(a); break;
        case 4: PREFIXFrameBuffer_RemoveBuffersOfWidth(a); break;
        case 5: PREFIXFrameBuffer_RemoveIntersections((FrameBuffer*)a); break;
        case 6: PREFIXFrameBuffer_Destroy(); break;
        }
        *events++=frameBuffer.numBuffers;
        *events++=(u32)frameBuffer.bottom;
        *events++=(u32)frameBuffer.top;
        *events++=(u32)fbUnderConstruction;
    }
}
"""
    return code+replay.replace("NAME","reference").replace("PREFIX","ref::")+replay.replace("NAME","native").replace("PREFIX","")


def trace(rng,n,group,i):
    state=bytearray(20000)
    nodes=[DELTA+64+60*j for j in range(n)]
    tex=[DELTA+2048+176*j for j in range(n)]
    starts=[]
    if n:
        struct.pack_into(">IIII",state,0,nodes[0],nodes[-1],nodes[0],n)
    for j,node in enumerate(nodes):
        size=rng.randrange(4)
        width=rng.choice([0,64,128,256,320,320,160])
        height=rng.choice([2,8,16,32,48])
        start=rng.randrange(100)*256
        if i%4==0:
            size,width,height=2, [128,320][i//4%2],16
            start=j*width*20
        starts.append(start)
        end=start+max(0,((width*height<<size)>>1)-1)
        if (i+j)%31==0 and start:
            end=start-1
        struct.pack_into(">9I",state,node-DELTA,nodes[j-1] if j else 0,nodes[j+1] if j+1<n else 0,
                         tex[j] if (i+j)%11 else 0,start,end,size,width,height,0)
    commands=[]
    def op(k,a=0):
        commands.append(struct.pack(">II",k,a))
    if not n:
        for k in range(7):
            op(k)
    elif group==0:
        # Keep the same active buffer through repeated intersection checks.
        cur=rng.choice(nodes)
        for _ in range(6):
            op(5,cur)
    elif group==1:
        for _ in range(n//2+1):
            j=rng.randrange(n)
            op(2,tex[j])
            op(3,starts[j])
            op(1)
        op(4,320)
    else:
        op(0,rng.choice(nodes))
        op(4,128)
        op(4,320)
        op(6)
        op(6)
    pending=rng.choice([0]+nodes[-2:])
    screen=rng.choice([0xffffffff,0xab000800,rng.randrange(65536)]+starts[-1:])
    render=rng.choice([65535,1024]+starts[:1])
    return {DELTA:bytes(state),SRC:b"".join(commands)},(SRC,len(commands),screen,render,pending)


def main():
    with tempfile.TemporaryDirectory() as directory:
        machine=build(Path(directory),False,source,"native",GFX/"fb_cache.S","FrameBuffer_Remove")
    rng=random.Random(912)
    for group in range(3):
        tally=[0,0]
        for i in range(240):
            data,args=trace(rng,[0,1,2,4,8,12,24][i%7],group,i)
            for k,name in enumerate(("reference","native")):
                out,steps=invoke(machine,name,args,data,i<56)
                tally[k]+=steps
                if k==0:
                    ref=out[DELTA]
                    continue
                y=out[DELTA]
                if ref!=y:
                    pos=next(j for j,v in enumerate(ref) if v!=y[j])
                    raise AssertionError((group,i,pos,ref[pos:pos+8],y[pos:pos+8]))
        assert tally[1]<tally[0],tally
        print("PASS",("intersections","evict","destroy")[group],"240 traces, 56 measured C++ / PPC",tally)


if __name__=="__main__":
    main()
