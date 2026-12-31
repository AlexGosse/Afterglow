"""Replay real pipe projection, lighting and seam closure on both PPC paths."""
from pathlib import Path
import math
import random
import re
import struct
import tempfile

from unicorn.ppc_const import UC_PPC_REG_MSR
from quick_input import ROOT, SRC, compile_test, run
from check import DST


def f32(x):
    return struct.unpack(">f",struct.pack(">f",x))[0]


def build(tmp,games):
    patch="\n".join(s[1:] for s in (ROOT/"nintendont/start-menu.patch").read_text().splitlines())
    first=patch.index("#define PIPES_SIDES")
    header=patch[first:patch.index("static inline void Pipes_Straight",first)]
    if games:
        menu="\n".join(s[1:] for s in (ROOT/"menu/afterglow-menu.patch").read_text().splitlines())
        original=menu[menu.index("#define PIPES_SIDES"):menu.index("static inline void Pipes_Straight")]
        header="#ifdef AFTERGLOW_PORTABLE\n"+original+"\n#else\n"+header+"\n#endif\n"
    header=re.sub(r"#define PIPES_(STRIPS|GROWING).*",r"#define PIPES_\1 1",header)
    angles=[f32(f32(i*f32(6.2831853))/12) for i in range(12)]
    trig=",".join(str(f32(fn(w)))+"f" for w in angles for fn in (math.sin,math.cos))
    c="""
#define HW_RVL
#define NULL ((void*)0)
// Use identical trig values for both paths without linking a host libm.
static const float trig[24]={""" + trig + """};
static float sinf(float w) {return trig[2*(int)(w*1.91f+.5f)];}
static float cosf(float w) {return trig[2*(int)(w*1.91f+.5f)+1];}
static const float *sides;
static float sqrtf(float x) {return x==sides[0] ? sides[1] : sides[3];}
""" + header + """
typedef struct {PipeRing a,b; float turn[3][3],radial[4]; int color,keep;} Input;
void entry(const Input *in,int n,PipeCorner *out) {
    Pipes p;
    while(n--) {
        p.keptCount=p.growingCount=0;
        for(int i=0;i<3;i++) for(int j=0;j<3;j++) p.turn[i][j]=in->turn[i][j];
        sides=in->radial;
        Pipes_Band(&p,&in->a,&in->b,in->color,in->keep);
        const PipeCorner *src=in->keep ? p.kept[0] : p.growing[0];
        for(int i=0;i<PIPES_CORNERS;i++) *out++=src[i];
        in++;
    }
}
"""
    if games:
        c=c.replace("((void*)0)","nullptr").replace("void entry(", 'extern "C" void entry(')
    state=compile_test(tmp,c,("pipe_ring.S","pipe_project.S"),cpp=games)
    cpu=state[0]
    cpu.reg_write(UC_PPC_REG_MSR,cpu.reg_read(UC_PPC_REG_MSR)|0x2000)
    return state


def check(games):
    rng=random.Random(671)
    with tempfile.TemporaryDirectory() as folder:
        state=build(Path(folder),games)
        for batch in range(48):
            data=bytearray()
            for i in range(12):
                samples=[]
                radial=[]
                for j in range(2):
                    angle=rng.uniform(-3,3)
                    s,t=math.sin(angle),math.cos(angle)
                    lean=f32(rng.choice([-1.,0.,1.,rng.uniform(-1,1)]))
                    radius=rng.choice([0,.21,.33,rng.random()])
                    if batch>=36:
                        # Deliberately cross both depth clamps, even outside the room.
                        samples.extend([7,5.5,25 if j else -40])
                    else:
                        samples.extend([rng.uniform(0,12) for _ in range(3)])
                    samples.extend([s,t,0,0,0,1,t,-s,0,radius,lean])
                    radial.extend([f32(1-lean*lean),math.sqrt(1-lean*lean)])
                angle=rng.uniform(-3,3)
                s,t=math.sin(angle),math.cos(angle)
                if batch<12:
                    turn=(t,0,s,0,1,0,-s,0,t)
                elif batch<36:
                    a,b=rng.uniform(-3,3),rng.uniform(-3,3)
                    u,v=math.sin(a),math.cos(a)
                    w,z=math.sin(b),math.cos(b)
                    turn=(z*t,z*s*u-w*v,z*s*v+w*u,w*t,w*s*u+z*v,w*s*v-z*u,-s,t*u,t*v)
                else:
                    turn=(1,0,0,0,1,0,0,0,1)
                data.extend(struct.pack(">41fii",*samples,*turn,*radial,i%6,i//6))
            results=[run(state,name,(SRC,12,DST),bytes(data),12*26*16,DST,batch<2)
                     for name in ("portable","native")]
            (ref,before),(asm,after)=results
            if ref!=asm:
                k=next(i for i,(x,y) in enumerate(zip(ref,asm)) if x!=y)
                raise AssertionError((batch,k,k%16,ref[k:k+16],asm[k:k+16]))
            for k in range(0,len(asm),416):
                assert asm[k:k+32]==asm[k+384:k+416]
                assert asm[k+15:k+416:16]==bytes([255])*26
            if batch<2:
                print("Pipe bands C/PPC with math stubs",before,after)
                assert after<before
        print("PASS 576 bands, 14976 projected and lit corners")


if __name__=="__main__":
    check(False)
    check(True)
