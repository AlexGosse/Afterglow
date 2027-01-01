"""Replay settings changes against the real option table and both INI paths."""
from pathlib import Path
import random
import tempfile

from gameopts import build
from quick_input import SRC, compile_test, run
from check import DST


def main():
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        c = build(tmp, access=True) + """
#ifdef AG_OPTION_PPC
extern int ag_option_find(const char *, int, const OptionAccess *);
#define find(id, o) ag_option_find(id, o, &accessors)
#endif
void entry(char *data, int count, unsigned char *out) {
    text[ALL] = data;
    text[ONE] = data + strlen(data)+1;
    unsigned char *row = (unsigned char *)text[ONE]+strlen(text[ONE])+1;
    changes=0; failed=dirty=0; changedAt=0;
    for (int i=0;i<sizeof(change);i++) ((unsigned char *)change)[i]=0x5a;
    for (;count--;row+=16) {
        const char *id=row[0] ? (char *)row+5 : NULL;
        state=row[1];
        int o=row[2];
        if (row[3]) Options_Set(id,o,row[4]);
        *out++=Options_Get(id,o);
        *out++=changes;
        *out++=failed;
        *out++=dirty;
        *out++=changedAt;
        *out++=find(id,o);
        dirty=failed=0;
    }
    for (int i=0;i<sizeof(change);i++) out[i]=((unsigned char *)change)[i];
}
"""
        state = compile_test(tmp,c,("ini_scan.S","option_access.S"))
        files = (b"[GAMECUBE]\nwidescreen=YES\nemu_memcard=0\nvideo_mode=5\n"
                 b"[WII]\naspect_ratio=1\n[GENERAL]\ndeflicker_wii=2\ngame_language=1\0"
                 b"[GALE01]\nwidescreen=off\nlanguage=3\nnative_ctl=no\naspect_ratio=wii\n"
                 b"[GZLE01]\nlanguage=unknown\nvideo_mode=6\n\0")

        def compare(rows, measure=False):
            data = files + b"".join(bytes([name is not None, status, option, edit, val]) +
                                    (name or b"").ljust(11,b"\0") for name,status,option,edit,val in rows)
            args = (SRC, len(rows), DST)
            size = len(rows)*6+2400
            ref,before = run(state,"portable",args,data,size,DST,measure)
            asm,after = run(state,"native",args,data,size,DST,measure)
            if ref != asm:
                i=next(i for i in range(size) if ref[i]!=asm[i])
                raise AssertionError((i,rows[min(len(rows)-1,i//6)],ref[i:i+12],asm[i:i+12]))
            if measure:
                print("Settings replay including state snapshots, C/PPC",before,after)
            return asm

        names = [None,b"GALE01",b"GZLE01",b"ABCDEF"]
        reads = [(name,1,o,0,0) for name in names for o in range(10)]
        result = compare(reads,True)
        assert result[0]==1 and result[11*6]==0 and result[29*6]==255
        rng = random.Random(682)
        mixed = [(rng.choice(names+[b"",b"A",b"long-id"]),rng.choice([0,1,1,1,2]),
                  rng.randrange(10),rng.randrange(2),rng.randrange(3)) for _ in range(600)]
        compare(mixed)
        full = [(b"G%05d"%i,1,i%10,1,1) for i in range(201)]
        full += [(b"G00000",1,0,1,2),(b"G00199",1,9,1,2)]
        result = compare(full)
        assert result[1202]==1 and result[1206]==2 and result[1212]==2
        print("PASS",len(reads)+len(mixed)+len(full),"option events and pending records")


if __name__ == "__main__":
    main()
