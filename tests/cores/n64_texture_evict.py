"""Replay GX texture pressure with synthetic framebuffer and heap callbacks."""
from pathlib import Path
import random
import struct
import tempfile
from nes_engine import build, invoke, SRC, DELTA
from n64_texture_index import harness, GFX


def source():
    c=(GFX/"Textures.cpp").read_text()
    code=harness().split("#define GX_MAX_TEXTURES")[0]+r"""
#define TRUE 1
#define FALSE 0
typedef int BOOL;
asm(".globl cache\n.set cache,0x2c0020");
extern TextureCache cache;
struct { BOOL frameBufferTextures; } OGL;
static volatile u32 *logp;
static void (*drop)(CachedTexture *);
extern "C" __attribute__((noinline)) void FrameBuffer_RemoveBufferForTexture(CachedTexture *t){
    *logp++=1; *logp++=(u32)t; *logp++=cache.cachedBytes;
}
extern "C" __attribute__((noinline)) BOOL FrameBuffer_IsTextureLive(CachedTexture *t){
    *logp++=2; *logp++=(u32)t;
    return t->maskT;
}
extern "C" __attribute__((noinline)) void FrameBuffer_RemoveBottom(){
    *logp++=3;
    for (auto *t=cache.bottom;t;t=t->higher)
        if(t->frameBufferTexture && t->maskS && !t->maskT){drop(t);return;}
}
__attribute__((noinline)) void _texHeapFree(CachedTexture *t){
    *logp++=4; *logp++=(u32)t; *logp++=cache.numCached; *logp++=cache.cachedBytes;
    *logp++=(u32)cache.bottom; *logp++=(u32)cache.top;
}
__attribute__((noinline)) void TextureCache_FreeSlot(CachedTexture *t){
    *logp++=5; *logp++=(u32)t;
    t->lower=NULL;
}
"""
    body=c[c.index("#define BG_KEEP"):c.index("static void _texHeapDropRetired();")]
    body+=c[c.index("#ifdef AG_MODES_PPC\n// Preserve GX"):c.index("CachedTexture *TextureCache_AddTop()")]
    body+=c[c.index("#if defined(__GX__) && !defined(AG_MODES_PPC)\nvoid TextureCache_FreeNextTexture()"):]
    body+=r"""
extern "C" void NAME(const u32 *ops,u32 n,u32 fb){
    OGL.frameBufferTextures=fb;
    logp=(u32*)0x2c4020;
    drop=TextureCache_Remove;
    TextureCache_PinTexture(NULL);
    TextureCache_ForgetAllBackgrounds();
    for(u32 i=0;i<n;++i){
        u32 k=*ops++;
        auto *t=(CachedTexture*)*ops++;
        switch(k){
        case 0: TextureCache_KeepBackground(t); break;
        case 1: TextureCache_PinTexture(t); break;
        case 2: TextureCache_FreeNextTexture(); break;
        case 3: *logp++=TextureCache_FreeOneTexture(); break;
        case 4: if(cache.bottom) TextureCache_RemoveBottom(); break;
        case 5: TextureCache_Remove(t); break;
        }
        *logp++=bgKeepNext;
        for(auto *p:bgKeep) *logp++=(u32)p;
        *logp++=(u32)pinnedTexture;
        *logp++=cache.numCached;
    }
}
"""
    return (code+"namespace ref {\nvoid TextureCache_FreeNextTexture();\nvoid TextureCache_Remove(CachedTexture*);\n"
            +body.replace("NAME","reference")+'}\n#define AG_MODES_PPC 1\nextern "C" void TextureCache_Remove(CachedTexture*);\n'
            +'extern "C" void TextureCache_RemoveBottom();\n'+body.replace("NAME","native"))


def trace(rng,group,i):
    count=rng.choice([1,2,4,8,12,16,32])
    state=bytearray(32768)
    slots=[DELTA+256+176*j for j in range(count)]
    protected=[0]+slots[:3]
    dummy,cur0,cur1=(rng.choice(protected) for _ in range(3))
    struct.pack_into(">7I",state,0,slots[0],slots[-1],cur0,cur1,0,256*count,count)
    struct.pack_into(">I",state,164,dummy)
    for j,addr in enumerate(slots):
        off=addr-DELTA
        age=rng.randrange(2 if group==1 else 4)
        fb=int(group==1 or (group!=0 and rng.randrange(2)))
        struct.pack_into(">I",state,off+52,age)
        struct.pack_into(">II",state,off+72,int(i%3==1 and j%2==0),rng.randrange(2))
        struct.pack_into(">5I",state,off+156,256,slots[j-1] if j else 0,
                         slots[j+1] if j+1<count else 0,j,fb)
    ops=[(1,rng.choice(protected))]
    ops.extend((0,rng.choice(slots)) for _ in range(rng.randrange(8)))
    if group==3:
        ops.append((5,rng.choice(slots)))
        ops.extend([(4,0)]*count)
    else:
        ops.extend((3 if group!=2 else rng.choice([2,3]),0) for _ in range(count+1))
    return {SRC:b"".join(struct.pack(">II",*op) for op in ops),DELTA:bytes(state)},(SRC,len(ops),int(group==1 or i%2))


def main():
    with tempfile.TemporaryDirectory() as tmp:
        machine=build(Path(tmp),False,source,"native",GFX/"texture_evict.S","ag_texture_evict")
    rng=random.Random(176)
    for group in range(4):
        tally=[0,0]
        for i in range(144):
            data,args=trace(rng,group,i)
            for k,name in enumerate(("reference","native")):
                out,steps=invoke(machine,name,args,data,i<24)
                tally[k]+=steps
                y=out[DELTA]
                if k==0:
                    ref=y
                elif ref!=y:
                    pos=next(j for j,v in enumerate(ref) if v!=y[j])
                    raise AssertionError((group,i,pos,ref[pos:pos+8],y[pos:pos+8]))
        if group!=3:
            assert tally[1]<tally[0],tally
        print("PASS",("regular","young FB","mixed","direct removal")[group],"144 traces, 24 measured C++ / PPC",tally)


if __name__=="__main__":
    main()
