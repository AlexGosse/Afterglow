"""Compare the two aspect ratios and both kinds of pipe strips byte for byte."""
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
    patch = "\n".join(line[1:] for line in (ROOT/"nintendont/start-menu.patch").read_text().splitlines())
    header = (ROOT/"pages/pipes.h").read_text()
    defs = header[header.index("#define PIPES_SIDES"):header.index("typedef struct\n")]
    start = patch.index("static float narrowed(")
    narrow = patch[start:patch.index("static float screenX(",start)]
    start = patch.index("static void drawPipes(")
    local = patch[patch.index("const PipeCorner *c;",start):patch.index("Mtx m;",start)]
    loop = patch[patch.index("for (i = 0; i < pipes.keptCount",start):patch.index("GX_SetZMode(GX_FALSE",start)]
    aspect = patch[patch.index("#define NARROW"):].splitlines()[0]
    c = GX_MOCK + defs + aspect + """
#ifndef AFTERGLOW_PORTABLE
#define AG_SKY_PPC
#endif
static bool wideTV;
""" + narrow + """
typedef struct {
    const PipeCorner (*kept)[PIPES_CORNERS], (*growing)[PIPES_CORNERS];
    int keptCount, growingCount;
} Strips;
void entry(const PipeCorner (*data)[PIPES_CORNERS], int n, int live, int wide) {
    Strips pipes={data,data+n,n,live};
    wideTV=wide;
""" + local + loop + "\n}\n"
    state=compile_test(tmp,c,"pipe_emit.S")
    cpu=state[0]
    cpu.reg_write(UC_PPC_REG_MSR,cpu.reg_read(UC_PPC_REG_MSR)|0x2000)
    return state


def main():
    rng=random.Random(990)
    with tempfile.TemporaryDirectory() as folder:
        state=build(Path(folder))
        stream=bytearray()
        def record(cpu,access,addr,size,value,user):
            stream.extend((value & ((1<<(8*size))-1)).to_bytes(size,"big"))
        state[0].hook_add(UC_HOOK_MEM_WRITE,record,begin=PIPE,end=PIPE+3)
        for wide in (0,1):
            for n,live in [(0,1),(1,0),(13,3),(0,12),(15,1)]:
                data=b"".join(struct.pack(">fffI",rng.uniform(-100,760),rng.uniform(-80,560),
                                          rng.random(),rng.getrandbits(32)) for _ in range(26*(n+live)))
                results=[]
                for name in ("portable","native"):
                    stream.clear()
                    _,count=run(state,name,(SRC,n,live,wide),data,4,DST,True)
                    results.append((bytes(stream),count))
                (ref,before),(asm,after)=results
                assert len(ref)==420*(n+live)
                if ref!=asm:
                    i=next((i for i,(x,y) in enumerate(zip(ref,asm)) if x!=y),min(len(ref),len(asm)))
                    raise AssertionError((wide,n,live,i,ref[:36],asm[:36]))
                if n==13:
                    print("Pipes widescreen",wide,"C/PPC",before,after)
                    assert after<before
    print("PASS 92 pipe strips, 2392 positions and packed colors")


if __name__=="__main__":
    main()
