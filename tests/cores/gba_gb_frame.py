"""Synthetic DMG/CGB frame loops with the actual CPU, LCD, tile and object paths.

Only ordinary cartridge memory and the exercised display I/O are modeled.
No controller, sound synthesis, host pacing, or frontend overhead is timed.
"""
from pathlib import Path
import random
import struct
from tempfile import TemporaryDirectory

from unicorn import UC_HOOK_BLOCK
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_PC, UC_PPC_REG_LR
from gba_gb_render import CODE, GBA, GUARD, INPUT, OUT, STACK, STOP, VRAM, FILTER, build_renderer


def build(folder):
    gb = (GBA / "vba/gb/GB.cpp").read_text()
    gfx = (GBA / "vba/gb/gbGfx.cpp").read_text()
    globals_cpp = (GBA / "vba/gb/gbGlobals.cpp").read_text()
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
void gbCheatWrite(bool) {}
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
extern "C" void PREF_draw(u32 cgb, u32 draw, u32 timer) {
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
    register_WX = 49;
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
                    u32(soundTicks), frames, audioTicks };
    memcpy((void*)0x330000, state, sizeof state);
}
}
"""
    return build_renderer(folder, code, "gb_render gb_objects video")

def main():
    rng = random.Random(826)
    with TemporaryDirectory() as tmp:
        cpu, symbols = build(Path(tmp))
    # Compare the actual line histories, including the portion beyond the
    # visible pixels that carries register state into the next scanline.
    histories = ("gbSCXLine", "gbSCYLine", "gbBgpLine", "gbObp0Line",
                 "gbObp1Line", "gbSpritesTicks")
    image = bytes(cpu.mem_read(CODE, STOP-CODE))
    ram = bytearray(rng.randbytes(65536))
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
        "raster": "3c e0 43 e0 42 e0 47 e0 48 e0 49 c3 00 01",
        "halt": "76 c3 00 01",
    }
    for label, program in programs.items():
        data = bytes.fromhex(program)
        ram[0x100:0x100+len(data)] = data
        modes = [(0, 0), (0, 1), (1, 1)]
        if label in ("halt", "stack"):
            modes.append((2, 1))
        for cgb, draw in modes:
            for variant in ("ref_draw", "ppc_draw"):
                cpu.mem_write(CODE, image)
                cpu.mem_write(INPUT, bytes(ram))
                cpu.mem_write(OUT-32, GUARD + bytes(0x30100))
                cpu.reg_write(UC_PPC_REG_0+1, STACK)
                cpu.reg_write(UC_PPC_REG_LR, STOP)
                for i, v in enumerate((cgb, draw, int(label != "halt"))):
                    cpu.reg_write(UC_PPC_REG_0+3+i, v)
                count = 0
                cpu.emu_start(symbols[variant], STOP, timeout=15000000)
                assert cpu.reg_read(UC_PPC_REG_PC) == STOP
                assert cpu.mem_read(OUT-32, 32) == GUARD
                state = struct.unpack(">23I", cpu.mem_read(OUT+0x30000, 92))
                assert state[-2] == 1, state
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
