"""Compare WiiFlow's packed title conversion and ordering with the C++ path."""
from pathlib import Path
import random
import struct
import tempfile

from quick_input import ROOT, SRC, compile_test, run
from check import DST


def build(tmp):
    patch="\n".join(line[1:] for line in (ROOT/"menu/afterglow-menu.patch").read_text().splitlines())
    b=patch.index("void addItem(const dir_discHdr &hdr, u8 sys)\n{")
    a=patch.rindex("#ifdef AG_GAME_TITLES_PPC",0,b)
    c=patch.index("#ifdef AG_GAME_TITLES_PPC",b)
    d=patch.index("items.push_back(t);",c)
    e=patch.index("#ifdef AG_GAME_TITLES_PPC",d)
    f=patch.index("void itemsReady(",e)
    source="""
#ifndef AFTERGLOW_PORTABLE
#define AG_GAME_TITLES_PPC
#endif
typedef unsigned char u8;
typedef unsigned int u32;
enum {TYPE_PLUGIN=7};
struct __attribute__((packed)) dir_discHdr {
    char id[7],path[256];
    wchar_t title[64];
    u8 type,sys;
};
struct Item {u8 sys; char title[64];};
static int lower(u8 x){return x>='A' && x<='Z'?x+32:x;}
static int strcasecmp(const char *a,const char *b){
    while(*a && lower(*a)==lower(*b)){a++;b++;}
    return lower(*a)-lower(*b);
}
""" + patch[a:b] + """
static void decode(Item &t,const dir_discHdr &hdr){
    t.sys=hdr.sys;
""" + patch[c:d] + """
}
""" + patch[e:f] + """
extern "C" void entry(const dir_discHdr *p,int n,Item *out){
    for(int i=0;i<n;i++) decode(out[i],p[i]);
    u8 *q=(u8 *)(out+n);
    for(int i=0;i<n;i++){
        const Item &a=out[i],&b=out[(i+1)%n];
        *q++=sooner(a,b);
        *q++=sooner(b,a);
    }
}
"""
    return compile_test(tmp,source,"game_titles.S",cpp=True)


def main():
    rng=random.Random(8763)
    with tempfile.TemporaryDirectory() as folder:
        state=build(Path(folder))
        def compare(rows,measure=False):
            data=b"".join(bytes(263)+struct.pack(">64I2B",*(list(map(ord,s))+[0]*64)[:64],kind,sys)
                          for s,kind,sys in rows)
            args=(SRC,len(rows),DST)
            a,old=run(state,"portable",args,data,67*len(rows),DST,measure)
            b,new=run(state,"native",args,data,67*len(rows),DST,measure)
            if a!=b:
                k=next(i for i in range(len(a)) if a[i]!=b[i])
                j=k//65 if k<65*len(rows) else (k-65*len(rows))//2
                raise AssertionError((j,rows[j],k,a[k:k+8],b[k:k+8]))
            if measure:
                print("WiiFlow decode and adjacent title comparisons (test libc)",old,new)
                assert new<old

        samples=[""," "," (USA)","A (","a [","A","a","A B","a b","A b",
                 "Pok\u00e9mon \u00c9\u2019\u2013\u2014", "Z"*63,"Z"*64," "*61+" [!",
                 "\U00010041\U00010000hi","a\0b","Brawl","Project M","\u2603 [!]"]
        rows=[(s,k,1) for k in (0,7) for s in samples]
        rows.extend((chr(i)+" [USA]",7,1) for i in range(256))
        alphabet=list(range(1,135))+[0xc9,0xe9,0x2019,0x2013,0x2014,0x10000,0x12019,0x10ffff]*5
        for i in range(1800):
            s="".join(map(chr,rng.choices(alphabet,k=rng.randrange(65))))
            rows.append((s,7*(i%2),rng.randrange(7)))
        for i in range(0,len(rows),100):
            compare(rows[i:i+100])
        for plugin in (0,7):
            compare([(f"Game {i:03} - Season {i%3} (USA) [!]",plugin,2) for i in range(120)],True)
        print("PASS",len(rows)+240,"packed titles and bidirectional comparisons")


if __name__=="__main__":
    main()
