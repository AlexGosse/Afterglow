"""Compare WiiFlow labels, bounded ellipses and batched GX quad payloads."""
from pathlib import Path
import random
import struct
import tempfile

from unicorn import UC_HOOK_MEM_WRITE
from unicorn.ppc_const import UC_PPC_REG_MSR
from quick_input import ROOT, SRC, compile_test, run
from check import DST
from sky_strip import PIPE, GX_MOCK


def build(tmp):
    patch="\n".join(line[1:] for line in (ROOT/"menu/afterglow-menu.patch").read_text().splitlines())
    font=patch[patch.index("typedef struct { short x, y, w, adv; } Glyph;"):patch.index("#define TILES 7")]
    start=patch.index("static void quad(")
    quad=patch[start:patch.index("static void image(",start)]
    start=patch.index("#ifdef AG_GAME_TEXT_PPC")
    labels=patch[start:patch.index("/* ---------------------------------------------------------------- shelf layout",start)]
    start=patch.rindex("#ifdef AG_GAME_GRID_PPC",0,patch.index("static void nine(const TexData"))
    grid=patch[start:patch.index("/* one plain color",start)]
    a=patch.rindex("#ifdef AG_GAME_TEXT_PPC",0,patch.index("static void drawCover("))
    cover=patch[a:patch.index("static void drawFavorite(",a)]
    code=GX_MOCK.replace("typedef _Bool bool;","").replace("#define NULL ((void *)0)","#define NULL nullptr")
    code+="""
#ifndef AFTERGLOW_PORTABLE
#define AG_GAME_TEXT_PPC
#define AG_GAME_GRID_PPC
#define AG_GAME_DOTS_PPC
#endif
typedef signed char s8;
struct Color {u8 r,g,b,a;};
struct TexData {const char *data;};
static TexData fontTex,pillTex;
static bool wide;
static float ga;
static bool tvWide() {return wide;}
#define bind(t) ((void)0)
static float floorf(float x) {int i=(int)x;return (float)(i-(x<i));}
static int strlen(const char *s) {const char *p=s;while(*p)p++;return p-s;}
static void strlcpy(char *d,const char *s,int n) {
    while(--n && *s) *d++=*s++;
    *d=0;
}
static void strlcat(char *d,const char *s,int n) {
    int k=strlen(d);strlcpy(d+k,s,n-k);
}
static inline void GX_TexCoord2f32(float u,float v) {
    wgPipe->f=u;
    __asm__ volatile("" ::: "memory");
    wgPipe->f=v;
    __asm__ volatile("" ::: "memory");
}
""" + font + quad + grid + labels + """
static char *strtok_r(char *s,const char *,char **save){
    if(!s) s=*save;
    while(*s==' ') ++s;
    if(!*s) return nullptr;
    char *t=s;
    while(*s && *s!=' ') ++s;
    if(*s) *s++=0;
    *save=s;
    return t;
}
namespace std {static float max(float a,float b){return a>b?a:b;}}
static const Color SOFT={236,208,220,255};
struct Item {char title[64];u8 thumb; TexData tex;};
#define nine(...) ((void)0)
#define image(...) ((void)0)
""" + cover + """
#undef nine
#undef image

struct Row {float x,y,align,fade,limit; Color c; int f,wide,have; char s[128];};
struct Result {float width;char title[96];};
extern "C" void entry(Row *p,int n,Result *out) {
    while(n--) {
        ga=p->fade;wide=p->wide;fontTex.data=p->have?p->s:nullptr;
        if(p->have==5){
            if(p->f==1) quad(p->x,p->y,p->align,p->limit,0,0,1,1,p->c);
            else if(p->f==2) quad(p->x,p->y,p->align,p->limit,.5f,.5f,.5f,.5f,p->c);
            else quad(p->x,p->y,p->align,p->limit,.25f,.125f,.625f,.875f,p->c);
            p++;out++;continue;
        }
        if(p->have==4){
            Item t;
            strlcpy(t.title,p->s,64);
            t.thumb=2;t.tex.data=nullptr;
            drawCover(t,p->x,p->y,p->align,p->limit,false);
            p++;out++;continue;
        }
        if(p->have==3) {
            pillTex=fontTex;
            circle(p->f,p->align);
            p++;out++;continue;
        }
        if(p->have==2) {
            nine(fontTex,p->x,p->y,p->align,p->limit,12.f,p->c);
            p++;out++;continue;
        }
        float limit=p->limit;
        if(limit==-1) limit=(94*glyphs[p->f]['i'-32].adv+3*glyphs[p->f]['.'-32].adv)/64.f;
        if(limit==-2) limit=(93*glyphs[p->f]['i'-32].adv+3*glyphs[p->f]['.'-32].adv)/64.f;
        const char *s=fit(p->f,p->s,limit);
        char *d=out->title;
        out->width=textW(p->f,s);
        while((*d++=*s++));
        text(p->f,p->s,p->x,p->y,p->c,p->align);
        p++;out++;
    }
}
"""
    state=compile_test(tmp,code,("text_metrics.S","text_emit.S","nine_grid.S","game_dots.S","game_words.S"),cpp=True)
    cpu=state[0]
    cpu.reg_write(UC_PPC_REG_MSR,cpu.reg_read(UC_PPC_REG_MSR)|0x2000)
    return state


def main():
    rng=random.Random(316)
    with tempfile.TemporaryDirectory() as folder:
        state=build(Path(folder))
        stream=bytearray()
        def record(cpu,access,addr,size,value,user):
            stream.extend((value & ((1<<(8*size))-1)).to_bytes(size,"big"))
        state[0].hook_add(UC_HOOK_MEM_WRITE,record,begin=PIPE,end=PIPE+3)

        def compare(rows,measure=False):
            data=b"".join(struct.pack(">5f4I128s",*row) for row in rows)
            expected=sum(1 if row[-2]==5 else 8 if row[-2]==3 else 9 if row[-2]==2 else len(row[-1].replace(b" ",b"")) for row in rows if row[-2])
            results=[]
            for name in ("portable","native"):
                stream.clear()
                out,count=run(state,name,(SRC,len(rows),DST),data,len(rows)*100,DST,measure)
                # A GX_Begin per glyph becomes one per run. Each vertex has
                # 24 bytes, with four vertices for every non-space character.
                pos=0
                payload=bytearray()
                while pos<len(stream):
                    command=struct.unpack_from(">I",stream,pos)[0]
                    assert command>>16==0x9800 and command%4==0
                    size=(command&65535)*24
                    pos+=4
                    payload.extend(stream[pos:pos+size])
                    pos+=size
                assert pos==len(stream)
                if rows[0][-2]!=4:
                    assert len(payload)==96*expected
                results.append((out,payload,count))
            (a,b,before),(c,d,after)=results
            if a!=c:
                i=next(i for i in range(len(a)) if a[i]!=c[i])//100
                raise AssertionError((rows[i],a[i*100:i*100+100],c[i*100:i*100+100]))
            assert len(b)==len(d),(len(b),len(d),rows)
            assert b==d, (next(i for i in range(len(b)) if b[i]!=d[i]),rows[0])
            if measure:
                print("Textured rectangles" if rows[0][-2]==5 else "Missing cover labels" if rows[0][-2]==4 else "Loading dots" if rows[0][-2]==3 else "WiiFlow panels" if rows[0][-2]==2 else "WiiFlow labels with test libc", "C++/PPC",before,after)
                assert after<before

        titles=[b"",b" ",b"    ",b"a",b"   ABC    ",b"A  B C",b"\xff\x80\x01",
                b"Wii Sports Resort",b"i"*93,b"i"*94,b"i"*95,b"i"*94+b"W",b"W"*127]
        rows=[(320,80.5,.5,.75,w,0xffffffdd,f,wide,1,s)
              for f in range(3) for wide in (0,1) for s in titles
              for w in (0,72,500,65535,float("nan"))]
        rows.extend((320,80,.5,1,limit,0xffffffff,f,0,1,b"i"*n+b"W"*(95-n))
                    for f in range(3) for n,limit in [(93,-2),(94,-1)])
        for i in range(180):
            s=bytes(rng.choices(list(range(1,256))+[32]*20,k=rng.randrange(64)))
            rows.append((rng.choice([-70000,70000,rng.uniform(-100,640)]),rng.uniform(-100,520),
                         rng.choice([0,.5,1]),rng.random(),rng.uniform(0,640),rng.getrandbits(32),
                         i%3,i%2,int(i%11!=0),s))
        for i in range(0,len(rows),6):
            compare(rows[i:i+6])
        for wide in (0,1):
            compare([(320,30*i,.5,.75,512,0xffeeccff,i%3,wide,1,b"Wii Sports Resort") for i in range(6)],True)
        panels=[(rng.uniform(-640,640),rng.uniform(-480,480),rng.uniform(0,800),rng.random(),
                 rng.uniform(0,550),rng.getrandbits(32),0,i%2,2,b"") for i in range(240)]
        for i in range(0,len(panels),6):
            compare(panels[i:i+6])
        for wide in (0,1):
            compare([(64,55*i,512,.75,48,0xffeeccff,0,wide,2,b"") for i in range(6)],True)
        dots=[(0,0,alpha,fade,0,0,step,wide,3,b"") for step in range(8) for wide in (0,1)
              for alpha in (0,1,.5,rng.random()) for fade in (0,1,.75,rng.random())]
        for i in range(0,len(dots),6):
            compare(dots[i:i+6],i==0)
        names=[b"",b" ",b" A  B ",b"Wii Sports Resort",b"Super Mario Galaxy",
               b"i"*63,b"W"*63,b"W "*31+b"W",b" "*63,b"a "*16+b"XYZ",b"Pok\\x7fmon",b"ABC  DEF    G"]
        covers=[(125.75,130.25,w,.75,h,0,0,wide,4,title) for title in names
                for w,h in ((58,81),(84,117),(112,156),(12,600),(90.72,126.36)) for wide in (0,1)]
        for i in range(120):
            s=bytes(rng.choices(list(range(1,256))+[32]*50,k=rng.randrange(64)))
            covers.append((rng.uniform(-100,600),rng.uniform(-100,480),rng.uniform(45,156),rng.random(),
                           rng.uniform(65,188),0,0,i%2,4,s))
        for i in range(0,len(covers),4):
            compare(covers[i:i+4])
        for wide in (0,1):
            compare([(70*i,12,58,1,81,0,0,wide,4,b"Wii Sports Resort") for i in range(6)],True)
        quads=[(x,y,w,fade,h,c,0,wide,5,b"") for x,y,w,fade,h,c,f,wide,kind,name in panels]
        for i in range(0,len(quads),6):
            compare(quads[i:i+6],i==0)
        for wide in (0,1):
            compare([(72*i,20,58,1,81,0xffffffff,1,wide,5,b"") for i in range(6)],True)
            compare([(-240,30*i,1120,.25,30,0xff0012ef,2,wide,5,b"") for i in range(6)],True)
        print("PASS",len(quads)+24,"textured rectangles")
        print("PASS",len(covers),"missing covers")
        print("PASS",len(dots),"loading circles")
        print("PASS",len(rows),"WiiFlow labels and bounded titles,",len(panels),"panels")


if __name__=="__main__":
    main()
