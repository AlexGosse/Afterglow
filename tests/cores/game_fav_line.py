"""WiiFlow favorite records, truncation and UTF-8 conversion on PowerPC."""
from pathlib import Path
import random
import tempfile

from quick_input import ROOT, SRC, compile_test, run
from check import DST


def build(tmp):
    patch="\n".join(line[1:] for line in (ROOT/"menu/afterglow-menu.patch").read_text().splitlines())
    a=patch.rindex("#ifdef AG_GAME_TITLES_PPC",0,patch.index("static bool readFavorite("))
    parser=patch[a:patch.index("static void loadFavorite(",a)]
    a=patch.index("static void writtenTitle(")
    writer=patch[a:patch.index("\n}",a)+2]
    fav=next(s for s in patch.splitlines() if s.startswith("struct Fav {"))
    systems=next(s for s in patch.splitlines() if s.startswith("static const char *favSys["))
    code="""
#ifndef AFTERGLOW_PORTABLE
#define AG_GAME_TITLES_PPC
#endif
#define NULL nullptr
typedef unsigned char u8;
enum {SYS_COUNT=7};
struct FILE {const char *p;};
static int strcmp(const char *a,const char *b){
    while(*a && *a==*b){a++;b++;}
    return *a-*b;
}
static int strlen(const char *s){const char *p=s;while(*p)p++;return p-s;}
static int strcspn(const char *s,const char *stop){
    int i=0;
    while(s[i] && s[i]!=stop[0] && s[i]!=stop[1]) ++i;
    return i;
}
static void memset(void *d,int v,int n){u8 *p=(u8*)d;while(n--)*p++=v;}
static void strlcpy(char *d,const char *s,int n){
    while(--n && *s) *d++=*s++;
    *d=0;
}
static void strcpy(char *d,const char *s){while((*d++=*s++));}
static char *fgets(char *d,int n,FILE *f){
    if(!*f->p)return NULL;
    char *q=d;
    while(--n && *f->p){if((*q++=*f->p++)==10)break;}
    *q=0;
    return d;
}
""" + fav + systems + """
struct Result {Fav f; int ok; char encoded[128];};
static Fav *target;
#define fav (*target)
""" + parser + writer + """
extern "C" void entry(const char *p,int n,Result *out){
    while(n--){
        FILE stream={p};
        target=&out->f;
        out->ok=readFavorite(&stream);
        if(out->ok) writtenTitle(out->f.title,out->encoded);
        ++out;p+=2048;
    }
}
"""
    return compile_test(tmp,code,"game_fav_line.S",cpp=True)


def main():
    rng=random.Random(502)
    with tempfile.TemporaryDirectory() as folder:
        state=build(Path(folder))

        def compare(records,measure=False):
            assert max(map(len,records))<2048
            data=b"".join(s.ljust(2048,b"\0") for s in records)
            args=(SRC,len(records),DST)
            a,old=run(state,"portable",args,data,1300*len(records),DST,measure)
            b,new=run(state,"native",args,data,1300*len(records),DST,measure)
            if a!=b:
                i=next(i for i in range(len(a)) if a[i]!=b[i])
                raise AssertionError((i%1300,records[i//1300][:128],a[i:i+8],b[i:i+8]))
            if measure:
                print("Favorite file with mock I/O and libc",old,new)
                assert new<old

        normal=b"WII\tRSBE01\tProject M\tusb:/wbfs/Brawl.wbfs\tcover\tstart\t-a\t-b\r\n"
        records=[b"",b"#",b"GC\t\t\t",b"GC\tid\tname\t\tcover",b"#first\n\nbad\n"+normal,
                 b"GC\t\t\tA",b"gc\t\t\tA",b"APP\tid\tname\tfile\tthumb\rignored"]
        for sys in (b"GC",b"WII",b"SNES",b"NES",b"N64",b"GBA",b"APP",b"unknown"):
            for size in (0,1,7,8,62,63,64,254,255,256,767,768,769,1100):
                records.append(b"\t".join((sys,b"12345678",b"A"*62+b"\xc3\xa9",b"P",b"thumb",b"T"*size)))
                records.append(b"\t".join((sys,b"ID",b"\xc3\xa9"*min(size,100),b"P"*min(size,300),b"t"*size)))
        for i in range(320):
            chunks=[rng.choice([b"WII",b"SNES",b"?",b"#"])]
            for _ in range(rng.randrange(9)):
                chunks.append(bytes(rng.choices([0x7f,0xc3,0xa9,0x41,0x20,0xff],k=rng.randrange(92))))
            records.append(b"\t".join(chunks)+rng.choice([b"",b"\r\n",b"\n"+normal]))
        for i in range(0,len(records),32):
            compare(records[i:i+32])
        compare([normal]*8,True)
        print("PASS",len(records),"favorite file streams and encoded labels")


if __name__=="__main__":
    main()
