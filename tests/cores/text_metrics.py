"""Test real menu glyph widths, counts, spaces and title clipping on PPC."""
from pathlib import Path
import random
import struct
import tempfile

from unicorn.ppc_const import UC_PPC_REG_MSR
from quick_input import ROOT, SRC, compile_test, run
from check import DST


def build(tmp):
    patch = "\n".join(line[1:] for line in (ROOT/"nintendont/start-menu.patch").read_text().splitlines())
    font=patch[patch.index("typedef struct { short x, y, w, adv; } Glyph;"):patch.index("#define TILES 6")]
    start=patch.index("static inline unsigned menuGlyph(")
    measure=patch[start:patch.index("static void beginQuads(",start)]
    start=patch.index("const char *Draw_Fit(",start)
    fit=patch[start:patch.index("/* one line in the middle",start)]
    c="""
#define HW_RVL
#define NULL ((void*)0)
static int strlen(const char *s) {const char *p=s;while(*p)p++;return p-s;}
static void snprintf(char *d,int n,const char *fmt,const char *s) {
    while (--n && *s) *d++=*s++;
    *d=0;
}
static void strcat(char *d,const char *s) {d+=strlen(d);while((*d++=*s++));}
""" + font + measure + "static " + fit + """
typedef struct {float width; int f; char s[128];} Input;
typedef struct {float w; int n; char title[96];} Result;
void entry(Input *p,int n,Result *out) {
    while(n--) {
        const char *s=p->s;
        const char *title=Draw_Fit(p->f,s,p->width);
        char *dest=out->title;
        while((*dest++=*title++));
#ifdef AG_TEXT_PPC
        out->w=ag_text_measure(glyphs[p->f],s,&out->n)/64.f;
#else
        out->w=textWidth(p->f,s);
        out->n=0;
        while(*s) out->n+=*s++!=' ';
#endif
        p++;out++;
    }
}
"""
    state=compile_test(tmp,c,"text_metrics.S")
    cpu=state[0]
    cpu.reg_write(UC_PPC_REG_MSR,cpu.reg_read(UC_PPC_REG_MSR)|0x2000)
    return state


def main():
    rng=random.Random(911)
    titles=[b"",b" ",b"  ",b"a",b"abc",b"   ABC   XYZ",b"x"*92,b"y"*127,
            b"a  b    c",b"  X  ",b" "*97,b"Game Settings",bytes(range(32,128)),b"\x01\x80\x81\xff",b"Caf\xc3\xa9"]
    widths=[-1,0,1,20,64,100,280,510,600,5000,1e9,float("nan")]
    cases=[(w,f,s) for w in widths for f in range(3) for s in titles]
    for _ in range(600):
        cases.append((rng.uniform(0,680),rng.randrange(3),bytes(rng.choices(list(range(32,128))+[32]*24,k=rng.randrange(128)))))
    with tempfile.TemporaryDirectory() as folder:
        state=build(Path(folder))
        def compare(rows,measure=False):
            data=b"".join(struct.pack(">fi128s",*row) for row in rows)
            args=(SRC,len(rows),DST)
            ref,before=run(state,"portable",args,data,len(rows)*104,DST,measure)
            asm,after=run(state,"native",args,data,len(rows)*104,DST,measure)
            if ref!=asm:
                i=next(i for i in range(len(ref)) if ref[i]!=asm[i])
                a=i//104*104
                raise AssertionError((rows[i//104],i%104,ref[a:a+32],asm[a:a+32]))
            if measure:
                print("Menu title width and fit, test libc C/PPC",before,after)
                assert after < before
        for i in range(0,len(cases),24):
            compare(cases[i:i+24])
        compare([(150,1,b"Game Settings")]*16,True)
        compare([(120,1,b"A very long game name with many words that cannot fit on the tile")]*16,True)
        print("PASS",len(cases),"menu title measurements and clipping")


if __name__=="__main__":
    main()
