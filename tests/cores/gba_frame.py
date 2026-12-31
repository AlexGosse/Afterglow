"""Two GBA frame periods in the actual Mode 3, timer, IRQ and DMA loops.

ARM execution and audio synthesis are stubbed. Counts measure the display
and device workload on an emulated PPC, not game throughput or hardware time.
"""
from pathlib import Path
import random
import struct
from tempfile import TemporaryDirectory

from unicorn import UC_HOOK_BLOCK
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_LR, UC_PPC_REG_PC
from gba_dma import dma_source
from gba_gb_render import CODE, GBA, GUARD, INPUT, OUT, STACK, STOP, build_renderer


def frame_source(thumb_handler="bool thumbExecute() { __builtin_trap(); }", init="", save="",
                 arm_handler="bool armExecute() { cpuTotalTicks += cpuNextEvent; return true; }"):
    root = GBA / "vba/gba"
    core = (root / "GBA.cpp").read_text()
    gfx = (root / "GBAGfx.cpp").read_text()
    bitmap = (root / "Mode3.cpp").read_text()
    code = '#include "vba/gba/GBAGfx.h"\n' + dma_source() + """
int lcdTicks=1008, soundTicks=167772, SOUND_CLOCK_TICKS=167772;
int SWITicks, IRQTicks, cpuNextEvent, layerEnableDelay, layerEnable, layerSettings;
int count, holdType, armOpcodeCount, thumbOpcodeCount, timerOnOffDelay;
int timer0Reload, timer1Reload, timer2Reload, timer3Reload;
u16 TM0CNT, TM0D, TM1D, TM2D, TM3D, VCOUNT, DISPSTAT, IF, IE, IME, P1;
u16 DM0CNT_H, DM0CNT_L, DM0DAD_H, DM0DAD_L;
u16 DM1CNT_H, DM1CNT_L, DM1DAD_H, DM1DAD_L;
u16 DM2CNT_H, DM2CNT_L, DM2DAD_H, DM2DAD_L;
u16 DM3CNT_H, DM3CNT_L, DM3DAD_H, DM3DAD_L;
u32 dma0Source, dma0Dest, dma1Source, dma1Dest, dma2Source, dma2Dest, dma3Source, dma3Dest;
u16 WIN0V=0x01e4, WIN1V=0x6688, MOSAIC, BLDMOD, COLEV, COLY;
u16 BG2CNT, BG2X_L, BG2X_H, BG2Y_L, BG2Y_H, BG2PA=256, BG2PB, BG2PC, BG2PD=256;
int customBackdropColor=-1;
u8 *pix = (u8*)0x300000;
u16 *systemColorMap16 = (u16*)0x600000;
bool frameToRender, holdState, stopState, intState, armIrqEnable=true;
bool armState=true, turboMode, cpuBreakLoop;
unsigned interrupts, audio, drawn, frames, sound, trace;
""" + arm_handler + """
""" + thumb_handler + """
void CPUInterrupt() { trace = trace*33 + IF; IF=0; ++interrupts; }
void systemFrame() { ++frames; }
bool systemReadJoypads() { return true; }
int systemReadJoypad(int) { return 0x27; }
void systemUpdateMotionSensor() {}
void systemDrawScreen() { ++drawn; }
void applyTimer() { __builtin_trap(); }
int cheatsCheckKeys(int, int) { __builtin_trap(); }
void soundTimerOverflow(int channel) { trace=trace*33 + VCOUNT + channel; ++audio; }
void psoundTickfn() { ++sound; }
""" + core[core.index("static inline int CPUUpdateTicks()"):core.index("void CPUUpdateWindow0()")] + """
""" + core[core.index("static inline void WriteReg16("):core.index("#if defined(AG_VBA_PPC) && !defined(VBAGX_DEBUG)", core.index("void CPUCompareVCOUNT()"))] + """
""" + core[core.index("template <int channel>\nstatic inline void CPUCheckDMA_T"):core.index("void CPUUpdateRegister(u32 address, u16 value)")] + """
""" + gfx[gfx.index("bool winYActive0"):gfx.index("union TileEntry")] + """
""" + gfx[gfx.index("#ifdef AG_VBA_PPC\n// Share one register layout"):] + """
""" + bitmap[bitmap.index("static inline bool mode3CheckBlanking"):bitmap.index("template <int EFFECT>\nstatic inline void mode3RenderLineNoWindow_Impl")] + """
void (*renderLine)() = mode3RenderLine_Impl<0>;
""" + core[core.index("#if defined(__powerpc__)\n#define WII_PREFETCH"):core.index("// Main dispatcher. Forwards")] + """
extern "C" void PREF_events() {
    ioMem = (u8*)0x3e0000;
    u32 *out = (u32*)0x300000;
    // Every combination of timer enables, cascade bits, SWI and IRQ.
    for (unsigned i=0; i<8192; ++i) {
        timer0On=i&1; timer1On=i&2; timer2On=i&4; timer3On=i&8;
        TM1CNT=(i & 16) ? 4 : 0; TM2CNT=(i & 32) ? 4 : 0; TM3CNT=(i & 64) ? 4 : 0;
        timer0Ticks=int((i*7)%99)-8; timer1Ticks=int((i*5)%123)-1;
        timer2Ticks=int((i*31)%136)-10; timer3Ticks=int((i*43)%140)-3;
        SWITicks=(i&128) ? i%120+1 : 0;
        IRQTicks=(i&256) ? i%7+1 : 0;
        lcdTicks=int((i*23)%1024)-31;
        soundTicks=int((i*13)%323)-27;
        *out++ = CPUUpdateTicks();
        int ticks = timer0Ticks, reload = 0xff00 + (i & 255);
        int shift = (i & 512) ? 10 : 0;
        int overflow = (i >> 10) & 1;
        u16 value = (i & 2048) ? 0xffff : i;
        IF = audio = 0;
        CPUTimerUpdate_T<1>(i%64, ticks, reload, shift, value, TM1CNT | ((i & 4096) ? 64 : 0), overflow);
        *out++ = ticks;
        *out++ = value;
        *out++ = (IF << 8) | (audio << 4) | overflow;
    }
    for (unsigned i=0; i<65536; ++i) {
        VCOUNT=i&255;
        DISPSTAT=(i&0xff00) | ((i*7)&255);
        IF=0x8000;
        CPUCompareVCOUNT();
        *out++ = (u32(IF) << 16) | DISPSTAT;
    }
}
extern "C" void PREF_draw(int draw, int dma, int timers, int sprites) {
    GBA_InitMemoryPages();
    ioMem = (u8*)0x320000;
    frameToRender = draw;
    DISPCNT = 0x403 | (sprites ? 0x1000 : 0);
    layerEnable = layerSettings = DISPCNT;
    DISPSTAT = 0x5038;
    IE = 0x3fff;
    IME = 1;
    if (dma) {
        DM0CNT_H=0xa660; DM0CNT_L=8;
        dma0Source=0x02020000; dma0Dest=0x05000000;
        DM0DAD_H=0x0500;
        DM3CNT_H=0xd400; DM3CNT_L=19200;
        dma3Source=0x02000000; dma3Dest=0x06000000;
    }
    if (timers) {
        timer0On=timer1On=timer2On=timer3On=true;
        timer0Ticks=127; timer0Reload=0xff00; TM0CNT=0x40;
        timer1Ticks=300; timer1Reload=0xffe0; TM1CNT=4; TM1D=0xfff0;
        timer2Ticks=13; timer2Reload=0xfff0; timer2ClockReload=6; TM2CNT=0x41;
        timer3Ticks=28; timer3Reload=0xfffc; TM3CNT=0x44; TM3D=0xfffe;
    }
""" + init + """
    CPULoop_T<false>(2 * 228 * 1232);
""" + save + """
    const int state[] = {int(frames), int(drawn), int(interrupts), int(audio), int(sound), int(trace),
        VCOUNT, DISPSTAT, IF, P1, int(dma0Source), int(dma0Dest), int(dma3Source), int(dma3Dest),
        DM0CNT_H, DM3CNT_H, int(cpuDmaLast), cpuDmaTicksToUpdate, lcdTicks, soundTicks, IRQTicks,
        TM0D, TM1D, TM2D, TM3D, timer0Ticks, timer1Ticks, timer2Ticks, timer3Ticks,
        gfxBG2X, gfxBG2Y, gfxLastVCOUNT, winYActive0, winYActive1, armOpcodeCount };
    for (unsigned i=0; i<sizeof(state)/4; ++i) ((int*)0x330000)[i]=state[i];
}
}
"""
    return code


def build(folder):
    return build_renderer(folder, frame_source(), "video affine objects")


def main():
    rng = random.Random(0x7e)
    with TemporaryDirectory() as tmp:
        cpu, symbols = build(Path(tmp))
    image = bytes(cpu.mem_read(CODE, STOP - CODE))
    for variant in ("ref_events", "ppc_events"):
        cpu.reg_write(UC_PPC_REG_0 + 1, STACK)
        cpu.reg_write(UC_PPC_REG_LR, STOP)
        cpu.emu_start(symbols[variant], STOP, timeout=5000000)
        assert cpu.reg_read(UC_PPC_REG_PC) == STOP
        result = cpu.mem_read(OUT, (8192*4 + 65536)*4)
        if variant == "ref_events":
            expected = result
            cpu.mem_write(OUT, bytes(len(result)))
        else:
            assert result == expected
    print("PASS 8192 timer and deadline cases, 65536 scanline comparisons")
    memory = bytearray(rng.randbytes(0x81000))
    for i in range(128):
        # 16x16 sprites at mixed positions, using bitmap-mode object tiles.
        struct.pack_into("<4H", memory, 0x80000 + 8*i, i*13 % 160,
                         0x4000 | (i*17 % 240), 512+(i*4 % 480), 0)
    cpu.mem_write(0x600000, rng.randbytes(0x20000))
    count = 0

    def block(uc, addr, size, user):
        nonlocal count
        count += size // 4

    cpu.hook_add(UC_HOOK_BLOCK, block)
    cpu.ctl_flush_tb()
    for label, args in (("events", (0, 0, 1, 0)), ("bitmap", (1, 0, 0, 0)),
                        ("DMA", (1, 1, 1, 0)), ("sprites+DMA", (1, 1, 1, 1))):
        for variant in ("ref_draw", "ppc_draw"):
            cpu.mem_write(CODE, image)
            cpu.mem_write(INPUT, bytes(memory))
            cpu.mem_write(OUT-32, GUARD + bytes(0x30100))
            cpu.reg_write(UC_PPC_REG_0 + 1, STACK)
            cpu.reg_write(UC_PPC_REG_LR, STOP)
            for i, value in enumerate(args):
                cpu.reg_write(UC_PPC_REG_0 + 3 + i, value)
            count = 0
            cpu.emu_start(symbols[variant], STOP, timeout=30000000)
            assert cpu.reg_read(UC_PPC_REG_PC) == STOP
            state = struct.unpack(">35I", cpu.mem_read(OUT+0x30000, 140))
            assert state[:2] == (2, 2*args[0]), state
            assert state[2] > 0 and state[4] > 0 and bool(state[3]) == bool(args[2])
            if args[1]:
                assert state[12:14] == (0x02012c00, 0x06012c00)
                assert cpu.mem_read(INPUT+0x60000, 76800) == memory[:76800]
            assert cpu.mem_read(OUT-32, 32) == GUARD
            result = state, cpu.mem_read(OUT, 0x30100), cpu.mem_read(INPUT, len(memory))
            assert bool(any(result[1][:80000])) == bool(args[0])
            if variant == "ref_draw":
                expected, baseline = result, count
            else:
                assert result == expected, (label, state, expected[0])
                print(label, baseline, count, f"{100*(1-count/baseline):.2f}%", flush=True)


if __name__ == "__main__":
    main()
