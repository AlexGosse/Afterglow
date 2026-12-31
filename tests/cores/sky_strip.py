"""Compare cached sky strip commands, blend changes and all GX FIFO bytes."""
from pathlib import Path
import random
import struct
import tempfile

from unicorn import UC_HOOK_MEM_WRITE
from unicorn.ppc_const import UC_PPC_REG_MSR
from quick_input import ROOT, SRC, compile_test, run
from check import DST

PIPE = 0x480000
GX_MOCK = """
#define HW_RVL
#define SKY_MOST 100
#define false 0
#define NULL ((void *)0)
typedef _Bool bool;
typedef unsigned int u32;
typedef unsigned char u8;
typedef union { volatile float f; volatile u32 word; volatile u8 byte; } Pipe;
#define wgPipe ((Pipe*)0x480000)
#define GX_SetBlendMode(a,b,c,d) (wgPipe->byte = (c))
#define GX_BL_ONE 1
#define GX_BL_INVSRCALPHA 5
#define GX_Begin(a,b,n) (wgPipe->word = 0x98000000u | (n))
#define GX_End() ((void)0)
static inline void GX_Position3f32(float x,float y,float z) {
    // Force distinct FIFO stores even when the host compiler coalesces floats.
    wgPipe->f=x;
    __asm__ volatile("" ::: "memory");
    wgPipe->f=y;
    __asm__ volatile("" ::: "memory");
    wgPipe->f=z;
}
static inline void GX_Color4u8(u8 r,u8 g,u8 b,u8 a) {
    wgPipe->byte=r; wgPipe->byte=g; wgPipe->byte=b; wgPipe->byte=a;
}
"""


def build(tmp):
    patch = "\n".join(line[1:] for line in (ROOT/"nintendont/start-menu.patch").read_text().splitlines())
    corner = patch[patch.index("typedef struct { float x, y; unsigned char r, g, b, a; } SkyCorner;"):].splitlines()[0]
    start = patch.rindex("#if defined(__powerpc__)", 0, patch.index("#define AG_SKY_PPC"))
    strips = patch[start:patch.index("void Draw_Clip(", start)]
    first = patch.index("for (i = 0; i < keptStrips; i++)", start)
    loop = patch[first:patch.index("setSpread(false);",first)]
    c = GX_MOCK + corner + "\n" + strips + """
typedef struct { short n; bool add; } Desc;
void entry(Desc *keptStrip, int keptStrips, u32 light) {
    void (*sky_out)(const SkyCorner *, int, bool);
    const SkyCorner *c=(const SkyCorner *)(keptStrip+keptStrips);
    SkyCorner strip[SKY_MOST];
    int i,k;
""" + loop + """
    sky_out(NULL,0,0);
}
"""
    state=compile_test(tmp,c,"sky_strip.S")
    cpu=state[0]
    cpu.reg_write(UC_PPC_REG_MSR,cpu.reg_read(UC_PPC_REG_MSR)|0x2000)
    return state


def main():
    rng=random.Random(472)
    with tempfile.TemporaryDirectory() as folder:
        state=build(Path(folder))
        stream=bytearray()
        def record(cpu,access,addr,size,value,user):
            stream.extend((value & ((1<<(8*size))-1)).to_bytes(size,"big"))
        state[0].hook_add(UC_HOOK_MEM_WRITE,record,begin=PIPE,end=PIPE+3)

        def compare(desc,light,measure=False):
            data=b"".join(struct.pack(">h?x",n,add) for n,add in desc)
            expected=bytearray()
            adding=False
            for n,add in desc:
                if add!=adding:
                    expected.append(1 if add else 5)
                adding=add
                if n:
                    expected.extend(struct.pack(">I",0x98000000|n))
                for _ in range(n):
                    xy=struct.pack(">ff",rng.uniform(-80,720),rng.uniform(-100,580))
                    rgba=rng.randbytes(4)
                    data+=xy+rgba
                    expected.extend(xy+bytes(4)+bytes(((x*light)>>8)&255 for x in rgba[:3])+rgba[3:])
            if adding:
                expected.append(5)
            counts=[]
            for name in ("portable","native"):
                stream.clear()
                _,count=run(state,name,(SRC,len(desc),light),data,4,DST,measure)
                assert stream==expected,(name,light,stream[:32],expected[:32])
                counts.append(count)
            if measure:
                print("Sky",sum(n for n,_ in desc),"corners, light",light,"C/PPC",*counts)
                assert counts[1]<counts[0]

        for light in [*range(257),257,511,65535,0xffffffff]:
            compare([(0,True),(1,True),(7,False),(3,True),(0,False)],light)
        for light in (0,168,255,256,257):
            compare([(100,i%3==0) for i in range(24)],light,True)
        compare([(i%11, bool(i%2)) for i in range(160)],256)
        print("PASS 267 sky draws with simulated GX FIFO and blend changes")


if __name__=="__main__":
    main()
