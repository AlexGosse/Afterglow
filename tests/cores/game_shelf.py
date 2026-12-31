"""Exercise actual WiiFlow grid and navigation code against the C++ fallback."""
from pathlib import Path
import random
import struct
import tempfile

from unicorn.ppc_const import UC_PPC_REG_MSR
from quick_input import ROOT, SRC, compile_test, run


def build(tmp):
    patch="\n".join(line[1:] for line in (ROOT/"menu/afterglow-menu.patch").read_text().splitlines())
    start=patch.index("static float coverW(void)")
    grid=patch[start:patch.index("/* ---------------------------------------------------------------- controllers",start)]
    flags=patch[patch.index("float total = 0;",patch.index("/* the systems along the top")):]
    flags=flags[:flags.index("#endif")+6]
    start=patch.index("if(hand && moved && handY > TOP && handY < BOTTOM)")
    pointer=patch[start:patch.index("/* pointing at the top or bottom edge scrolls */",start)]
    start=patch.index("int sys = -1;",patch.index("static void drawShelf(void)"))
    draw=patch[start:patch.index("GX_SetScissor(0, 0",start)]
    ease=next(line for line in patch.splitlines() if line.startswith("static float ease("))
    start=patch.rindex("#ifdef AG_GAME_SHELF_PPC",0,patch.index("int thumbTodo(void)"))
    thumbs=patch[start:patch.index("void setThumb(",start)]
    code="""
#ifndef AFTERGLOW_PORTABLE
#define AG_GAME_SHELF_PPC
#endif
typedef unsigned char u8;
typedef unsigned int u32;
enum {SYS_COUNT=7};
static int sel;
static bool small;
static float contentH,scrollTo;
const float TOP=62.f,BOTTOM=411.f;
static float fabsf(float x){return __builtin_fabsf(x);}
namespace std {
static float min(float x,float y){return y<x?y:x;}
static float max(float x,float y){return x<y?y:x;}
}
// Vary the offsets from the launcher. The game SDK header is opaque.
struct Item {u8 hdr[513],sys,thumb,opaque[193];float x,y,pop;int row;};
static struct {
    Item *p; u32 n;
    u32 size() const {return n;}
    bool empty() const {return n==0;}
    Item &operator[](u32 i){return p[i];}
} items;
static bool shelf;
static struct {int item;} fav;
""" + grid + ease + "\n" + thumbs.replace("int thumbTodo(", "static int thumbTodo(") + """
static float scroll;
static u32 *trace;
static const int SOFT=0,sysName[7]={0,1,2,3,4,5,6};
static void text(int,int sys,float x,float y,int){
    *trace++=sys; *trace++=__builtin_bit_cast(u32,x); *trace++=__builtin_bit_cast(u32,y);
}
static void drawCover(const Item &t,float x,float y,float w,float h,bool selected){
    *trace++=(&t-items.p)*2+selected;
    *trace++=__builtin_bit_cast(u32,x); *trace++=__builtin_bit_cast(u32,y);
    *trace++=__builtin_bit_cast(u32,w); *trace++=__builtin_bit_cast(u32,h);
}
static void frame(){
""" + draw + """
}

extern "C" void entry(Item *p,u32 n,int compact,int first,int count,int mode){
    items.p=p;
    items.n=n;
    small=compact;
    u32 *out=(u32 *)(p+n);
    if(mode==6){
        fav.item=compact;
        for(int i=first;i<first+count;i++){
            sel=i;
            shelf=true;*out++=thumbTodo();
            shelf=false;*out++=thumbTodo();
        }
        return;
    }
    if(mode==4 || mode==5){
        layout();
        for(int i=0;i<count;++i){
            if(mode==4 && i==23){
                small=!small;
                layout();
            }
            sel=out[0]; scroll=__builtin_bit_cast(float,out[1]);
            trace=out+2;
            frame();
            out+=320;
            if(mode==4)
                for(u32 j=0;j<n;j++) *out++=__builtin_bit_cast(u32,p[j].pop);
        }
        return;
    }
    if(mode==3){
        const bool hand=true,moved=true;
        for(int i=0;i<count;i++){
            float *q=(float *)out;
            float handX=q[0],handY=q[1],scroll=q[2];
            sel=first;
            """ + pointer + """
            out[3]=sel;
            out+=4;
        }
        return;
    }
    if(mode!=2){
        layout();
        *((float *)out++)=contentH;
        """ + flags + """
        for(int i=0;i<SYS_COUNT;i++) *out++=has[i];
    }
    if(mode==1) return;
    for(int i=first;i<first+count;i++){
        sel=i;moveRow(-1);*out++=sel;
        sel=i;moveRow(1);*out++=sel;
        if(mode!=2){
            sel=i;moveSystem(-1);*out++=sel;
            sel=i;moveSystem(1);*out++=sel;
        }
    }
}
"""
    state=compile_test(tmp,code,("game_shelf.S","shelf_nav.S"),cpp=True)
    cpu=state[0]
    cpu.reg_write(UC_PPC_REG_MSR,cpu.reg_read(UC_PPC_REG_MSR)|0x2000)
    return state


def main():
    rng=random.Random(823)
    with tempfile.TemporaryDirectory() as folder:
        state=build(Path(folder))
        def compare(systems,compact,mode=0):
            n=len(systems)
            data=b"".join(b"Q"*513+bytes([v])+b"M"*194+b"?"*8+bytes(4)+b"?"*4 for v in systems)
            data+=bytes(32+n*16)
            first,count=(n//2,4) if mode==2 else (0,n)
            if mode==2:
                data=run(state,"portable",(SRC,n,compact,0,0,1),data,len(data),SRC)[0]
            args=(SRC,n,compact,first,count,mode)
            a,old=run(state,"portable",args,data,len(data),SRC,bool(mode))
            b,new=run(state,"native",args,data,len(data),SRC,bool(mode))
            if a!=b:
                i=next(i for i in range(len(a)) if a[i]!=b[i])
                raise AssertionError((compact,n,i,divmod(i,724),a[i:i+8],b[i:i+8]))
            if mode:
                print("WiiFlow",n,"compact",compact,"layout" if mode==1 else "8 row moves",old,new)
                assert new<old
        def point(n,compact,measure=False):
            data=b"".join(b"Q"*513+bytes([i*7//n])+b"M"*194+b"?"*8+bytes(4)+b"?"*4 for i in range(n))
            data=run(state,"portable",(SRC,n,compact,0,0,1),data+bytes(32),len(data)+32,SRC)[0][:-32]
            w,h=(58,81) if compact else (84,117)
            samples=[]
            for i in (range(n) if not measure else (0,n//2,n-1)):
                x,y=struct.unpack_from(">ff",data,724*i+708)
                scroll=max(0,y-90)
                top=y-scroll+62
                if measure:
                    samples.append((x+1,top+1,scroll))
                else:
                    for dx in (-.01,0,w-.01,w):
                        for dy in (-.01,0,h-.01,h):
                            samples.append((x+dx,top+dy,scroll))
                    samples.append((rng.uniform(-20,660),rng.uniform(40,430),rng.uniform(0,y)))
            samples.extend([(float("nan"),100,0),(100,float("nan"),0)])
            data+=b"".join(struct.pack(">3fI",*sample,0) for sample in samples)
            args=(SRC,n,compact,n//3,len(samples),3)
            a,old=run(state,"portable",args,data,len(data),SRC,measure)
            b,new=run(state,"native",args,data,len(data),SRC,measure)
            if a!=b:
                i=next(i for i in range(len(a)) if a[i]!=b[i])
                raise AssertionError((compact,n,i,samples[(i-724*n)//16]))
            if measure:
                print("WiiFlow pointer",n,"compact",compact,old,new)
                assert new<old
            return len(samples)
        def frames(n,compact,busy=False,measure=False):
            count=8 if measure else 76
            data=b"".join(b"Q"*513+bytes([i*7//n])+b"M"*194+struct.pack(">4f",0,0,
                            rng.random() if busy else 0,0) for i in range(n))
            for i in range(count):
                at=(rng.randrange(n) if i<40 else 0) if n else 0
                scroll=[0,54,114,117,151,164,280,311,0.001,34.5][i%10] if i<30 else rng.uniform(0,n*20)
                data+=struct.pack(">If",at,scroll)+bytes(318*4+(0 if measure else n*4))
            args=(SRC,n,compact,0,count,5 if measure else 4)
            a,old=run(state,"portable",args,data,len(data),SRC,measure)
            b,new=run(state,"native",args,data,len(data),SRC,measure)
            if a!=b:
                i=next(i for i in range(len(a)) if a[i]!=b[i])
                raise AssertionError((compact,n,i,divmod(i-n*724,1280+n*4),a[i:i+8],b[i:i+8]))
            if measure:
                print("WiiFlow layout and 8 frames, mocked draws",n,compact,old,new)
                assert new<old
            return count
        def thumbnails(states,favorite,measure=False):
            n=len(states)
            count=1 if measure or n==0 else n
            data=b"".join(b"Q"*514+bytes([v])+b"M"*209 for v in states)+bytes(8*count)
            args=(SRC,n,favorite,n//2 if measure else 0,count,6)
            a,old=run(state,"portable",args,data,len(data),SRC,measure)
            b,new=run(state,"native",args,data,len(data),SRC,measure)
            assert a==b,(states,favorite)
            if measure:
                print("WiiFlow two completed thumbnail queue scans",n,old,new)
                assert new<old
            return count*2
        cases=points=draws=0
        scans=thumbnails([2]*1400,-1,True)
        for n in (0,1,2,9,30,99,200):
            for favorite in (-1,n-1):
                for states in ([1]*n,[0]*n,[i%3 for i in range(n)],
                               [rng.randrange(3) for _ in range(n)]):
                    scans+=thumbnails(states,favorite)
        print("PASS",scans,"thumbnail requests")
        for compact in (0,1):
            for n in (*range(21),35,58,100,219):
                for systems in ([2]*n,sorted(rng.randrange(7) for _ in range(n)),[i//5%7 for i in range(n)]):
                    compare(systems,compact)
                    cases+=n*4
            for n in (1,7,18,117,1400):
                points+=point(n,compact,n==1400)
            for n in (0,1,13,68,200):
                draws+=frames(n,compact)
            draws+=frames(100,compact,True)
            draws+=frames(1400,compact,measure=True)
            for mode in (1,2):
                compare([i//200 for i in range(1400)],compact,mode)
        print("PASS",draws,"frames,",points,"pointer cases,",cases,"WiiFlow selections and grid metadata")


if __name__=="__main__":
    main()
