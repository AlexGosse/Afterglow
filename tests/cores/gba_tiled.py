"""Run two frames of tiled modes 0–2 with sprites, alpha blending and DMA."""
from pathlib import Path
import random
import struct
from tempfile import TemporaryDirectory

from unicorn import UC_HOOK_BLOCK
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_LR, UC_PPC_REG_PC
from gba_frame import frame_source
from gba_gb_render import CODE, GBA, GUARD, INPUT, OUT, STACK, STOP, build_renderer


def build(folder):
    gfx = (GBA / "vba/gba/GBAGfx.cpp").read_text()
    mode = (GBA / "vba/gba/Mode0.cpp").read_text()
    tiled = """
u16 BG0CNT=0x1803, BG1CNT=0x1980, BG3CNT=0x1b81;
u16 WININ=0x2c3f, WINOUT=0x3314;
u16 BG3X_L, BG3X_H, BG3Y_L, BG3Y_H, BG3PA=224, BG3PB=32, BG3PC=48, BG3PD=192;
u16 BG0HOFS=3, BG1HOFS=511, BG2HOFS=0, BG3HOFS=188;
u16 BG0VOFS=6, BG1VOFS=129, BG2VOFS=14, BG3VOFS=27;
static inline void memcpy(u32 *to, const u32 *from, unsigned bytes) {
    for (unsigned i=0;i<bytes/4;++i) to[i]=from[i];
}
""" + gfx[gfx.index("union TileEntry"):gfx.index("#ifdef AG_VBA_PPC\n// Share one register")] + """
""" + mode[mode.index("static inline bool mode0CheckBlanking"):mode.index("void mode0RenderLine()")] + """
void (*renderLine)() = mode0RenderLine_Impl<0>;
"""
    for i in (1,2):
        source = (GBA / f"vba/gba/Mode{i}.cpp").read_text()
        tiled += source[source.index(f"static inline bool mode{i}CheckBlanking"):
                        source.index(f"void mode{i}RenderLine()")]
    init = """
    BG2CNT=0x1a02;
    for (int x=0; x<240; ++x) line0[x]=line1[x]=line2[x]=line3[x]=0x80000000;
    if (draw==2 || draw==4 || draw==5) {
        BLDMOD=0x3f7f;
        COLEV=0x0808;
        renderLine=mode0RenderLineNoWindow_Impl<1>;
        if (draw==4 || draw==5) {
            BG2CNT |= 0x2000;
            BG3CNT |= 0x2000;
            renderLine=draw==4 ? mode1RenderLineNoWindow_Impl<1> : mode2RenderLineNoWindow_Impl<1>;
        }
    }
    if (draw>=6) {
        WIN0V=0x0180; WIN1V=0x3090;
        for (int x=0; x<240; ++x) {
            gfxInWin0[x]=x>=45 && x<172;
            gfxInWin1[x]=x>=132 || x<23;
        }
        BG2CNT |= 0x2000;
        BG3CNT |= 0x2000;
        BLDMOD=draw==9 ? 0x3fbf : 0x3f7f;
        COLEV=0x0907; COLY=6;
        if (draw==6) renderLine=mode0RenderLineAll_Impl<1>;
        if (draw==7) renderLine=mode1RenderLineAll_Impl<1>;
        if (draw==8) renderLine=mode2RenderLineAll_Impl<1>;
        if (draw==9) renderLine=mode0RenderLineAll_Impl<2>;
    }
"""
    code = frame_source(init=init)
    code = code.replace("void (*renderLine)() = mode3RenderLine_Impl<0>;", tiled)
    code = code.replace("DISPCNT = 0x403",
                        "DISPCNT = (draw==3 ? 0x100 : draw==4 || draw==7 ? 0x701 : "
                        "draw==5 || draw==8 ? 0xc02 : 0xf00) | (draw>=6 ? 0xe000 : 0)")
    return build_renderer(folder, code, "video affine objects tiles")


def main():
    with TemporaryDirectory() as tmp:
        cpu, symbols = build(Path(tmp))
    image = bytes(cpu.mem_read(CODE,STOP-CODE))
    rng = random.Random(0xdead)
    memory = bytearray(rng.randbytes(0x81000))
    for i in range(128):
        struct.pack_into("<4H", memory, 0x80000+i*8, i*13%160 | ((i&1)<<10),
                         0x4000 | i*17%240, i*4 | ((i&3)<<10), 0)
    cpu.mem_write(0x600000,rng.randbytes(0x20000))
    count = 0

    def block(uc, addr, size, user):
        nonlocal count
        count += size//4

    cpu.hook_add(UC_HOOK_BLOCK, block)
    initial = bytes(memory)
    for label, args in (("one", (3,0,0,0)), ("four", (1,0,0,0)),
                        ("sprites+DMA", (1,1,1,1)), ("blend+DMA", (2,1,1,1)),
                        ("mode1+blend+DMA", (4,1,1,1)), ("mode2+blend+DMA", (5,1,1,1)),
                        ("window0", (6,1,1,1)), ("window1", (7,1,1,1)),
                        ("window2", (8,1,1,1)), ("window0+bright", (9,1,1,1)),
                        ("sparse", (1,0,1,1))):
        memory = bytearray(initial)
        if label.startswith("window"):
            for i in range(0,128,3):
                struct.pack_into("<H",memory,0x80000+i*8, i*13%160 | 0x800)
        if label == "sparse":
            # Force empty tile rows while retaining nonempty map entries.
            memory[0x60000:0x6b000] = bytes(0xb000)
        for variant in ("ref_draw","ppc_draw"):
            cpu.mem_write(CODE, image)
            cpu.mem_write(OUT-32, GUARD + bytes(0x30100))
            cpu.mem_write(INPUT,bytes(memory))
            cpu.reg_write(UC_PPC_REG_0+1,STACK)
            cpu.reg_write(UC_PPC_REG_LR,STOP)
            for i,arg in enumerate(args):
                cpu.reg_write(UC_PPC_REG_0+3+i,arg)
            count = 0
            cpu.emu_start(symbols[variant],STOP,timeout=45000000)
            assert cpu.reg_read(UC_PPC_REG_PC)==STOP
            state = struct.unpack(">35I",cpu.mem_read(OUT+0x30000,140))
            assert state[:2]==(2,2) and state[2]>0 and state[4]>0, state
            assert cpu.mem_read(OUT-32,32)==GUARD
            assert any(cpu.mem_read(OUT,76800))
            result = state, cpu.mem_read(OUT,0x30100), cpu.mem_read(INPUT,len(memory))
            if variant=="ref_draw":
                expected, baseline = result, count
            else:
                assert result==expected,(label,state,expected[0])
                print(label, baseline, count, f"{100*(1-count/baseline):.2f}%", flush=True)


if __name__=="__main__":
    main()
