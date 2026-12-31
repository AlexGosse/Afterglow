"""Differential WiiFlow favorite resolution and last-played selection."""
from pathlib import Path
import random
import struct
import tempfile

from quick_input import ROOT, SRC, compile_test, run
from check import DST


def build(tmp):
    patch="\n".join(line[1:] for line in (ROOT/"menu/afterglow-menu.patch").read_text().splitlines())
    a=patch.index("#ifdef AG_GAME_TITLES_PPC")
    fits=patch[a:patch.index("static bool readFavorite(",a)]
    a=patch.index("static void matchFavorite(")
    match=patch[a:patch.index("static void setFavorite(",a)]
    a=patch.index("#ifdef AG_GAME_TITLES_PPC",patch.index("void itemsReady(const char *path)\n{"))
    restore=patch[a:patch.index("if(alive)",a)]
    fav=next(s for s in patch.splitlines() if s.startswith("struct Fav {"))
    code="""
#ifndef AFTERGLOW_PORTABLE
#define AG_GAME_TITLES_PPC
#endif
typedef unsigned char u8;
typedef unsigned int u32;
enum {TYPE_GC_GAME=3,TYPE_WII_GAME=1};
struct __attribute__((packed)) dir_discHdr {char id[7],path[256]; u8 type;};
struct Item {dir_discHdr hdr;u8 sys;char title[64];};
static struct {
    const Item *p; u32 n;
    const Item *data() const{return p;}
    u32 size() const{return n;}
    bool empty() const{return n==0;}
    const Item &operator[](u32 i) const{return p[i];}
} items;
static int lower(u8 c){return c>='A' && c<='Z'?c+32:c;}
static __attribute__((noinline)) int strcasecmp(const char *a,const char *b){
    while(*a && lower(*a)==lower(*b)){a++;b++;}
    return lower(*a)-lower(*b);
}
static int strcmp(const char *a,const char *b){
    while(*a && *a==*b){a++;b++;}
    return *a-*b;
}
static int memcmp(const char *a,const char *b,u32 n){
    for(u32 i=0;i<n;i++) if(a[i]!=b[i])return 1;
    return 0;
}
static void strlcpy(char *d,const char *s,u32 n){
    while(--n && *s) *d++=*s++;
    *d=0;
}
""" + fav + """
struct Query {Fav f;char path[256],requested[256];int selected;};
struct Result {Fav f;int dirty,selected;};
static Fav *target;
#define fav (*target)
static bool favDirty;
""" + fits + match + """
extern "C" void entry(const Item *list,u32 n,const Query *q,Result *out,int count){
    items.p=list; items.n=n;
    for(;count>0;--count,++q,++out){
        target=&out->f;
        for(u32 j=0;j<sizeof(Fav);j++) ((u8*)target)[j]=((const u8*)&q->f)[j];
        favDirty=false;
        matchFavorite();
        const char *path=q->path,*selectIt=q->requested;
        int sel=q->selected;
        """ + restore + """
        out->dirty=favDirty;
        out->selected=sel;
    }
}
"""
    return compile_test(tmp,code,"game_titles.S",cpp=True)


def main():
    rng=random.Random(519)
    with tempfile.TemporaryDirectory() as folder:
        state=build(Path(folder))
        def test(items,queries,measure=False):
            data=b"".join(struct.pack(">7s256sBB64s",*row) for row in items)
            args=(SRC,len(items),SRC+len(data)+(-len(data)%4),DST,len(queries))
            data+=bytes(-len(data)%4)
            for system,title,path,gameid,last,requested in queries:
                data+=struct.pack(">256s64s8s64s768sB3xi256s256si",path,title,gameid,b"cover",b"start",
                                  system,-1,last,requested,len(items)//2)
            a,old=run(state,"portable",args,data,1176*len(queries),DST,measure)
            b,new=run(state,"native",args,data,1176*len(queries),DST,measure)
            if a!=b:
                i=next(i for i in range(len(a)) if a[i]!=b[i])
                raise AssertionError((len(items),i%1176,queries[i//1176],a[i:i+8],b[i:i+8]))
            if measure:
                print("Favorite and last-selection lookup with test libc",old,new)
                assert new<old
            return len(queries)

        path=b"usb:/wbfs/RSBE01.wbfs"
        same=[(b"RSBE01",path,1,1,t) for t in (b"Brawl",b"Project M",b"Project M")]
        queries=[(1,t,p,b"RSBE01",last,req) for t in (b"Brawl",b"Project M",b"Moved")
                 for p in (path,path.upper(),b"missing",b"") for last in (b"",path,path.upper())
                 for req in (b"",path.upper(),b"missing")]
        cases=test(same,queries)+test([],queries)
        for n in (1,3,50,200,1100):
            items=sorted([(f"ID{i%55:04}".encode(),f"sd:/folder/game{i%70}".encode(),rng.choice([1,3,8]),
                           rng.randrange(7),f"Title{i}".encode()) for i in range(n)],key=lambda row:(row[3],row[4]))
            batch=[]
            for i in range(12 if n>200 else 96):
                ident,p,kind,sys,title=rng.choice(items)
                batch.append((rng.choice([sys,sys,7]),rng.choice([title,b"Other"]),rng.choice([p,p.upper(),b"",b"?"]),
                              rng.choice([ident,b""]),rng.choice([items[0][1],p,p.upper(),b""]),
                              rng.choice([b"",p.upper(),b"?",items[-1][1]])))
            cases+=test(items,batch,n==1100)
        print("PASS",cases,"favorites and restored selections including shared paths")


if __name__=="__main__":
    main()
