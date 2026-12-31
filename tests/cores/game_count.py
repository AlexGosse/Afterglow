"""Check cached home labels through repeated library refreshes and redraws."""
from pathlib import Path
import random
import struct
import tempfile

from quick_input import ROOT, SRC, compile_test, run
from check import DST


def build(tmp):
    patch = "\n".join(line[1:] for line in (ROOT/"menu/afterglow-menu.patch").read_text().splitlines())
    a = patch.index("#ifdef AG_GAME_TITLES_PPC\n// Rebuilt")
    prep = patch[a:patch.index("static void drawHome(", a)]
    a = patch.index("#ifdef AG_GAME_TITLES_PPC\n\t\ttext(0, readyLabel", a)
    draw = patch[a:patch.index("\n\t}", a)]
    a = patch.index("#if defined(AG_GAME_TITLES_PPC)", patch.index("std::sort(items.begin()"))
    init = patch[a:patch.index("#endif", a)+6]
    code = """
#ifndef AFTERGLOW_PORTABLE
#define AG_GAME_TITLES_PPC
#endif
typedef unsigned char u8;
typedef unsigned int u32;
enum { SYS_EXTRA=6 };
struct Item {u8 pad[7],sys,tail[60];};
static struct {
    Item *p;
    u32 n;
    bool empty(){return n==0;}
    u32 size(){return n;}
    Item &operator[](u32 i){return p[i];}
} items;
static void strlcpy(char *b,const char *,int){*(u8 *)b=0;}
static void snprintf(char *b,int,const char *fmt,int n){
    b[0]=fmt[0];
    __builtin_memcpy(b+1,&n,4);
}
static u32 *out;
static void emit(const char *b){
    u32 n=0;
    if(b[0]) __builtin_memcpy(&n,b+1,4);
    *out++=n;
    *out++=b[0];
}
#define text(font,msg,...) emit(msg)
""" + prep + """
extern "C" void entry(Item *p,u32 n,u32 *q,int frames){
    items.p=p;items.n=n;out=q;
""" + init + """
    while(frames--){
        asm volatile("" ::: "memory");
        if(!items.empty()){
""" + draw + """
        }
    }
}
"""
    return compile_test(tmp, code, "game_titles.S", cpp=True)


def main():
    rng = random.Random(3721)
    cases = [[],[6],[0],[6]*200,[1]*1024,[0]*200+[6]*64+[7]*1024]
    for n in range(1, 140):
        cases.append(sorted(rng.choices(range(10), k=n)))
    with tempfile.TemporaryDirectory() as tmp:
        state = build(Path(tmp))
        for systems in cases:
            data = b"".join(struct.pack(">7xB60x", s) for s in systems)
            frames = 60 if len(systems)==1024 else 3
            args = (SRC,len(systems),DST,frames)
            ref, old = run(state,"portable",args,data,frames*8,DST,frames==60)
            new, count = run(state,"native",args,data,frames*8,DST,frames==60)
            assert ref == new, (systems,ref,new)
            if frames==60:
                assert count < old
                print(f"1024 titles, refresh + 60 label reads (format stubbed): {old} -> {count}")
    print(f"PASS {len(cases)} sorted home libraries")


if __name__ == "__main__":
    main()
