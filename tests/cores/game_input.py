"""Replay GC, Wii Remote, Classic and pointer frames through both WiiFlow paths."""
from pathlib import Path
import random
import re
import struct
import tempfile

from unicorn.ppc_const import UC_PPC_REG_MSR
from quick_input import ROOT, SRC, compile_test, run
from check import DST


def build(tmp):
    patch="\n".join(line[1:] for line in (ROOT/"menu/afterglow-menu.patch").read_text().splitlines())
    buttons=next(s for s in patch.splitlines() if s.startswith("enum { UP = 1, DOWN = 2, LEFT = 4, RIGHT = 8, OK = 16"))
    a=patch.index("static bool otherHeld =")
    source=patch[a:patch.index("static void pick(Action",a)]
    masks={}
    for prefix in ("PAD_", "WPAD_"):
        names=sorted(set(re.findall(r"\b"+prefix+r"(?:BUTTON_|TRIGGER_|CLASSIC_BUTTON_|NUNCHUK_BUTTON_)[A-Z_0-9]+",source)))
        for i,name in enumerate(names):
            masks[name]=1<<i
    code=buttons+"\n"+"\n".join(f"#define {s} {v}u" for s,v in masks.items())+"""
#ifndef AFTERGLOW_PORTABLE
#define AG_GAME_INPUT_PPC
#endif
typedef unsigned int u32;
#define NULL nullptr
#define CALM_MOVED 12.f
enum {WPAD_ERR_NONE=0, WPAD_EXP_NUNCHUK=1};
struct WPADData {int err; struct {int type;} exp; struct {int valid; int vres[2];float x,y;} ir;};
struct Pad {u32 g,w;int x,y;WPADData d;};
struct Frame {float dt,z;int wide,ready,wake,dx,dy;Pad pad[4];};
struct Calm {int dx,dy;};
static Calm calm;
static Frame *p;
static bool hand,ready,activity;
static int lastPad;
static u32 before=~0u;
static float handX,handY,dt;
static float fabsf(float a){return __builtin_fabsf(a);}
static bool tvWide(){return p->wide;}
static float zoom(){return p->z;}
static bool Calm_Step(Calm *,float,bool input){activity=input;return input && p->wake;}
#define PAD_ScanPads() ((void)0)
#define WPAD_ScanPads() ((void)0)
#define PAD_ButtonsHeld(i) p->pad[i].g
#define PAD_StickX(i) p->pad[i].x
#define PAD_StickY(i) p->pad[i].y
#define WPAD_Data(i) (p->pad[i].d.err==-2 ? nullptr : &p->pad[i].d)
#define WPAD_ButtonsHeld(i) p->pad[i].w
""" + source + """
struct Result {u32 actions,h,flags;float x,y;};
extern "C" void entry(Frame *f,int n,Result *r){
    for(p=f;n--;p++,r++){
        dt=p->dt;ready=p->ready;calm.dx=p->dx;calm.dy=p->dy;
        r->actions=pressed();
        r->h=before;
        r->flags=lastPad|(otherHeld<<1)|(hand<<2)|(activity<<3);
        r->x=handX;r->y=handY;
    }
}
"""
    state=compile_test(tmp,code,"game_input.S",cpp=True)
    cpu=state[0]
    cpu.reg_write(UC_PPC_REG_MSR,cpu.reg_read(UC_PPC_REG_MSR)|0x2000)
    return state,masks


def main():
    rng=random.Random(919)
    with tempfile.TemporaryDirectory() as folder:
        state,mask=build(Path(folder))
        def pad(g=0,w=0,x=0,y=0,err=-2,ext=0,ir=0,vx=640,vy=480,px=0,py=0):
            return struct.pack(">2I7i2f",g,w,x,y,err,ext,ir,vx,vy,px,py)
        def frame(*pads,dt=1/60,z=1,wide=0,ready=1,wake=0,dx=0,dy=0):
            return struct.pack(">2f5i",dt,z,wide,ready,wake,dx,dy)+b"".join(pads)+pad()*(4-len(pads))
        def compare(frames,label=None):
            data=b"".join(frames)
            args=(SRC,len(frames),DST)
            a,old=run(state,"portable",args,data,len(frames)*20,DST,bool(label))
            b,new=run(state,"native",args,data,len(frames)*20,DST,bool(label))
            if a!=b:
                i=next(i for i in range(len(a)) if a[i]!=b[i])//20
                raise AssertionError((label,i,struct.unpack_from(">3I2f",a,i*20),struct.unpack_from(">3I2f",b,i*20)))
            if label:
                print("WiiFlow input",label,old,new)
                assert new<old
            return len(frames)
        total=compare([frame()]*60,"idle")
        remote=pad(w=mask["WPAD_BUTTON_DOWN"],err=0,ir=1,px=340,py=195)
        total+=compare([frame(remote)]*120,"scroll")
        total+=compare([frame(pad(x=90),remote,pad(w=mask["WPAD_CLASSIC_BUTTON_A"],err=0),pad(g=mask["PAD_BUTTON_START"]))]*60,"four controllers")
        frames=[]
        for name,b in mask.items():
            p=pad(w=b,err=0,ext=1) if name.startswith("WPAD") else pad(g=b)
            frames.extend([frame(),frame(p),frame(p),frame(),frame(p,wake=1),frame(p),frame()])
        for length in (1,2,19,20,21,29,30,31,32,60,200):
            for name in ("WPAD_BUTTON_2","WPAD_CLASSIC_BUTTON_Y","WPAD_BUTTON_PLUS","WPAD_BUTTON_UP"):
                p=pad(w=mask[name],err=0)
                frames.extend([frame(p)]*length+[frame()])
        for x in (-128,-46,-45,-44,0,44,45,46,127):
            for y in (-128,-46,-45,-44,0,44,45,46,127):
                frames.append(frame(pad(x=x,y=y)))
        # The pointer must move strictly more than 12 pixels. Menu drift
        # alone must never reset the idle timeout or consume a button.
        for dx in range(-4,5):
            for px,py in [(320,240),(332,252),(332.01,252),(332,239),(332,227),(320,240)]:
                frames.append(frame(pad(err=0,ir=1,px=px,py=py),wake=1,dx=dx,dy=-dx))
        for _ in range(1800):
            pads=[pad(rng.getrandbits(16),rng.getrandbits(32),rng.randrange(-128,128),rng.randrange(-128,128),
                      rng.choice([-2,-1,0,0]),rng.randrange(3),rng.randrange(2),rng.choice([0,640,1024]),
                      rng.choice([0,480,768]),rng.random()*900,rng.random()*600) for _ in range(4)]
            frames.append(frame(*pads,dt=rng.choice([0,.25,1/50,1/60]),z=rng.choice([1,.9]),wide=rng.randrange(2),
                                wake=rng.randrange(8)==0,ready=rng.randrange(4)!=0,dx=rng.randrange(-4,5),dy=rng.randrange(-4,5)))
        total+=compare(frames)
        print("PASS",total,"WiiFlow input frames")


if __name__=="__main__":
    main()
