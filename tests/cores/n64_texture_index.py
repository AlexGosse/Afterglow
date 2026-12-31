"""Replay GX texture slot allocation, lookup, promotion and eviction on PPC."""
from pathlib import Path
import random
import struct
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32
from nes_engine import BASE, STOP, SRC, DST, invoke
from n64_modes import source, GFX, ZIG


def harness(eviction=False):
    t = (GFX/"Textures.h").read_text()
    c = (GFX/"Textures.cpp").read_text()
    code = source()[0].split("gSPInfo gSP;")[0] + """
#define GEKKO 1
#define NULL 0
typedef unsigned GLuint, GXTexObj[8];
""" + t[t.index("struct CachedTexture"):t.index("extern TextureCache cache")]
    code += """
#define GX_MAX_TEXTURES 320
static void memset(void *p, int, u32 size) {
    for (u32 i=0; i<size/4; ++i) ((volatile u32*)p)[i]=0;
}
"""
    for name in ("ref", "native"):
        code += "#define AFTERGLOW_PORTABLE 1\n" if name == "ref" else "#undef AFTERGLOW_PORTABLE\n"
        code += "namespace "+name+" {\n"
        if eviction and name=="native":
            # Bind the real global symbols for the assembly eviction entry
            # points while keeping the portable trace's state separate.
            code += """
#define AG_MODES_PPC 1
extern "C" {
TextureCache cache;
CachedTexture *bgKeep[4], *pinnedTexture;
u32 bgKeepNext;
void TextureCache_Remove(CachedTexture*);
void TextureCache_RemoveBottom();
void FrameBuffer_RemoveBufferForTexture(CachedTexture*) {__builtin_trap();}
void FrameBuffer_RemoveBottom() {__builtin_trap();}
int FrameBuffer_IsTextureLive(CachedTexture*) {__builtin_trap();}
}
"""
        else:
            code += "static TextureCache cache;\n"
        code += c[c.index("static CachedTexture  textureSlots"):c.index("#define BG_KEEP")]
        code += """
static void _texHeapFree(CachedTexture*) {}
#ifndef AG_MODES_PPC
static void FrameBuffer_RemoveBufferForTexture(CachedTexture*) {}
#endif
static void TextureCache_ForgetBackground(CachedTexture*) {}
static void TextureCache_ForgetCurrent(CachedTexture*) {}
static bool TextureCache_FreeOneTexture() {return false;}
"""
        code += c[c.index("#ifdef AG_MODES_PPC\n// Preserve GX"):c.index("void TextureCache_Destroy()")]
        code += c[c.index("static inline CachedTexture *TextureCache_FindBackground"):c.index("void TextureCache_UpdateBackground()")]
        code += """
extern "C" void PREFIX_trace(const u32 *ops, u32 n, u32 limit, u32 *out) {
    TextureCache_InitSlots();
    cache.top=cache.bottom=NULL;
    cache.numCached=cache.cachedBytes=0;
    gDPTile tile;
    for (u32 i=0; i<n; ++i) {
        u32 flags=*ops++, crc=*ops++, k=*ops++;
        u32 w=8<<(k&3), h=8<<((k>>2)&3);
        u32 cw=w+((k>>4)&1), ch=h+((k>>5)&1);
        tile.format=(k>>6)&7; tile.size=(k>>9)&3;
        tile.masks=((k>>11)&15)|((flags&8)<<2); tile.maskt=((k>>15)&15)|(flags&16);
        tile.cms=k>>19; tile.cmt=k>>21;
        CachedTexture *p = (flags&1)
            ? TextureCache_FindBackground(crc,w,h,tile.format,tile.size)
            : TextureCache_FindTile(crc,w,h,&tile,cw,ch);
        *out++ = p ? p->address : 0;
        if (p && (flags&2)) {TextureCache_Remove(p); continue;}
        if (p && !(flags&4)) {TextureCache_MoveToTop(p); continue;}
        if (cache.numCached==limit) TextureCache_RemoveBottom();
        p=TextureCache_AddTop();
        p->address=i+1;
        TextureCache_SetCRC(p,crc);
        p->width=w; p->height=h; p->clampWidth=cw; p->clampHeight=ch;
        p->format=tile.format; p->size=tile.size;
        p->maskS=tile.masks; p->maskT=tile.maskt;
        p->mirrorS=tile.mirrors; p->mirrorT=tile.mirrort;
        p->clampS=tile.clamps; p->clampT=tile.clampt;
        if (!(flags&33)) TextureCache_SaveAddress(p);
    }
    *out++=cache.numCached;
    for(CachedTexture *p=cache.top;p;p=p->lower) *out++=p->address;
    for(CachedTexture *p=cache.bottom;p;p=p->higher) *out++=p->address;
}
#ifdef AG_TEXTURE_INDEX
// Run outside the benchmark. Walk each bucket in lockstep with global LRU.
extern "C" void check_index(u32 *out) {
    u16 positions[1024];
    for (int i=0;i<1024;++i) positions[i]=0;
    for (CachedTexture *p=cache.top;p;p=p->lower) {
        u32 bucket=&TextureCache_Head(p->crc)-textureHeads;
        u16 prev=positions[bucket];
        u16 index=p-textureSlots+1;
        if (prev!=p->bucketPrev) __builtin_trap();
        if (index!=(prev ? textureSlots[prev-1].bucketNext : textureHeads[bucket])) __builtin_trap();
        positions[bucket]=index;
    }
    for (int i=0;i<1024;++i)
        if (positions[i] ? textureSlots[positions[i]-1].bucketNext : textureHeads[i]) __builtin_trap();
    *out=1;
}
#endif
}
""".replace("PREFIX", name)
    return code


def build(folder,prior=False,capacity=320,eviction=False):
    flags = "#define AFTERGLOW_INDEX_REFERENCE 1\n" if prior else ""
    code = harness(eviction).replace("#define GX_MAX_TEXTURES 320",f"#define GX_MAX_TEXTURES {capacity}")
    (folder/"trace.cpp").write_text(flags+code)
    paths=[folder/"trace.cpp", GFX/"texture_index.S"]
    if eviction:
        paths.append(GFX/"texture_evict.S")
    for path in paths:
        subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi", "-ffreestanding",
                        "-O3", "-fno-exceptions", "-fno-strict-aliasing", "-c", path,
                        "-o", path.name+".o"], cwd=folder, check=True)
    subprocess.run([ZIG, "ld.lld", "-m", "elf32ppc", "-Ttext=0x100000", "-e", "native_trace",
                    *[path.name+".o" for path in paths], "-o", "test.elf"], cwd=folder, check=True)
    cpu = Uc(UC_ARCH_PPC, UC_MODE_BIG_ENDIAN|UC_MODE_PPC32)
    cpu.mem_map(BASE, 0x210000)
    with (folder/"test.elf").open("rb") as f:
        elf = ELFFile(f)
        for sec in elf.iter_sections():
            if sec["sh_flags"] & 2 and sec.data_size:
                assert sec["sh_addr"] + sec.data_size < STOP
                cpu.mem_write(sec["sh_addr"], sec.data())
        symbols = {s.name:s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
    return cpu, symbols


def full_cache():
    count = (400*1024)//176
    with tempfile.TemporaryDirectory() as tmp:
        state = build(Path(tmp),capacity=count,eviction=True)
    # Force unique keys to fill the slot pool, then recycle its tail.
    n = count+64
    inputs = {SRC:b"".join(struct.pack(">III",4,i,0) for i in range(n)),
              DST:bytes(4*(n+1+2*count))}
    out,_=invoke(state,"native_trace",(SRC,n,count,DST),inputs,False)
    forward=list(range(n,n-count,-1))
    expected=[0]*n+[count]+forward+forward[::-1]
    assert out[DST]==struct.pack(f">{len(expected)}I",*expected)
    verified,_=invoke(state, "check_index", (DST,), {DST:bytes(4)}, False)
    assert verified[DST] == struct.pack(">I",1)
    print("PASS",count,"Wii slots and 64 replacements")


def main():
    with tempfile.TemporaryDirectory() as tmp:
        state = build(Path(tmp))
        prior = build(Path(tmp),prior=True)
    rng = random.Random(407)
    keys = [(rng.getrandbits(32), rng.getrandbits(32)) for _ in range(600)]
    traces = {
        "cold": [(0,*keys[0])],
        "hot": [(0,*keys[0])]*768,
        "8 textures": [(0,*keys[i%8]) for i in range(768)],
        "128 textures": [(0,*keys[i%128]) for i in range(768)],
        "mixed": [(rng.randrange(2),*keys[rng.randrange(16 if i%5 else 420)]) for i in range(768)],
        "tile variants": [(i&1,keys[i%11][0],1<<(i%23)) for i in range(512)],
        "stream": [(i&1,*key) for i,key in enumerate(keys)],
        "collisions": [(rng.randrange(8), rng.randrange(5)*1025, rng.randrange(8)) for _ in range(768)],
        # Force reuse of the same slot across normal, background and
        # uncached framebuffer metadata, including mask values 16 and 32.
        "slot reuse": [(0,0,0),(2,0,0),(1,0,1<<19),(0,0,0),(8,0,0),
                       (8,0,0),(0,0,0),(16,0,0),(16,0,0),(32,0,1<<20),(0,0,0)]*64,
        "tile fields": [(rng.randrange(8),0,1<<rng.randrange(23)) for _ in range(768)],
    }
    total = 0
    for label, ops in traces.items():
        cap = 256 if label not in ("collisions","tile fields") else 32
        if label == "slot reuse":
            cap = 1
        inputs = {SRC:b"".join(struct.pack(">III",*op) for op in ops), DST:bytes(4*(len(ops)+1+2*cap))}
        a,b = [invoke(state, prefix+"_trace", (SRC,len(ops),cap,DST), inputs, True)
               for prefix in ("ref","native")]
        old=invoke(prior, "native_trace", (SRC,len(ops),cap,DST), inputs, True)
        assert old[0]==b[0],label
        verified,_=invoke(state, "check_index", (DST,), {DST:bytes(4)}, False)
        assert verified[DST] == struct.pack(">I",1)
        if a[0]!=b[0]:
            pos = next(i for i,(x,y) in enumerate(zip(a[0][DST],b[0][DST])) if x!=y)
            raise AssertionError((label,pos//4))
        if label == "cold":
            setup = (a[1], b[1])
        elif label == "hot":
            print("steady hot instructions per hit", (a[1]-setup[0])/767, (b[1]-setup[1])/767)
            assert b[1]-setup[1] < a[1]-setup[0]
        if label in ("mixed","128 textures","stream","hot"):
            assert b[1]<a[1]
        assert b[1]<=old[1],(label,old[1],b[1])
        print(label,"LRU / prior indexed / PPC slots",a[1],old[1],b[1])
        total += len(ops)
    print("PASS",total,"texture lookups and final forward/reverse eviction order")


if __name__ == "__main__":
    main()
    full_cache()
