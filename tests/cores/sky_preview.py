"""Compare sky preview dimming, repeated draws and GX blend state."""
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
    corner = patch[patch.index("typedef struct { float x, y; unsigned char r, g, b, a; } SkyCorner;"):].splitlines()[0]
    start = patch.rindex("#if defined(__powerpc__)", 0, patch.index("#define AG_SKY_PPC"))
    strips = patch[start:patch.index("void Draw_Clip(", start)]
    first = patch.index("#ifdef AG_SKY_PPC\nstatic u8 previewMap",start)
    preview = patch[first:patch.index("void Draw_SkyIn(",first)]
    c = GX_MOCK + corner + "\n" + strips + """
static float skyFrom;
static struct {float time;} calm;
static const SkyCorner *corners;
static int groups;
static void Sky_Draw(float time,int mode,void (*emit)(const SkyCorner *,int,bool)) {
    for(int i=0;i<groups;i++){
        emit(corners+64*i,64,i%3==0);
        emit(NULL,0,i%2);
    }
}
""" + preview + """
void entry(const float *src,int count) {
    corners=(const SkyCorner *)(src+1);
    groups=count;
    previewSky(*src);
    drawStrip(NULL,0,false);
}
"""
    state=compile_test(tmp,c,"sky_strip.S")
    cpu=state[0]
    cpu.reg_write(UC_PPC_REG_MSR,cpu.reg_read(UC_PPC_REG_MSR)|0x2000)
    return state


def main():
    rng=random.Random(725)
    with tempfile.TemporaryDirectory() as folder:
        state=build(Path(folder))
        stream=bytearray()
        def record(cpu,access,addr,size,value,user):
            stream.extend((value & ((1<<(8*size))-1)).to_bytes(size,"big"))
        state[0].hook_add(UC_HOOK_MEM_WRITE,record,begin=PIPE,end=PIPE+3)
        corners=b"".join(struct.pack(">ff4B",rng.uniform(-40,680),rng.uniform(-50,550),
                                     i%256,255-i%256,(17*i)%256,rng.randrange(256)) for i in range(1024))
        for i,light in enumerate([1,.55,.55,1,.55,0,.5,.66,.99999994,1/255,1/3]+[rng.random() for _ in range(18)]):
            n=16 if i<5 else 4
            data=struct.pack(">f",light)+corners[:64*n*12]
            results=[]
            for name in ("portable","native"):
                stream.clear()
                _,count=run(state,name,(SRC,n),data,4,DST,i<5)
                results.append((bytes(stream),count))
            (ref,before),(asm,after)=results
            assert len(ref)>=n*(4+64*16)
            if ref!=asm:
                pos=next((k for k,(x,y) in enumerate(zip(ref,asm)) if x!=y),min(len(ref),len(asm)))
                raise AssertionError((light,pos,ref[pos:pos+16],asm[pos:pos+16]))
            if i<5:
                print("Preview",i,"light",light,"C/PPC",before,after)
                assert after<before
        print("PASS 29 previews with all 256 intensities, repeated and alternating brightness")


if __name__=="__main__":
    main()
