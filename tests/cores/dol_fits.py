"""Compare both DOL validation paths on boundary and malformed headers."""
from pathlib import Path
from random import Random
from struct import pack
from tempfile import TemporaryDirectory

from quick_input import ROOT, SRC, compile_test, run
from check import DST


def main():
    patch = "\n".join(line[1:] for line in (ROOT/"nintendont/start-menu.patch").read_text().splitlines())
    start = patch.rindex("#if defined(__powerpc__)", 0, patch.index("extern bool ag_dol_fits"))
    c = """
typedef unsigned int u32;
typedef unsigned char u8;
typedef _Bool bool;
#define true 1
#define false 0
#define HW_RVL
""" + patch[start:patch.index("bool Launch_Load(",start)] + """
void entry(const u32 *records, u32 count, u8 *out) {
    for (; count; count--, records+=65)
        *out++ = dolFits((const u8 *)(records+1), records[0]);
}
"""
    rng = Random(244)
    lo, hi = 0x80003000, 0x81800000
    def header(size=0x500000, entry=lo, index=0, pos=256, addr=lo, length=32):
        fields = [0]*64
        fields[56] = entry
        fields[index],fields[index+18],fields[index+36] = pos,addr,length
        return pack(">65I",size,*fields)

    cases = [header(size=s,entry=e) for s in (0,255,256,257,288,0xffffffff)
             for e in (0,lo-1,lo,hi-1,hi,0xffffffff)]
    for i in range(18):
        for addr in (0,lo-1,lo,hi-32,hi-1,hi,0xffffffff):
            for pos in (0,256,0x500000-32,0x500000,0xffffffff):
                for length in (0,1,32,33,0xffffffff):
                    cases.append(header(index=i,addr=addr,pos=pos,length=length))
    for _ in range(1024):
        cases.append(header(index=rng.randrange(18),pos=rng.randrange(0x600000),
                            addr=rng.randrange(lo-0x1000,hi+0x1000),length=rng.randrange(0x400000)))
    with TemporaryDirectory() as tmp:
        state=compile_test(Path(tmp),c,"dol_fits.S")
        def compare(rows,measure=False):
            args = (SRC,len(rows),DST)
            data=b"".join(rows)
            ref,a=run(state,"portable",args,data,len(rows),DST,measure)
            asm,b=run(state,"native",args,data,len(rows),DST,measure)
            assert ref==asm
            if measure:
                assert all(asm)
                print("DOL headers C/PPC",a,b)
                assert b <= a
        for i in range(0,len(cases),256):
            compare(cases[i:i+256])
        compare([header(index=i) for i in range(18)],True)
        full = pack(">65I",0x500000,*([256]*18+[lo]*18+[32]*18+[0,0,lo]+[0]*7))
        compare([full]*18,True)
    print("PASS",len(cases),"DOL section and entry checks")


if __name__=="__main__":
    main()
