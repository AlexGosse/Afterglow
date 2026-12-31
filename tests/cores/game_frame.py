"""Compare frame order and animation state using modeled matrix calls and GX sinks."""
from pathlib import Path
import random
import struct
import tempfile

from unicorn.ppc_const import UC_PPC_REG_MSR
from quick_input import ROOT, SRC, compile_test, run
from check import DST


def build(tmp):
    patch = "\n".join(line[1:] for line in (ROOT/"menu/afterglow-menu.patch").read_text().splitlines())
    draw = patch[patch.index("static void draw(void)\n{\n\tm_vid.prepare();"):patch.index("/* the same sounds as on the start menu")]
    # Keep drawing calls and the frame boundary separate from the fixture loop.
    draw = draw.replace("static void draw(", "static __attribute__((noinline)) void draw(")
    a = patch.index("static void shift(float x, float y, float size")
    shift = patch[a:patch.index("#ifdef AG_SKY_GEOMETRY_PPC", a)]
    ease = next(s for s in patch.splitlines() if s.startswith("static float ease("))
    code = """
#ifndef AFTERGLOW_PORTABLE
#define AG_GAME_GRID_PPC
#endif
#define NULL 0
#pragma clang diagnostic ignored "-Wdeprecated-volatile"
typedef unsigned int u32;
typedef unsigned char u8;
static float fabsf(float f){return __builtin_fabsf(f);}
static float shelfT,fadeIn,ga;
static volatile float busyT;
static volatile int spinStep,noteTimer,picked;
static volatile bool ready,shelfReady,isBusy,wantPlay;
static bool shelf,straight,wantShelf,wantDisc,hand;
static u32 frame,flags;
static struct {float dark,dx,dy;} calm;
static struct {u32 data;} handTex;
struct Color {u8 r,g,b,a;};
struct Result {
    u32 events[52];
    float shelf,busy,fade;
    int spin,note;
    u32 straight,frame;
};
static u32 *out;
static __attribute__((noinline)) void event(u32 id,float alpha){
    *out++=id;
    *out++=__builtin_bit_cast(u32,alpha);
}
static struct Video {
    void prepare(){event(1,1);}
    void setup2DProjection(){event(2,1);}
    void render(){event(3,ga);}
} m_vid;
#define begin2D() event(4,1)
typedef float Mtx[3][4];
enum { GX_PNMTX0=0 };
static float scale;
static float zoom(){return scale;}
static __attribute__((noinline)) void guMtxScale(Mtx m,float x,float y,float z){
    for(int i=0;i<3;i++)
        for(int j=0;j<4;j++)m[i][j]=0;
    m[0][0]=x;m[1][1]=y;m[2][2]=z;
}
static __attribute__((noinline)) void guMtxTransApply(Mtx m,Mtx q,float x,float y,float z){
    q[0][3]=m[0][3]+x;q[1][3]=m[1][3]+y;q[2][3]=m[2][3]+z;
}
static __attribute__((noinline)) void GX_LoadPosMtxImm(Mtx m,int){
    for(int i=0;i<3;i++)
        for(int j=0;j<4;j++) *out++=__builtin_bit_cast(u32,m[i][j]);
}
""" + shift + """
#define drawHome() event(6,ga)
#define drawShelf() event(7,ga)
#define drawCover(...) event(8,ga)
#define text(...) event(9,ga)
#define image(...) event(10,ga)
#define drawCalm() event(11,ga)
#define circle(step,a) event(1000+(step),a)
#define loadingName(a) event(12,a)
#define textW(...) 444
enum { LAUNCH=1, pillTex=0 };
static struct Library {bool empty(){return flags&2048;}} items;
static void sky(float k){
    event(13,k);
    if(flags&4096)shelfReady=!shelfReady;
}
static void nine(int,int,int,int,int,int,Color c){
    event(100+c.a,ga);
    if(flags&8192)spinStep+=1;
}
""" + ease + "\n" + draw + """
struct Input {float shelf,busy,fade,dark; u32 frame,flags;int spin,note;};
extern "C" void entry(Input *p,int n,Result *q){
    while(n--){
        flags=p->flags;
        if(!(flags&16384)){
            shelfT=p->shelf;busyT=p->busy;fadeIn=p->fade;spinStep=p->spin;
            straight=flags&1;frame=p->frame;noteTimer=p->note;
        }
        calm.dark=p->dark;calm.dx=p->busy*7.f-3.f;calm.dy=p->shelf*9.f-4.f;
        scale=1.f-((flags>>4)&15)/100.f;
        shelf=flags&2;ready=flags&4;shelfReady=flags&8;isBusy=flags&16;
        wantShelf=flags&32;wantDisc=flags&64;wantPlay=flags&128;
        hand=flags&256;handTex.data=flags&512;picked=(flags>>10)&1;
        out=q->events;
        draw();
        q->shelf=shelfT;q->busy=busyT;q->fade=fadeIn;q->spin=spinStep;
        q->note=noteTimer;q->straight=straight;q->frame=frame;
        ++p;++q;
    }
}
"""
    state = compile_test(tmp, code, (), cpp=True)
    cpu = state[0]
    cpu.reg_write(UC_PPC_REG_MSR, cpu.reg_read(UC_PPC_REG_MSR)|0x2000)
    return state


def main():
    rng = random.Random(152)
    with tempfile.TemporaryDirectory() as tmp:
        state = build(Path(tmp))
        def compare(rows, label):
            data = b"".join(struct.pack(">ffffIIii", *r) for r in rows)
            args = (SRC, len(rows), DST)
            ref, old = run(state,"portable",args,data,len(rows)*236,DST,True)
            actual, new = run(state,"native",args,data,len(rows)*236,DST,True)
            if ref!=actual:
                i = next(i for i in range(len(ref)) if ref[i]!=actual[i])
                k = i//236
                raise AssertionError((label,k,rows[k],i%236,ref[k*236+208:k*236+236].hex(),
                                      actual[k*236+208:k*236+236].hex()))
            print(label, len(rows), old, new)
            assert new < old, label
        for mode,label in [(1,"waiting"),(0,"idle"),(1040,"launch"),(14,"shelf")]:
            compare([(0,0,0,0,0xfffffff0,mode,7,41)] +
                    [(0,0,0,0,0,16384|mode|(12 if i>=180 else 0),0,0) for i in range(239)],label)
        navigation = [(0,0,1,0,0,5,0,99)]
        for i in range(1,1800):
            mode = 16384|4|8
            if (i//80)&1:
                mode |= 2
            if (i%160)>=125:
                mode |= 16|1024
            if i%160==155:
                mode |= 2048
            navigation.append((0,0,0,float(500<i<600),0,mode,0,0))
        compare(navigation,"navigation")
        edges = [0,.001,.002,.059,.06,.061,.24999999,.25,.5,.75,.97,.971,.998,.999,1]
        compare([(rng.choice(edges),rng.choice(edges),rng.choice(edges),rng.choice(edges),
                  rng.randrange(2**32),i,rng.randrange(80),rng.randrange(-2,99))
                 for i in range(4096)],"edges")
        compare([(rng.random(),rng.random(),rng.random(),rng.random(),rng.randrange(2**32),
                  rng.randrange(16384),rng.randrange(256),rng.randrange(80))
                 for _ in range(2048)],"random")
    print("PASS 8904 home frames, including interrupt changes and frame wrap")


if __name__=="__main__":
    main()
