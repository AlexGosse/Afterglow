"""Synthetic DMG/CGB frame loops with the actual CPU, LCD, tile and object paths.

Only ordinary cartridge memory and the exercised display I/O are modeled.
No controller, sound synthesis, host pacing, or frontend overhead is timed.
"""
from pathlib import Path
import random
import struct
from tempfile import TemporaryDirectory

from unicorn import UC_HOOK_BLOCK, UC_HOOK_MEM_WRITE
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_PC, UC_PPC_REG_LR
from gba_gb_render import CODE, GBA, GUARD, INPUT, OUT, STACK, STOP, VRAM, FILTER, build_renderer


def build(folder):
    gb = (GBA / "vba/gb/GB.cpp").read_text()
    gfx = (GBA / "vba/gb/gbGfx.cpp").read_text()
    globals_cpp = (GBA / "vba/gb/gbGlobals.cpp").read_text()
    loop = gb[gb.index("void gbEmulate(int"):]
    modes = loop[loop.index("switch (gbLcdMode)"):loop.index("// No HDMA during HALT")]
    # Sprite capture and window timing have dedicated guarded checks below.
    modes = modes[:modes.index("case 2:")] + modes[modes.index("case 3:"):]
    delay = loop[loop.index("// Used for the EI/DI"):loop.index("if (register_LCDCBusy)")]
    schedule = loop[loop.rindex("#ifdef AG_VBA_PPC", 0, loop.index("if (IFF & 0xc9)")):
                    loop.index("// Used to apply the interrupt")]
    divider = loop[loop.index("// DIV register emulation"):loop.index("// LCD stuff")]
    divider = divider[:divider.index("if (register_LCDC")]
    timer = loop[loop.index("// timer emulation"):loop.index("if (gbIntBreak == 1)")]
    cancel = loop[loop.index("if (gbIntBreak == 1)"):loop.index("// Perform the read of a read-modify")]
    dma = loop[loop.index("if (gbDmaTicks)"):loop.index("goto gbRedoLoop;", loop.index("if (gbDmaTicks)"))]
    code = """
#include <stddef.h>
#include "broadway.h"
#include "gb.h"
#ifndef AG_VBA_PPC
extern "C" void* memset(void* p, int v, size_t n) {
    volatile u8* dst = (volatile u8*)p;
    while (n && ((uintptr_t)dst & 3)) { *dst++ = v; --n; }
    u32 word = u8(v)*0x01010101u;
    while (n >= 32) {
        for (int i=0; i<8; ++i) ((volatile u32*)dst)[i] = word;
        n -= 32;
        dst += 32;
    }
    while (n--) *dst++ = v;
    return p;
}
extern "C" void* memcpy(void* p, const void* s, size_t n) {
    for (unsigned i=0; i<n; ++i) ((volatile u8*)p)[i] = ((const u8*)s)[i];
    return p;
}
#else
extern "C" void* memset(void*, int, size_t);
extern "C" void* memcpy(void*, const void*, size_t);
#endif
namespace PREF {
""" + globals_cpp[globals_cpp.index("u8 *gbMemoryMap"):globals_cpp.index("void gbColorFilterAllocate")] + """
""" + globals_cpp[globals_cpp.index("int gbColorOption"):] + """
""" + gb[gb.index("gbRegister PC;"):gb.index("#define GBSAVE_GAME_VERSION_1")] + """
#define gbCheatMap ((bool*)0x410000)
#define systemColorMap16 ((u16*)0x600000)
#define systemMessage(...) __builtin_trap()
u8* pix = (u8*)0x300000;
u8 gbSgbATF[360];
int gbSgbMode, gbSgbPacketTimeout, gbSgbMultiplayer, gbSgbFourPlayers, gbSgbMask;
int layerSettings = 0xffff, soundTicks = 17556;
const int SOUND_CLOCK_TICKS = 17556;
bool turboMode, vbaFrameDone, frameToRender = true, emulating = true, ColorizeGameboy;
unsigned frames, audioTicks;
void gbSoundTick() { ++audioTicks; }
void gbSgbResetPacketState() {}
void gbSgbRenderBorder() {}
void gbDoHdma() { __builtin_trap(); }
void gbCopyMemory(u16, u16, int) { __builtin_trap(); }
unsigned cheats;
void gbCheatWrite(bool) { ++cheats; }
void systemFrame() { ++frames; vbaFrameDone = true; }
void systemDrawScreen() {}
void systemUpdateMotionSensor() {}
bool systemReadJoypads() { return false; }
int systemReadJoypad(int) { return 0; }
static void palette(u8* p, u8 v) { for (int i=0; i<4; ++i) p[i] = (v >> (2*i)) & 3; }
void gbSetBGPalette(u8 v, bool=false) { palette(gbBgp, v); }
void gbSetObj0Palette(u8 v, bool=false) { palette(gbObp0, v); }
void gbSetObj1Palette(u8 v, bool=false) { palette(gbObp1, v); }
""" + gb[gb.index("void gbCompareLYToLYC()"):gb.index("void gbWriteMemory(u16")] + """
__attribute__((noinline)) void gbWriteMemory(u16 address, u8 value) {
    if (address >= 0xff00) switch (address & 255) {
""" + gb[gb.index("// SCY\n"):gb.index("case 0x4a:", gb.index("// SCY\n"))] + """
    default: break;
    }
    gbMemory[address] = value;
}
__attribute__((noinline)) u8 gbReadOpcode(u16 address) {
    if (gbCheatMap[address]) __builtin_trap();
    return gbMemoryMap[address>>12][address&4095];
}
__attribute__((noinline)) u8 gbReadMemory(u16 address) {
    return gbMemoryMap[address>>12][address&4095];
}
""" + gb[gb.index("void gbVblank_interrupt()"):gb.index("void gbGetHardwareType()")] + """
#ifdef AG_VBA_PPC
#include "gbAluPpc.h"
#endif
""" + gfx[gfx.index("u8 gbInvertTab"):] + """
""" + gb[gb.index("int gbGetNextEvent(int"):gb.index("struct EmulatedSystem GBSystem")] + """
extern "C" void PREF_timing() {
    u32 *out = (u32*)0x300000;
    gbMemory = (u8*)0x400000;
    for (unsigned i = 0; i < 8192; ++i) {
        unsigned edge = i & 3;
        gbLcdMode = edge < 2 ? 0 : (edge == 2 ? 1 : 3);
        register_LY = edge == 0 ? 144 : 42;
        gbInt48Signal = (i >> 2) & 15;
        register_STAT = (i >> 6 & 7) << 3;
        gbHardware = 1 << (i >> 9 & 3);
        IFF = (i >> 11 & 1) << 7;
        gbInterruptWait = gbInterruptLaunched = i >> 12;
        register_IF = 0x80;
        gbLcdTicks = -int(i & 3);
        gbSpritesTicks[299] = i % 51;
""" + modes + """
            break;
        }
    }
        *out++ = gbLcdTicks;
        *out++ = gbLcdMode;
        *out++ = register_LY;
        *out++ = gbInt48Signal;
        *out++ = (register_IF << 16) | (gbInterruptLaunched << 8) | gbInterruptWait;
    }
    for (unsigned i = 0; i < 2048; ++i) {
        IFF = i & 255;
        clockTicks = i >> 8;
""" + delay + """
        *out++ = IFF;
    }
    const u8 requests[] = {0, 1, 2, 4, 8, 16, 23, 31};
    for (unsigned i = 0; i < 8192; ++i) {
        IFF = i & 255;
        register_IE = 31;
        register_IF = 0xe0 | requests[i >> 10];
        gbInterruptWait = i >> 8 & 1;
        gbIntBreak = (i >> 9 & 1) * 2;
        gbDmaTicks = 0;
        PC.W = 0x1734;
        SP.W = 0xfffe;
""" + schedule + """
        *out++ = IFF;
        *out++ = PC.W;
        *out++ = SP.W;
        *out++ = register_IF;
        *out++ = gbDmaTicks | (gbIntBreak << 8);
    }
    for (unsigned i = 0; i < 8192; ++i) {
        const u16 oldPCW = 0x4567;
        PC.W = 0x4569;
        bool execute = (i >> 9) & 1;
        register_IE = 0xfc | (i & 3);
        register_IF = 0xfc | ((i >> 2) & 3);
        gbInterruptLaunched = (i >> 4) & 3;
        IFF = ((i >> 6) & 1) | (i & 128);
        gbInterruptWait = (i >> 8) & 1;
        gbOldClockTicks = (i >> 10) & 3;
        gbIntBreak = 1 + (i >> 12);
        clockTicks = 0;
""" + cancel + """
        gbRedoLoop:
        *out++ = PC.W;
        *out++ = gbIntBreak | (execute << 8) | (clockTicks << 16) | (gbOldClockTicks << 24);
    }
    const int elapsed[] = {0, 1, 2, 3, 4, 7, 15, 16, 63, 64, 65, 114, 255, 256, 1000, 2280};
    for (unsigned i = 0; i < 8192; ++i) {
        clockTicks = elapsed[i & 15];
        gbTimerMode = (i >> 4) & 3;
        gbTimerClockTicks = 1 + gbTimerMask[gbTimerMode];
        gbTimerOn = (i & 64) != 0;
        gbTimerOnChange = gbTimerModeChange = true;
        gbTimerTicks = 19;
        gbInternalTimer = (i * 23) & 255;
        gbDivTicks = 1 + (i * 19) % 64;
        GBDIV_CLOCK_TICKS = (i & 128) ? 64 : 32;
        register_DIV = i;
        register_TIMA = (i & 256) ? 255 : i;
        register_TMA = (i & 512) ? 255 : i >> 5;
        register_IF = 0x80;
        gbMemory[0xff04] = gbMemory[0xff05] = gbMemory[0xff0f] = 0xaa;
        gbInterruptWait = (i >> 10) & 1;
        register_LCDC = (i >> 4) & 128;
        gbSerialOn = i >> 12;
        gbSerialTicks = int(i % 13) - 2;
        gbLcdTicks = int(i % 89) - 1;
        gbLcdTicksDelayed = 1 + (i * 17) % 97;
        gbLcdLYIncrementTicks = int(i % 113) - 1;
        gbLcdLYIncrementTicksDelayed = int(i % 117) - 2;
        *out++ = gbGetNextEvent(clockTicks);
""" + divider + timer + """
        *out++ = gbTimerTicks;
        *out++ = gbDivTicks;
        *out++ = gbInternalTimer;
        *out++ = (register_DIV << 16) | (register_TIMA << 8) | register_IF;
        *out++ = (gbMemory[0xff04] << 16) | (gbMemory[0xff05] << 8) | gbMemory[0xff0f];
        *out++ = gbTimerOnChange | (gbTimerModeChange << 1);
        gbDmaTicks = elapsed[i & 15];
""" + dma + """
        }
        *out++ = clockTicks;
        *out++ = gbDmaTicks;
    }
}
extern "C" void PREF_edges() {
    gbMemory = (u8*)0x400000;
    u32 *out = (u32*)0x300000;
    for (unsigned pending = 1; pending < 32; ++pending) {
        PC.W = 0x37a1;
        SP.W = 0xfffe;
        register_IF = 0xe0 | pending;
        cheats = 0;
#ifdef AG_VBA_PPC
        gbServiceInterruptPpc(pending);
#else
        if (pending & 1) gbVblank_interrupt();
        else if (pending & 2) gbLcd_interrupt();
        else if (pending & 4) gbTimer_interrupt();
        else if (pending & 8) gbSerial_interrupt();
        else gbJoypad_interrupt();
#endif
        *out++ = PC.W;
        *out++ = SP.W;
        *out++ = register_IF;
        *out++ = gbMemory[0xff0f];
        *out++ = gbMemory[0xfffc] | (gbMemory[0xfffd] << 8);
        *out++ = cheats;
    }
    for (unsigned i=0; i<16384; ++i) {
        register_STAT = i & 255;
        gbInt48Signal = (i >> 8) & 15;
        register_IF = 0x81;
        register_LCDC = (i & 4096) ? 128 : 0;
        register_LY = (i & 8192) ? 143 : 144;
        register_LYC = 144;
        gbCompareLYToLYC();
        *out++ = (gbInt48Signal << 16) | (register_IF << 8) | register_STAT;
    }
}
extern "C" void PREF_draw(u32 cgb, u32 draw, u32 timer, u32 irq) {
    gbMemory = (u8*)0x400000;
    gbVram = (u8*)0x500000;
    gbLineBuffer = (u16*)0x320000;
    for (int i=0; i<16; ++i) gbMemoryMap[i] = gbMemory + 4096*i;
    for (int i=0; i<128; ++i) gbPalette[i] = (i*2371) & 32767;
    gbCgbMode = !!cgb;
    gbHardware = cgb ? 2 : 1;
    if (cgb == 2) {
        gbSpeedSwitch();
        gbDmaTicks = 0;  // start after the speed-switch delay
    }
    frameToRender = draw;
    gbTimerOn = timer;
    gbTimerMode = 2;
    gbTimerClockTicks = 16;
    register_LCDC = 0xf3;
    register_WX = irq ? 166 : 49 + cgb;
    if (irq) {
        register_IE = register_IF = 0x1f;
        register_STAT = 0x78;
        register_LYC = 32;
    }
    register_WY = oldRegister_WY = inUseRegister_WY = 32;
    PC.W = 0x100;
    SP.W = 0xfffe;
    HL.W = 0xc000;
    DE.W = 0xc100;
    BC.W = 0x4301;
    AF.W = 0x7f00;
    gbWriteMemory(0xff47, 0xe4);
    gbWriteMemory(0xff48, 0xe4);
    gbWriteMemory(0xff49, 0xe4);
    gbEmulate(40000);
    u32 state[] = { PC.W, SP.W, AF.W, BC.W, DE.W, HL.W, IFF, register_DIV, register_TIMA,
                    register_IF, register_LY, register_STAT, u32(gbInternalTimer), u32(gbLcdTicks),
                    u32(gbLcdTicksDelayed), u32(gbWindowLine), u32(gbLcdLYIncrementTicks),
                    u32(gbLcdLYIncrementTicksDelayed), u32(gbDivTicks), u32(gbTimerTicks),
                    u32(soundTicks), cheats, u32(gbInt48Signal), u32(gbInterruptLaunched),
                    u32(gbInterruptWait), u32(gbDmaTicks), frames, audioTicks };
    memcpy((void*)0x330000, state, sizeof state);
}
}
"""
    return build_renderer(folder, code, "gb_render gb_objects video")


def test_edges(cpu, symbols):
    for variant in ("ref_timing", "ppc_timing"):
        cpu.reg_write(UC_PPC_REG_0 + 1, STACK)
        cpu.reg_write(UC_PPC_REG_LR, STOP)
        cpu.emu_start(symbols[variant], STOP, timeout=5000000)
        assert cpu.reg_read(UC_PPC_REG_PC) == STOP
        result = cpu.mem_read(OUT, (8192 * 21 + 2048) * 4)
        if variant == "ref_timing":
            expected = result
            cpu.mem_write(OUT, bytes(len(result)))
        else:
            assert expected == result, next(i for i, pair in enumerate(zip(expected, result))
                                            if pair[0] != pair[1])
    print("PASS 8192 LCD edges, 2048 EI/DI delays, 8192 interrupt schedules")
    print("PASS 8192 fetch cancellation cases and 8192 divider, timer, DMA and deadline cases")
    writes = []

    def stack_write(cpu, access, addr, size, value, data):
        writes.append((addr - INPUT, size, value))

    hook = cpu.hook_add(UC_HOOK_MEM_WRITE, stack_write,
                        begin=INPUT + 0xfffc, end=INPUT + 0xfffd)
    for variant in ("ref_edges", "ppc_edges"):
        writes.clear()
        cpu.reg_write(UC_PPC_REG_0 + 1, STACK)
        cpu.reg_write(UC_PPC_REG_LR, STOP)
        cpu.emu_start(symbols[variant], STOP, timeout=5000000)
        assert cpu.reg_read(UC_PPC_REG_PC) == STOP
        assert writes == [(0xfffd, 1, 0x37), (0xfffc, 1, 0xa1)] * 31
        result = cpu.mem_read(OUT, (31 * 6 + 16384) * 4)
        if variant == "ref_edges":
            expected = result
            cpu.mem_write(OUT, bytes(len(result)))
        else:
            assert expected == result
    cpu.hook_del(hook)
    oam = bytes(range(160))
    cpu.mem_write(INPUT + 0xfe00, oam)
    cpu.mem_write(OUT - 32, GUARD + bytes(160) + GUARD)
    cpu.reg_write(UC_PPC_REG_0 + 3, OUT)
    cpu.reg_write(UC_PPC_REG_0 + 4, INPUT + 0xfe00)
    cpu.reg_write(UC_PPC_REG_LR, STOP)
    cpu.emu_start(symbols["ag_gb_latch_oam"], STOP, count=100)
    assert cpu.reg_read(UC_PPC_REG_PC) == STOP
    assert cpu.mem_read(OUT - 32, 224) == GUARD + oam + GUARD
    for x in range(160):
        for delay in (1, 3):
            ticks = bytes(i % 51 for i in range(160)) + bytes([50]) * 140
            cpu.mem_write(OUT - 32, GUARD + ticks + GUARD)
            for reg, value in enumerate((OUT, x, delay)):
                cpu.reg_write(UC_PPC_REG_0 + 3 + reg, value)
            cpu.reg_write(UC_PPC_REG_LR, STOP)
            cpu.emu_start(symbols["ag_gb_window_ticks"], STOP, count=1000)
            assert cpu.reg_read(UC_PPC_REG_PC) == STOP
            expected = ticks[:x] + bytes(v + delay for v in ticks[x:])
            assert cpu.mem_read(OUT - 32, 364) == GUARD + expected + GUARD
    print("PASS 31 IRQ masks and stack writes, 16384 coincidence cases, OAM latch, 320 window timings")


def main():
    rng = random.Random(826)
    with TemporaryDirectory() as tmp:
        cpu, symbols = build(Path(tmp))
    # Compare the actual line histories, including the portion beyond the
    # visible pixels that carries register state into the next scanline.
    histories = ("gbSCXLine", "gbSCYLine", "gbBgpLine", "gbObp0Line",
                 "gbObp1Line", "gbSpritesTicks")
    image = bytes(cpu.mem_read(CODE, STOP-CODE))
    test_edges(cpu, symbols)
    ram = bytearray(rng.randbytes(65536))
    for i in range(5):
        # Mark a different register for each interrupt, then return with IME.
        ram[0x40+8*i:0x42+8*i] = bytes((4 + i*8, 0xd9))
    ram[0x200:0x204] = bytes.fromhex("3c cb 07 c9")
    for i in range(40):
        start = 0xfe00 + i*4
        ram[start:start+2] = bytes((16+i*3, 8+i*7%152))
    cpu.mem_write(VRAM, rng.randbytes(16384))
    cpu.mem_write(FILTER, rng.randbytes(131072))
    count = 0

    def block(cpu, addr, size, data):
        nonlocal count
        count += size // 4

    cpu.hook_add(UC_HOOK_BLOCK, block)
    programs = {
        "memory": "7e 80 22 05 20 fa 21 00 c0 06 40 c3 00 01",
        "stack": "c5 cb 11 80 89 34 35 c1 cd 00 02 c3 00 01",
        "ime": "fb 00 7e 80 22 05 20 fa 21 00 c0 06 40 c3 02 01",
        "raster": "3c e0 43 e0 42 e0 47 e0 48 e0 49 c3 00 01",
        "halt": "76 c3 00 01",
        "irq": "fb 00 76 18 fd",
    }
    for label, program in programs.items():
        data = bytes.fromhex(program)
        ram[0x100:0x100+len(data)] = data
        modes = [(0, 0), (0, 1), (1, 1)]
        if label in ("halt", "stack", "irq"):
            modes.append((2, 1))
        for cgb, draw in modes:
            for variant in ("ref_draw", "ppc_draw"):
                cpu.mem_write(CODE, image)
                cpu.mem_write(INPUT, bytes(ram))
                cpu.mem_write(OUT-32, GUARD + bytes(0x30100))
                cpu.reg_write(UC_PPC_REG_0+1, STACK)
                cpu.reg_write(UC_PPC_REG_LR, STOP)
                for i, v in enumerate((cgb, draw, int(label != "halt"), int(label == "irq"))):
                    cpu.reg_write(UC_PPC_REG_0+3+i, v)
                count = 0
                cpu.emu_start(symbols[variant], STOP, timeout=15000000)
                assert cpu.reg_read(UC_PPC_REG_PC) == STOP
                assert cpu.mem_read(OUT-32, 32) == GUARD
                state = struct.unpack(">28I", cpu.mem_read(OUT+0x30000, 112))
                assert state[-2] == 1, state
                if label == "irq":
                    assert state[21] > 2, state
                if label == "ime":
                    assert state[6] & 1, state
                history = [cpu.mem_read(symbols[f"_ZN3{variant[:3]}{len(n)}{n}E"], 300)
                           for n in histories]
                result = state, cpu.mem_read(INPUT, 65536), cpu.mem_read(OUT, 0x30100), history
                assert bool(any(result[2][:48000])) == bool(draw)
                if variant == "ref_draw":
                    expected, baseline = result, count
                else:
                    assert expected == result, (label, cgb, draw, expected[0], state)
                    print(label, cgb, draw, baseline, count, f"{100*(1-count/baseline):.2f}%", flush=True)


if __name__ == "__main__":
    main()
