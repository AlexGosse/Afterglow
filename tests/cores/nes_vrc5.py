"""VRC5 backgrounds with 128/256 KiB character ROM and mirrored QT RAM."""
import random
import tempfile
from pathlib import Path

from nes_engine import NES, SRC, COEF, DST, DELTA, build, invoke, words
from nes_ppu_frame import frame_source


ROM = 0x310000


def source():
    ppu = (NES / "fceultra/ppu.cpp").read_text()
    loop = ppu.split("#define PPU_VRC5FETCH")[1].split("#undef PPU_VRC5FETCH")[0]
    harness = frame_source()
    extra = """
extern "C" void vrc5(uint8 *P, uint32 *state, uint8 *data, uint8 *chr,
                     int firsttile, int numtiles, uint32 XOffset, uint32 flags) {
    uint8 *start=P, *PALRAM=data+4096, *QTAINTRAM=chr+8448;
    uint8 *vnapage[4], *VPage[8], *CHRptr[]={(uint8*)0x310000};
    uint32 CHRsize[]={flags&4 ? 131072u : 262144u};
    uint8 qtaintramreg=flags&3;
    for(int i=0;i<4;i++) vnapage[i]=data+i*1024;
    for(int i=0;i<8;i++) VPage[i]=chr+((i^3)-i)*1024;
    uint32 pshift[]={state[0],state[1]}, atlatch=state[2], RefreshAddr=state[3], vofs=0;
    int X1, lasttile=firsttile+numtiles;
    const bool debug_loggingCD=false;
#define PPU_VRC5FETCH
""" + loop.replace('"pputile.inc"', '"fceultra/pputile.inc"') + """
#undef PPU_VRC5FETCH
    state[0]=pshift[0]; state[1]=pshift[1]; state[2]=atlatch;
    state[3]=RefreshAddr; state[4]=P-start;
}
"""
    before, after = harness.split('extern "C" void render')
    old = "background(target,state,names,chr,0,34,repeat ? 0 : y&7,y&7);"
    assert old in after
    after = after.replace("if(mode>=3)", "if(false)")
    after = after.replace(old, """state[3]=((y>>3)<<5)|(y&31)|((y&7)<<12)|(((y>>3)&3)<<10);
        vrc5(target,state,names,chr,0,34,y&7,((y>>4)&3)|(mode&4));""")
    return before + extra + 'extern "C" void render' + after


def main():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        combined = path / "combined.S"
        combined.write_text('#include "video.S"\n#include "kernels.S"\n')
        engines = [build(path, portable, source, "render", combined, "nes_background")
                   for portable in (True, False)]
    rng = random.Random(17412)
    names = rng.randbytes(4096) + bytes(rng.randrange(64) for _ in range(32))
    patterns = rng.randbytes(8448)
    for engine in engines:
        invoke(engine, "init", [], {}, False)
    for compact in (0, 4):
        rom = rng.randbytes(131072 if compact else 262144)
        for cpu, _ in engines:
            cpu.mem_map(ROM, len(rom))
            cpu.mem_write(ROM, rom)
        # Force tile 255, bank 63, fine Y 7. The compact ROM ends exactly
        # at this byte. Reading a second plane would cross the mapped region.
        buffers = {DST: bytes(256), DELTA: words([0, 0, 0, 0x7fff, 0]),
                   SRC: b"\xff"*4096 + names[4096:], COEF: patterns + b"\xff"*2048}
        args = [DST, DELTA, SRC, COEF, 0, 34, 0, compact | 3]
        ref, fast = [invoke(e, "vrc5", args, buffers, False)[0] for e in engines]
        assert ref == fast
        assert fast[DELTA][3] == rom[-1 if compact else -9]
        assert fast[DELTA][7] == 255
        for label in ("mapped", "kanji", "mixed"):
            # Regular tiles use the two valid 4 KiB VRAM banks.
            qt = bytes((v&1 if label=="mapped" or (label=="mixed" and v&64==0) else v|64)
                       for v in rng.randbytes(2048))
            data = patterns + qt
            for offset in range(8):
                for first in range(19):
                    count = rng.randrange(16, 35-first)
                    addr = rng.randrange(32768)
                    state = words([rng.getrandbits(32),rng.getrandbits(32),rng.randrange(16),addr,0])
                    buffers = {DST: bytes(256), DELTA: state, SRC: names, COEF: data}
                    args = [DST, DELTA, SRC, COEF, first, count, offset, compact|(first&3)]
                    ref, fast = [invoke(e, "vrc5", args, buffers, False)[0] for e in engines]
                    assert ref == fast, (label, args, addr)
            buffers = [{SRC:names, COEF:data, DST:bytes(240*512), DELTA:bytes(240*32)}
                       for _ in engines]
            totals = [0, 0]
            for first in range(0, 240, 30):
                for i, engine in enumerate(engines):
                    result, count = invoke(engine, "render", [DST, DELTA, SRC, COEF, first, compact], buffers[i], True)
                    buffers[i].update(result)
                    totals[i] += count
                assert buffers[0] == buffers[1], (label, first)
            print(f"VRC5 {len(rom)//1024} KiB {label} C++ {totals[0]}, PPC {totals[1]}")
        for cpu, _ in engines:
            cpu.mem_unmap(ROM, len(rom))


if __name__ == "__main__":
    main()
