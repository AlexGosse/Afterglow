"""Compare metadata parsing and full-buffer handling in the two launchers."""
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from quick_input import ROOT, SRC, compile_test, run
from check import DST


def build(tmp):
    patch = "\n".join(line[1:] for line in (ROOT/"nintendont/start-menu.patch").read_text().splitlines())
    start = patch.rindex("#if defined(__powerpc__)",0,patch.index("extern u32 ag_meta_args("))
    c = """
typedef unsigned int u32;
#define HW_RVL
#define NULL ((void *)0)
static u32 strlen(const char *s) { const char *p=s; while (*p) ++p; return p-s; }
static int strncmp(const char *a,const char *b,u32 n) {
    while(n--) { if(*a!=*b) return 1; if(!*a) break; a++; b++; }
    return 0;
}
static const char *strstr(const char *s,const char *needle) {
    u32 n=strlen(needle);
    while (*s) { if (!strncmp(s,needle,n)) return s; s++; }
    return NULL;
}
""" + patch[start:patch.index("u32 Launch_MetaArgs(",start)] + """
void entry(const char *s, char *out, u32 capacity) {
    *(u32*)out=ag_meta_args(s,out+4,capacity);
}
"""
    return compile_test(tmp,c,"meta_args.S")


def main():
    with TemporaryDirectory() as tmp:
        state=build(Path(tmp))
        def compare(text,capacity,measure=False):
            data=text+b"\0"
            args=(SRC,DST,capacity)
            ref,a=run(state,"portable",args,data,4+capacity,DST,measure)
            result,b=run(state,"native",args,data,4+capacity,DST,measure)
            assert result==ref,(text,capacity,ref,result)
            if measure:
                print("Metadata arguments, test libc C/PPC",a,b)
            return int.from_bytes(ref[:4],"big"),ref[4:]

        empty=b"<arg></arg>"
        pair=b"<arg>ab</arg>"+empty
        assert compare(pair,3)==(0,b"ab\0")
        assert compare(pair,4)==(4,b"ab\0\0")
        assert compare(empty,0)==(0,b"")
        assert compare(b"<arg>&amp;&lt;&gt;&quot;&apos;</arg>",6)==(6,b"&<>\"'\0")
        assert compare(b"<arg>x</arg><arg>missing",3)==(2,b"x\0Z")
        rng=Random(437)
        tokens=[b"&lt;",b"&amp;",b"&apos;",b"&quot;",b"&gt;",b"&",b"&a",b"&quo",b"X",
                b"<arg>",b"</arg>",b"<arg></arg>",b"\xc3\xa9",b"</ar",b"\n",b" "]
        for _ in range(180):
            compare(b"".join(rng.choices(tokens,k=32)),rng.randrange(48))
        compare(b"x"*4095,16)
        compare(b"<app><arguments><arg>--folder=sd:/games</arg><arg>A &amp; B</arg></arguments></app>",128,True)
        print("PASS 187 argument lists including capacity guards and malformed tags")


if __name__=="__main__":
    main()
