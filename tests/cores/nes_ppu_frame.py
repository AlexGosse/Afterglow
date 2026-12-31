"""NES visible lines, from pattern reads through sprite composition and emphasis."""
import random
import tempfile
from pathlib import Path

from nes_engine import NES, SRC, COEF, DST, DELTA, build, invoke
from nes_tiles import source


def frame_source():
    ppu = (NES / "fceultra/ppu.cpp").read_text()
    copy = ppu[ppu.index("static void CopySprites(uint8 *target) {"):ppu.index("void FCEUPPU_SetVideoSystem")]
    finish = ppu.split("\t\tCopySprites(target);")[1].split("sphitx = 0x100;")[0]
    return source() + """
static int rendersprites=1;
#define ScreenON (PPU[1] & 8)
""" + copy + """
extern "C" void render(uint8 *dst, uint32 *trace, uint8 *data, uint8 *chr, int first, int mode) {
    static uint8 rows[256], line[264], names[4128];
    static uint32 state[5];
    SPRBUF=rows; sprlinebuf=line; SPRAM=chr+8192; PALRAM=names+4096;
    for(int i=0;i<8;i++) VPage[i]=chr;
    if(!first) {
        for(int i=0;i<4128;i++) names[i]=data[i];
        for(int i=0;i<5;i++) state[i]=0;
        PPU[2]=spork=numsprites=SpriteBlurp=sphitdata=0;
        sphitx=256;
    }
    maxsprites=mode==2 ? 64 : 8;
    PPU[0]=mode==2 ? 32 : 0;
    for(scanline=first;scanline<first+30;scanline++) {
        int y=scanline;
        PPU[1]=24 | ((y>>3)&4) | ((y<<2)&224) | ((y>>4)&1);
        uint8 *target=dst+y*256, *dtarget=target+240*256;
        if(mode==3 || mode==4 || mode==7) PALRAM[y&15]^=0x1f;
        bool repeat=mode==1 || mode==4;
        state[3]=((y>>3)<<5) | (repeat ? 0 : y&31);
        if(mode>=5) {
            // Mid-scanline writes force the renderer to flush short
            // spans, including a partial span after the final write.
            const int step=mode==5 ? 4 : mode==8 ? 2 : 8;
            uint8 *p=target;
            for(int x=0;x<34;x+=step) {
                int n=34-x<step ? 34-x : step;
                background(p,state,names,chr,x,n,(x+y)&7,y&7);
                p+=state[4];
            }
        } else {
            background(target,state,names,chr,0,34,repeat ? 0 : y&7,y&7);
        }
        CopySprites(target);
""" + finish + """
        sphitx=256;
        FetchSpriteData();
        RefreshSprites();
        for(int i=0;i<5;i++) trace[y*8+i]=state[i];
        trace[y*8+5]=sphitx; trace[y*8+6]=sphitdata;
        trace[y*8+7]=PPU[2]|(spork<<8)|(numsprites<<16)|(SpriteBlurp<<24);
    }
}
"""


def main():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        combined = path / "combined.S"
        combined.write_text('#include "video.S"\n#include "kernels.S"\n')
        engines = [build(path, portable, frame_source, "render", combined, "nes_background")
                   for portable in (True, False)]
        for engine in engines:
            invoke(engine, "init", [], {}, False)
        rng = random.Random(39453)
        for mode, scene in enumerate(("scroll", "repeat", "sprites", "palette", "repeat+palette",
                                     "span4", "span8", "span8+palette", "span2")):
            names = bytes(4096) if mode in (1, 4) else rng.randbytes(4096)
            palette = bytes(rng.randrange(64) | (64 if i < 16 and i % 4 == 0 else 0)
                            for i in range(32))
            chr_data = rng.randbytes(8192 + 256)
            buffers = [{SRC: names + palette, COEF: chr_data, DST: bytes(240*512), DELTA: bytes(240*32)}
                       for _ in engines]
            totals = [0, 0]
            for first in range(0, 240, 30):
                for i, engine in enumerate(engines):
                    result, count = invoke(engine, "render", [DST, DELTA, SRC, COEF, first, mode], buffers[i], True)
                    buffers[i].update(result)
                    totals[i] += count
                for address in (DST, DELTA):
                    assert buffers[0][address] == buffers[1][address], (scene, first, address)
            print(scene, *totals)


if __name__ == "__main__":
    main()
