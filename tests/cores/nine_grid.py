"""Check menu nine-slice art, borders, and focus rings against the original GX stream."""
from pathlib import Path
import random
import struct
import tempfile

from unicorn import UC_HOOK_MEM_WRITE
from unicorn.ppc_const import UC_PPC_REG_MSR
from quick_input import ROOT, SRC, compile_test, run
from check import DST
from sky_strip import PIPE


def build(tmp):
    patch = "\n".join(line[1:] for line in (ROOT/"nintendont/start-menu.patch").read_text().splitlines())
    start = patch.rindex("#if defined(__powerpc__)",0,patch.index("#define AG_NINE_PPC"))
    code = patch[start:patch.index("void Draw_Nine(",start)]
    code += patch[patch.index("/* pieces of settings_art.png",start):patch.index("void Draw_Icon(",start)]
    start = patch.index("static inline void corners(")
    corners = patch[start:patch.index("\n}", start)+2]
    c = """
#define HW_RVL
#define NULL ((void*)0)
typedef unsigned int u32;
typedef union {volatile float f; volatile u32 word;} Pipe;
#define wgPipe ((Pipe*)0x480000)
#define beginQuads(...) ((void)0)
#define endQuads() ((void)0)
#define GX_Begin(a,b,n) (wgPipe->word=0x80000000u|(n))
#define GX_End() ((void)0)
#define GX_Color1u32(x) (wgPipe->word=(x))
typedef struct {unsigned w,h;} GRRLIB_texImg;
static GRRLIB_texImg *pill,*symbols;
static int hollow;
static inline void push(float v) {
    wgPipe->f=v;
    __asm__ volatile("" ::: "memory");
}
static inline void GX_Position3f32(float x,float y,float z) {push(x);push(y);push(z);}
static inline void GX_TexCoord2f32(float u,float v) {push(u);push(v);}
""" + corners + "\n" + code.replace("void Draw_Ring(", "static void Draw_Ring(") + """
typedef struct {float x,y,w,h,r;u32 color,kind,have;} Tile;
void entry(Tile *p,int n) {
    GRRLIB_texImg art={64,64},atlas={256,232};
    while(n--) {
        pill=p->have ? &art : NULL;
        symbols=p->have ? &atlas : NULL;
        hollow=p->kind & 1;
        if (p->kind==4)
            Draw_Ring(p->x,p->y,p->w,p->h,p->r,p->color);
        else
            nine(p->kind<2 ? pill : symbols,p->x,p->y,p->w,p->h,p->r,p->color);
        p++;
    }
}
"""
    state=compile_test(tmp,c,"nine_grid.S")
    cpu=state[0]
    cpu.reg_write(UC_PPC_REG_MSR,cpu.reg_read(UC_PPC_REG_MSR)|0x2000)
    return state


def main():
    rng=random.Random(1200)
    with tempfile.TemporaryDirectory() as folder:
        state=build(Path(folder))
        stream=bytearray()
        def record(cpu,access,addr,size,value,user):
            stream.extend((value & ((1<<(size*8))-1)).to_bytes(size,"big"))
        state[0].hook_add(UC_HOOK_MEM_WRITE,record,begin=PIPE,end=PIPE+3)
        def compare(batch,measure=False):
            data=b"".join(struct.pack(">5f3I",*t) for t in batch)
            results=[]
            for name in ("portable","native"):
                stream.clear()
                _,count=run(state,name,(SRC,len(batch)),data,4,DST,measure)
                results.append((bytes(stream),count))
            (ref,before),(asm,after)=results
            assert len(ref)==sum(772 if k==4 or k&1 else 868
                                 for x,y,w,h,r,c,k,have in batch if have and c&255)
            if ref!=asm:
                i=next((i for i,(a,b) in enumerate(zip(ref,asm)) if a!=b),min(len(ref),len(asm)))
                raise AssertionError((i,ref[i:i+16],asm[i:i+16],batch))
            if measure:
                print("Nine-slice type",batch[0][6],"C/PPC",before,after)
                assert after < before

        for kind in range(5):
            cases=[(-10,30,w,h,r,c,kind,have)
                   for w,h,r in [(0,10,1),(20,-2,3),(32,32,32),(10,20,11),(80,32,0),(128,65,32.5)]
                   for c in (0xffffffff,0xff00ff00)
                   for have in (0,1)]
            for _ in range(120):
                w,h=rng.uniform(1,680),rng.uniform(1,490)
                cases.append((rng.uniform(-100,600),rng.uniform(-40,480),w,h,
                              rng.uniform(0,min(w,h)),rng.getrandbits(32),kind,1))
            for i in range(0,len(cases),16):
                compare(cases[i:i+16])
            compare(cases[-16:],True)
        print("PASS",len(cases)*5,"nine-slice art and ring cases")


if __name__=="__main__":
    main()
