"""Exercise GameCube launch overrides and video fallback against the original code."""
from pathlib import Path
import random
import tempfile

from gameopts import build
from quick_input import ROOT, SRC, compile_test, run
from check import DST


def compile_options(tmp):
    patch = "\n".join(line[1:] for line in (ROOT / "nintendont/start-menu.patch").read_text().splitlines())
    start = patch.index("++ b/loader/source/gameopts.c")
    bits = patch[patch.index("#define GC_CARD_FILE", start):patch.index("#define VALUES", start)]
    enums = patch[patch.index("enum { OPT_GC_WIDE"):patch.index("#define OPT_GC\t")]
    first = patch.index("#ifdef AG_OPTION_PPC", patch.index("for the start of a GameCube game",start))
    gc = patch[first:patch.index("\niff --git ",first)]
    c = "int strcmp(const char *, const char *);\n" + enums + build(tmp, access=True).replace("static int strcmp(", "static int testcmp(")
    c += bits + """
typedef unsigned char u8;
static void readFiles(void) {}
static int rgb, calls;
int CONF_GetEuRGB60(void);
long strtol(const char *, char **, int);
int strcasecmp(const char *, const char *);
int strcmp(const char *, const char *);
#ifndef AFTERGLOW_PORTABLE
int CONF_GetEuRGB60(void) {calls++;return rgb;}
int strcmp(const char *a,const char *b) {return testcmp(a,b);}
int strcasecmp(const char *a,const char *b) {
    while (*a && fold(*a)==fold(*b)) {a++;b++;}
    return fold(*a)-fold(*b);
}
long strtol(const char *s,char **end,int base) {
    int negative=(*s=='-'), v=0;
    if (negative || *s=='+') ++s;
    while (*s>='0' && *s<='9') v=v*10+*s++-'0';
    return negative ? -v : v;
}
#else
static int mockrgb(void) {calls++;return rgb;}
#define CONF_GetEuRGB60 mockrgb
static void printspan(char *d,u32 size,int n,const char *s) {
    while (--size && n-- && *s) *d++=*s++;
    *d=0;
}
#define literal(d,size,fmt,s) printspan(d,size,23,s)
#define span(d,size,fmt,n,s) printspan(d,size,n,s)
#define SELECT(a,b,c,d,e,f,...) f
#define snprintf(...) SELECT(__VA_ARGS__,span,literal)(__VA_ARGS__)
#endif
""" + gc.replace("void Options_GameCube(", "static void Options_GameCube(") + """
void entry(u8 *data,int count,u8 *out) {
    while(count--) {
        state=data[0]; rgb=(signed char)data[1]; calls=0; changes=0;
        char *id=(char*)data+4;
        if (data[3]) {
            Options_Set(id,0,2);
            Options_Set(NULL,2,1);
            Options_Set(id,3,1);
            Options_Set(id,1,2);
        }
        text[ALL]=(char *)data+19;
        text[ONE]=text[ALL]+strlen(text[ALL])+1;
        int offset=data[3]&3;
        u8 *c=out+offset;
        for(int i=0;i<8;i++) c[8+i]=data[11+i];
        Options_GameCube(id,data[2],c);
        out[551]=calls;
        out+=552;
        data=(u8 *)text[ONE]+strlen(text[ONE])+1;
    }
}
"""
    return compile_test(tmp,c,("gc_options.S","option_access.S","ini_scan.S"))


def main():
    rng=random.Random(8847)
    keys=["widescreen","native_ctl","cc_rumble","video_mode","nin_width","emu_memcard"]
    flags=["yes","YeS","true","Y","1","false","n","0","NO","off","OFF","default",""]
    numbers=["0","1","2","3","4","5","6","127","121","-1","junk","+3"," "*3+"1",""]
    def settings(name, values):
        return ("["+name+"]\n"+"".join(k+"="+v+"\r\n" for k,v in zip(keys,values))).encode()+b"\0"
    cases=[]
    for i in range(768):
        ident="GAL"+rng.choice("EPJX")+"01"
        header=bytes([rng.choice([0,1,1,1,1,2]),rng.choice([0,1,255]),i%2,rng.choice([0,0,0,1,2,3])])
        def values():
            return rng.choices(flags,k=3)+rng.choices(numbers,k=3)
        cases.append(header+ident.encode()+b"\0"+rng.randbytes(8)+settings("GAMECUBE",values())+settings(ident,values()))
    with tempfile.TemporaryDirectory() as folder:
        state=compile_options(Path(folder))
        def compare(batch,measure=False):
            args=(SRC,len(batch),DST)
            data=b"".join(batch)
            ref,before=run(state,"portable",args,data,552*len(batch),DST,measure)
            asm,after=run(state,"native",args,data,552*len(batch),DST,measure)
            if ref!=asm:
                i=next(i for i in range(len(ref)) if ref[i]!=asm[i])
                raise AssertionError((batch[i//552],i%552,ref[i:i+8],asm[i:i+8]))
            if measure:
                print("GameCube settings with 100 games, including test input traversal C/PPC",before,after)
            return asm
        for at in range(0,len(cases),24):
            compare(cases[at:at+24])
        prefix=b"".join(b"[G%05d]\nvideo_mode=1\n"%i for i in range(99))
        for cable in (0,1):
            data=bytes([1,0,cable,0])+b"GALE01\0"+bytes(8)+settings("GAMECUBE",["yes"]*3+["5","120","1"])
            result=compare([data+prefix+b"[GALE01]\nvideo_mode=6\n\0"],bool(cable))
            assert bool(result[11]&64)==bool(cable)
            assert bool(result[15]&16)==bool(cable)
        print("PASS",len(cases)+2,"GameCube launch configurations")


if __name__=="__main__":
    main()
