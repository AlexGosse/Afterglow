"""Exercise the games menu sky with both complete scenes and clipped glows."""
from pathlib import Path
import math
import struct
import tempfile

from unicorn import UC_HOOK_MEM_WRITE
from unicorn.ppc_const import UC_PPC_REG_MSR
from quick_input import ROOT, SRC, compile_test, run
from check import DST
from sky_strip import PIPE, GX_MOCK


def build(tmp,launcher=False):
    def source(name):
        return "\n".join(s[1:] for s in (ROOT/name).read_text().splitlines())
    def header(s):
        start=s.index("#define SKY_MOST")
        end=s.index("\n}",s.index("static inline void Sky_Draw(",start))+2
        return s[start:end]
    menu=source("menu/afterglow-menu.patch")
    start=menu.index("#ifdef AG_SKY_GEOMETRY_PPC")
    strip=menu[start:menu.index("/* the same moving sky",start)]
    code=GX_MOCK.replace("typedef _Bool bool;","").replace("#define SKY_MOST 100","")
    code+="""
static double floor(double x) {int k=(int)x;return k-(k>x);}
static float floorf(float x) {return (float)floor(x);}
static double fmod(double x,double y) {return x-(int)(x/y)*y;}
static float sqrtf(float x) {if(x==0)return 0;float y=x;for(int i=0;i<15;i++) y=(y+x/y)*.5f;return y;}
static const float *table;
static float sinf(float x) {return table[(int)(x*(512.f/6.2831853f)+.5f)];}
#ifdef AFTERGLOW_PORTABLE
""" + header(menu) + """
#else
""" + header(source("nintendont/start-menu.patch")) + """
#endif
""" + strip + """
extern "C" void entry(const float *src,int scene,int wide,int t) {
    table=src;
    sky_which=scene&1;
    sky_round=wide?.75f:1.f;
    sky_sun=src[514];
    Sky_Draw(t*.0625,src[513],strip);
    if(scene>=2) {
        SkyColor c={200,22,255};
        for(int i=-2;i<=361;i++) {
            wgPipe->f=Sky_Any(i);
            __asm__ volatile("" ::: "memory");
        }
        Sky_Dot(-82,480,2.9f,c,.5f);
        Sky_Dot(662,0,2.9f,c,.5f);
        if(scene==2) {
            // t encodes the motion of reflection zero in thousandths of a cycle.
            Sky_Draw((t/1000.)/.055,src[513],strip);
        }
        Sky_Glow(-410,900,1200,.87f,c,.73f);
        Sky_Glow(993,-401,972,.1f,c,.01f);
    }
}
"""
    if launcher:
        patch=source("nintendont/start-menu.patch")
        start=patch.rindex("#if defined(__powerpc__)",0,patch.index("#define AG_SKY_PPC"))
        render=patch[start:patch.index("void Draw_Clip(",start)]
        start=patch.index("#define PAGE_LIGHT",start)
        cache=patch[start:patch.index("/* Draws right away",start)]
        code=code[:code.index(strip)].replace("#define HW_RVL","#define HW_RVL\n#define true 1\ntypedef _Bool bool;")
        code+="""
#define NARROW .75f
#define setSpread(x)
#define guMtxTrans(...)
#define GX_LoadPosMtxImm(...)
#define endQuads()
typedef int Mtx;
static int wideTV;
static float skyFrom;
static unsigned drawn;
static struct { double time; float tint; } calm;
static void memcpy(void *dst,const void *src,unsigned size) {
    for(unsigned i=0;i<size;i++) ((unsigned char*)dst)[i]=((const unsigned char*)src)[i];
}
""" + render + cache + """
void entry(const float *src,int scene,int wide,int t) {
    table=src;
    sky_which=scene;
    wideTV=wide;
    sky_sun=src[514];
    drawn=t;
    calm.time=t/60.;
    calm.tint=src[513];
    skyLight=1;
    drawSky();
    if(t%8==0) {
        skyLight=PAGE_LIGHT;
        drawSky();
    }
}
"""
    state=compile_test(tmp,code,("sky_strip.S","sky_row.S"),cpp=not launcher)
    cpu=state[0]
    cpu.reg_write(UC_PPC_REG_MSR,cpu.reg_read(UC_PPC_REG_MSR)|0x2000)
    return state


def check(launcher):
    with tempfile.TemporaryDirectory() as folder:
        state=build(Path(folder),launcher)
        stream=bytearray()
        def record(cpu,access,addr,size,value,user):
            stream.extend((value & ((1<<(8*size))-1)).to_bytes(size,"big"))
        state[0].hook_add(UC_HOOK_MEM_WRITE,record,begin=PIPE,end=PIPE+3)
        table=b"".join(struct.pack(">f",math.sin(i*math.pi/256)) for i in range(513))
        for scene in range(2 if launcher else 4):
            for wide in (0,1):
                times=[(0,1,1),(711,.66,.4),(59210,.55,0)]
                if scene<2:
                    # Exercise the boundaries where either gradient phase wraps.
                    times.extend((t,light,1) for t,light in (
                        (1,0),(495,.75),(496,.5),(497,1),(687,.999),(688,.25),(689,.01),
                        (17917,.9),(90001,1.01),(265711,.45)))
                if scene==0 and wide and not launcher:
                    # The foreground moves 56 pixels/sec, i.e. 7/32 of
                    # a 16-pixel cell per tick. Cover all retained lengths.
                    cell=0
                    times.append((0,1,1))
                    for delta in range(44):
                        cell+=delta
                        tick=(cell*32+6)//7
                        assert tick*7//32==cell
                        times.append((tick,.75,1))
                    for speed in (56,24,9):
                        wrap=36000*16//speed
                        times.extend((t,1,1) for t in (wrap-1,wrap,wrap+1,wrap-2))
                if scene==2:
                    times.extend((t,1,1) for t in (149,150,151,799,800,801,999,1000,1001))
                if launcher:
                    start=1200+scene*180+wide*60
                    times=[(start+i,.5+i/30,1) for i in range(16)]
                for t,light,sun in times:
                    data=table+struct.pack(">ff",light,sun)
                    results=[]
                    measure=(t==711 and scene<2 and wide) or (t==0 and scene==0 and not wide)
                    if launcher:
                        measure=t==start+1 and wide==1
                    for name in ("portable","native"):
                        stream.clear()
                        _,count=run(state,name,(SRC,scene,wide,t),data,4,DST,measure)
                        results.append((bytes(stream),count))
                    (ref,before),(asm,after)=results
                    assert len(ref)>8000
                    if ref!=asm:
                        k=next((k for k,(x,y) in enumerate(zip(ref,asm)) if x!=y),min(len(ref),len(asm)))
                        raise AssertionError((scene,wide,t,k,ref[k:k+16],asm[k:k+16]))
                    if measure:
                        print("Launcher sky" if launcher else "Games sky",scene,"initial" if t==0 else "steady","reference/PPC with math stubs",before,after)
                        assert after<before
        print("PASS 64 launcher frames including cached redraws" if launcher else
              "PASS 139 sky cases including hill cache shifts, wraps, reflection transitions and clipped glows")


if __name__=="__main__":
    check(False)
    check(True)
