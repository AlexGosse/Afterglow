"""Compare the complete GX stream produced by menu text runs."""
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
    font=patch[patch.index("typedef struct { short x, y, w, adv; } Glyph;"):patch.index("#define TILES 6")]
    start=patch.index("static inline unsigned menuGlyph(")
    measure=patch[start:patch.index("static void beginQuads(",start)]
    start=patch.index("static inline void corners(",start)
    emit=patch[start:patch.index("const char *Draw_Fit(",start)]
    emit=emit.replace("float Draw_Width", "static float Draw_Width").replace("void Draw_Text", "static void Draw_Text")
    c="""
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
static inline void push(float v) {
    wgPipe->f=v;
    __asm__ volatile("" ::: "memory");
}
static inline void GX_Position3f32(float x,float y,float z) {push(x);push(y);push(z);}
static inline void GX_TexCoord2f32(float u,float v) {push(u);push(v);}
static float floorf(float x) {int i=(int)x;return (float)(i-(x<i));}
typedef struct {int w,h;} Texture;
static Texture *font;
""" + font + measure + emit + """
typedef struct {float x,y; u32 color,f,w,h; char s[128];} Row;
void entry(Row *p,int n) {
    while(n--) {
        Texture atlas={p->w,p->h};
        font=p->w ? &atlas : NULL;
        float align=(n%5)*.25f;
        if (align==.5f)
            textAt(p->f,p->s,p->x,p->y,p->color);
        else {
#ifdef AFTERGLOW_PORTABLE
            textAt(p->f,p->s,p->x+textWidth(p->f,p->s)*(.5f-align),p->y,p->color);
#else
            Draw_Text(p->f,p->s,p->x,p->y,p->color,align);
#endif
        }
        p++;
    }
}
"""
    state=compile_test(tmp,c,("text_metrics.S","text_emit.S"))
    cpu=state[0]
    cpu.reg_write(UC_PPC_REG_MSR,cpu.reg_read(UC_PPC_REG_MSR)|0x2000)
    return state


def main():
    rng=random.Random(103)
    with tempfile.TemporaryDirectory() as folder:
        state=build(Path(folder))
        stream=bytearray()
        def record(cpu,access,addr,size,value,user):
            stream.extend((value & ((1<<(size*8))-1)).to_bytes(size,"big"))
        state[0].hook_add(UC_HOOK_MEM_WRITE,record,begin=PIPE,end=PIPE+3)
        def compare(rows,measure=False):
            data=b"".join(struct.pack(">2f4I128s",*row) for row in rows)
            results=[]
            for name in ("portable","native"):
                stream.clear()
                _,count=run(state,name,(SRC,len(rows)),data,4,DST,measure)
                results.append((bytes(stream),count))
            (ref,before),(asm,after)=results
            assert len(ref)==sum(4+96*len(s.replace(b" ",b"")) for x,y,c,f,w,h,s in rows
                                 if w and c&255 and s.strip(b" "))
            assert ref==asm, (rows, next((i for i,(a,b) in enumerate(zip(ref,asm)) if a!=b),len(asm)))
            if measure:
                print("Menu text PPC instructions",before,"->",after)
        compare([(320,80+30*i,0xffccffff,i%3,512,512,s) for i,s in enumerate(
            (b"Afterglow",b"Wii Sports Resort",b"Super Mario Galaxy",b"Settings",b"Games"))],True)
        for f in range(3):
            for s in (b"",b"    ",bytes(range(1,128)),bytes(range(128,255)),b"\xff  A"):
                compare([(1.5,-20.25,0x11111111,f,512,512,s)])
            for x in (-70000,-512.5,0,320.5,70000):
                compare([(x,0,c,f,w,h,b"A B") for w,h,c in
                         ((0,512,255),(512,512,256),(256,512,255),(512,1024,255),(512,512,255))])
            for _ in range(10):
                compare([(rng.randrange(-1000,1000)/2,rng.uniform(-200,480),rng.getrandbits(32),f,
                          512,512,bytes(rng.randrange(1,256) for _ in range(rng.randrange(32))))
                         for _ in range(6)])
        print("PASS 275 text runs across three fonts")


if __name__=="__main__":
    main()
