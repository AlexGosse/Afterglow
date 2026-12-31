"""Check textured tile coordinates, colors, alpha and complete GX write order."""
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
    mix = patch[patch.index("static u32 mix(u32 a, u32 b, float t)"):].split("\n}",1)[0]+"\n}"
    start = patch.rindex("#if defined(__powerpc__)",0,patch.index("#define AG_TILE_PPC"))
    code = patch[start:patch.index("/* pieces of settings_art.png",start)]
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
static void *pill;
static inline void push(float v) {
    wgPipe->f=v;
    __asm__ volatile("" ::: "memory");
}
static inline void GX_Position3f32(float x,float y,float z) {push(x);push(y);push(z);}
static inline void GX_TexCoord2f32(float u,float v) {push(u);push(v);}
""" + mix + "\n" + code.replace("void Draw_Tile(","static void Draw_Tile(") + """
typedef struct {float x,y,w,h,r;u32 a,b,have;} Tile;
void entry(Tile *p,int n) {
    while(n--) {
        pill=p->have ? p : NULL;
        Draw_Tile(p->x,p->y,p->w,p->h,p->r,p->a,p->b);
        p++;
    }
}
"""
    state=compile_test(tmp,c,"tile_grid.S")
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
            assert len(ref)==868*sum(bool(have and w>0 and h>0 and (a|b)&255) for x,y,w,h,r,a,b,have in batch)
            if ref!=asm:
                i=next(i for i,(a,b) in enumerate(zip(ref,asm)) if a!=b)
                raise AssertionError((i,ref[i:i+16],asm[i:i+16],batch[i//868]))
            if measure:
                print("Tile grid C/PPC",before,after)
                assert after<before

        cases=[(-10,30,w,h,r,a,b,have)
               for w,h,r in [(0,10,1),(20,-2,3),(32,32,32),(10,20,11),(80,32,0),(128,65,32.5)]
               for a,b in [(0,0xffffffff),(0xffffffff,0),(0xff00ff00,0xff00),(0x00ff00ff,0xff00ff00)]
               for have in (0,1)]
        for _ in range(512):
            w,h=rng.uniform(1,680),rng.uniform(1,490)
            cases.append((rng.uniform(-100,600),rng.uniform(-40,480),w,h,
                          rng.uniform(0,min(w,h)),rng.getrandbits(32),rng.getrandbits(32),1))
        for i in range(0,len(cases),16):
            compare(cases[i:i+16])
        compare(cases[-16:],True)
        print("PASS",len(cases),"tiles including transparent and invalid dimensions")


if __name__=="__main__":
    main()
