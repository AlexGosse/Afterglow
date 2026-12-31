"""Compare the shared screensaver state for launcher C and games C++ builds."""
from pathlib import Path
import random
import struct
import tempfile

from unicorn.ppc_const import UC_PPC_REG_MSR
from quick_input import ROOT, SRC, compile_test, run
from check import DST


def header(path,section):
    source=(ROOT/path).read_text()
    a=source.index("diff --git a/"+section+" ")
    b=source.index("diff --git ",a+1)
    return "\n".join(s[1:] for s in source[a:b].splitlines()[6:] if not s.startswith("+#include"))


def build(tmp,cpp):
    h=header("nintendont/start-menu.patch","loader/include/calm.h")
    orig=header("menu/afterglow-menu.patch","source/menu/calm.h")
    a=h.index("#if defined(__powerpc__)")
    b=h.index("static inline bool Calm_Step",a)
    assert h[:a]+h[b:].replace("\n#endif\n\n#endif","\n\n#endif")==orig
    # Both versions call the same deterministic stand-ins. The target
    # continues to use libm. These functions expose argument rounding.
    code="""
#define HW_RVL
#ifndef __cplusplus
typedef _Bool bool;
#define true 1
#define false 0
#else
extern "C" {
#endif
float sinf(float);
float cosf(float);
float floorf(float);
#ifndef AFTERGLOW_PORTABLE
__attribute__((noinline)) float sinf(float x){
    // Feed negative values and both sides of the floor boundaries.
    if(x<0) return x;
    return (x-1.f)/(1.f+x);
}
__attribute__((noinline)) float cosf(float x){return (1.f-x)/(1.f+x);}
__attribute__((noinline)) float floorf(float x){int i=(int)x;return i-(x<i);}
#endif
#ifdef __cplusplus
}
#endif
""" + h + """
typedef struct { Calm c; float dt; int input,steps,wake; } Frame;
#ifdef __cplusplus
extern "C"
#endif
void entry(Frame *p,int n){
    while(n--){
        int wake=0;
        for(int j=0;j<p->steps;j++)
            wake+=Calm_Step(&p->c,p->dt,p->input!=0);
        p->wake=wake;
        ++p;
    }
}
"""
    state=compile_test(tmp,code,"calm_step.S",cpp=cpp)
    cpu=state[0]
    cpu.reg_write(UC_PPC_REG_MSR,cpu.reg_read(UC_PPC_REG_MSR)|0x2000)
    return state


def check(state):
    rng=random.Random(141)
    def frame(time=100,idle=0,dark=0,show=0,x=100,y=110,vx=66,vy=54,color=0,seed=7,
              after=180,mode=0,dt=1/60,pressed=0,steps=1):
        return struct.pack(">dffii fB3x 7fiIfi4x fiii",time,idle,dark,0,0,1,0,show,x,y,vx,vy,
                           208,40,color,seed,after,mode,dt,pressed,steps,0)
    def compare(rows,label=None):
        data=b"".join(rows)
        args=(SRC,len(rows))
        a,old=run(state,"portable",args,data,len(data),SRC,bool(label))
        b,new=run(state,"native",args,data,len(data),SRC,bool(label))
        if a!=b:
            i=next(i for i in range(len(a)) if a[i]!=b[i])
            j=i//96
            raise AssertionError((j,i%96,rows[j].hex(),a[j*96:j*96+96].hex(),b[j*96:j*96+96].hex()))
        if label:
            print(label,old,new)
            assert new<old
    rows=[]
    for mode in (0,1,2):
        for idle in (0,179.99,180,180.5,181,479,479.9,480,480.7,779.95,780,1555):
            for dt in (-1,0,1/60,.25,.3):
                for pressed in (0,1):
                    rows.append(frame(idle=idle,dt=dt,mode=mode,pressed=pressed,dark=float(idle>=180)))
    for k in range(4):
        for delta in (-1e-7,0,1e-7):
            for period in (240,307):
                rows.append(frame(time=(-(k+.5)/4+delta)*period/6.2831853,dt=0))
    for i in range(600):
        rows.append(frame(time=rng.uniform(0,1e7),idle=rng.choice([179.99,rng.random()*900]),
                          dark=rng.choice([0,rng.random()]),show=rng.choice([0,1]),x=rng.choice([32,400]),
                          y=rng.choice([32,408]),vx=rng.choice([-66,66]),vy=rng.choice([-54,54]),
                          color=i%6,seed=rng.getrandbits(32),mode=i%3,pressed=i%7==0,steps=rng.randrange(1,20)))
    for i in range(0,len(rows),100):
        compare(rows[i:i+100])
    compare([frame(steps=120)],"Active 120 frames C/PPC (mock libm)")
    compare([frame(idle=179.99,steps=720)],"Bounce 720 frames C/PPC (mock libm)")
    compare([frame(idle=179.99,steps=5000,dt=.25,mode=i) for i in range(3)])
    print("PASS",len(rows),"screen saver scenarios plus long runs")


if __name__=="__main__":
    for cpp in (False,True):
        with tempfile.TemporaryDirectory() as folder:
            check(build(Path(folder),cpp))
