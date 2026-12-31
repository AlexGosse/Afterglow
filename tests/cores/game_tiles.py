"""Compare seven-tile input, queued actions, and highlight transitions."""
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
    a=patch.rindex("#ifdef AG_GAME_INPUT_PPC",0,patch.index("static void think(u32 p)"))
    home=patch[a:patch.index("\n\tif(p & BACK && from",a)]
    a=patch.index("#ifdef AG_GAME_INPUT_PPC",patch.index("static void drawHome("))
    lights=patch[a:patch.index("\n\tdrawFavorite();",a)]
    rect=next(s for s in patch.splitlines() if "short tileRect[TILES]" in s)
    declarations="\n".join(s for s in patch.splitlines() if s.startswith(("#define TILES 7",
        "enum { UP = 1, DOWN = 2, LEFT = 4, RIGHT = 8, OK = 16", "static float ease(")) or "enum Action { NONE" in s)
    code="""
#ifndef AFTERGLOW_PORTABLE
#define AG_GAME_INPUT_PPC
#endif
typedef unsigned int u32;
static float fabsf(float x){return __builtin_fabsf(x);}
""" + declarations + "\n" + rect + """
static bool hand,shelf,wantShelf,wantFav,wantDisc,ready,wantPlay,tellIt;
static float handX,handY,onAlpha[TILES]={1};
static int tile,noteTimer;
static char from[2];
static struct {int item;} fav;
static u32 event,visible;
static void pick(Action a,int i=0){event=(event<<10)|(a<<6)|i;}
static void note(const char *){event=(event<<10)|63;}
""" + home + """
    event=1000+moved;
}
#define image(t,x,y,w,h,a) (::visible|=1u<<i)
static void fade(){
""" + lights + """
}
struct Frame {float x,y;u32 buttons,flags;int start;};
struct Result {int tile,note;u32 event,visible,flags;float alpha[TILES];};
extern "C" void entry(Frame *p,int n,Result *q){
    while(n--){
        if(p->start>=0)tile=p->start;
        handX=p->x;handY=p->y;
        u32 f=p->flags;
        hand=f&1;shelf=f&2;ready=f&4;wantPlay=f&8;
        wantShelf=f&16;wantFav=f&32;wantDisc=f&64;tellIt=f&128;
        from[0]=(f&256)!=0;fav.item=(f&512)?3:-1;
        event=visible=0;
        think(p->buttons);
        fade();
        q->tile=tile;q->note=noteTimer;q->event=event;q->visible=visible;
        q->flags=shelf|wantShelf<<1|wantFav<<2|wantDisc<<3|tellIt<<4;
        for(int i=0;i<TILES;i++)q->alpha[i]=onAlpha[i];
        ++q;++p;
    }
}
"""
    state=compile_test(tmp,code,"game_tiles.S",cpp=True)
    cpu=state[0]
    cpu.reg_write(UC_PPC_REG_MSR,cpu.reg_read(UC_PPC_REG_MSR)|0x2000)
    return state,[tuple(map(int,r.split(","))) for r in re.findall(r"\{([\d,]+)\}",rect)]


def main():
    rng=random.Random(77)
    with tempfile.TemporaryDirectory() as folder:
        state,rects=build(Path(folder))
        assert len(rects)==7
        def compare(rows,label=None):
            data=b"".join(struct.pack(">ffIIi",*row) for row in rows)
            a,old=run(state,"portable",(SRC,len(rows),DST),data,48*len(rows),DST,bool(label))
            b,new=run(state,"native",(SRC,len(rows),DST),data,48*len(rows),DST,bool(label))
            if a!=b:
                k=next(k for k in range(len(a)) if a[k]!=b[k])
                raise AssertionError((k//48,k%48,rows[k//48],a[k:k+4],b[k:k+4]))
            if label:
                print(label,old,new)
                assert new<old
            return len(rows)
        total=compare([(0,0,0,4,0)]*120,"idle")
        total+=compare([(0,0,8 if i%30==0 else 0,4,-1) for i in range(300)],"tile changes")
        total+=compare([(x+w/2,y+h/2,0,5,-1) for x,y,w,h in rects]*18,"pointer")
        rows=[(0,0,p,4,t) for t in range(7) for p in range(64)]
        for x,y,w,h in rects:
            for dx in (8.99,9,w/2,w-9.01,w-9):
                for dy in (8.99,9,h/2,h-9.01,h-9):
                    rows.extend([(0,0,0,1,0),(x+dx,y+dy,16,5,1),(x+dx+2,y+dy,16,5,2)])
        rows.extend((rng.uniform(-10,650),rng.uniform(-10,490),rng.randrange(2048),rng.randrange(1024),
                     rng.randrange(-1,7)) for _ in range(4096))
        total+=compare(rows)
        print("PASS",total,"home input frames including actions and alpha")


if __name__=="__main__":
    main()
