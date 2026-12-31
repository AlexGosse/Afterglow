"""Replay VRC4/6/7 cycle and scanline IRQs, including live 6502 timing."""
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from nes_cpu import build
from nes_cpu_frame import frame_source, rom_for
from nes_engine import NES, DST, SRC, invoke


def source(previous):
    # Split a frame to stay within the emulator's instruction cap on
    # pathological every-cycle reloads. Preserve RAM and interrupt state.
    cpp = frame_source().replace("void frame(uint8 *dst)", "void frame(uint8 *dst, int first)").replace(
        "line=0; line<(PAL ? 312 : 262)", "line=first; line<first+64 && line<262") + """
static void X6502_IRQBegin(int channel);
#include "vrc_irq.h"
"""
    if previous:
        cpp += "\n#undef NES_BROADWAY\n#define NES_BROADWAY 0\n"
    for file, name, width in (("vrc2and4", "VRC24", "uint16"), ("vrc6", "VRC6", "int32"),
                              ("vrc7", "VRC7", "int32")):
        text = (NES / "fceultra/boards" / (file + ".cpp")).read_text()
        begin = text.index("void " + name + "IRQHook(int a)")
        hook = text[begin:text.index("\n}", begin) + 2].replace("acount", "CycleCount")
        cpp += f"""
namespace {name} {{
    static {width} IRQCount, CycleCount;
    static uint8 IRQLatch, IRQa, IRQMode;
    {hook}
}}
"""
    return cpp + """
static unsigned which, callbacks;
static void X6502_IRQBegin(int channel) {
    ++callbacks;
    unsigned phase = which == 4 ? VRC24::CycleCount : which == 6 ? VRC6::CycleCount : VRC7::CycleCount;
    unsigned count = which == 4 ? VRC24::IRQCount : which == 6 ? VRC6::IRQCount : VRC7::IRQCount;
    mapTrace = mapTrace*31 + channel + phase*13 + count*19 + timestamp;
}
extern "C" void initIrq(unsigned board, unsigned mode, int phase, int count, unsigned latch) {
    which = board;
    callbacks = mapTrace = 0;
    VRC24::IRQa = VRC6::IRQa = VRC7::IRQa = mode != 0;
    VRC24::IRQMode = VRC6::IRQMode = VRC7::IRQMode = mode & 4;
    VRC24::IRQLatch = VRC6::IRQLatch = VRC7::IRQLatch = latch;
    VRC24::IRQCount = VRC6::IRQCount = VRC7::IRQCount = count;
    VRC24::CycleCount = VRC6::CycleCount = VRC7::CycleCount = phase;
    MapIRQHook = board == 4 ? VRC24::VRC24IRQHook : board == 6 ? VRC6::VRC6IRQHook : VRC7::VRC7IRQHook;
}
extern "C" void traceIrq(uint32 *out, unsigned clocks) {
    timestamp = 0;
    for (int i=0; i<16; ++i) {
        int ticks = i ? ((i*13) & 7) + 1 : clocks;
        timestamp += ticks;
        MapIRQHook(ticks);
        *out++ = callbacks;
        *out++ = mapTrace;
        *out++ = which == 4 ? VRC24::CycleCount : which == 6 ? VRC6::CycleCount : VRC7::CycleCount;
        *out++ = which == 4 ? VRC24::IRQCount : which == 6 ? VRC6::IRQCount : VRC7::IRQCount;
    }
}
"""


def main():
    with TemporaryDirectory() as tmp:
        kernels = [build(Path(tmp), portable, lambda: source(previous))
                   for portable, previous in ((True, False), (False, True), (False, False))]
    cases = 0
    for board, mode, count, latch, ticks in product((4, 6, 7), (0, 1, 4), (0, 1, 254, 255, 511),
                                                   (0, 127, 254, 255), (0, 1, 3, 7, 512, 1025)):
        phase = (0, 340, 1, 0, 7, 336)[cases % 6]
        traces = []
        for k in (kernels[0], kernels[2]):
            invoke(k, "initIrq", [board, mode, phase, count, latch], {}, False)
            traces.append(invoke(k, "traceIrq", [DST, ticks], {DST: bytes(256)}, False)[0])
        assert traces[0] == traces[1], (board, mode, phase, count, latch, ticks)
        cases += 1
    print(f"PASS {cases} VRC IRQ traces with repeated reloads and callback state.")
    rom = rom_for("bd 00 90 9d 00 02 e8 d0 f7")
    for board in (4, 6, 7):
        for mode, latch in ((1, 127), (4, 0), (4, 127), (4, 252), (4, 255)):
            results = []
            for k in kernels:
                invoke(k, "mapPages", [SRC], {SRC: rom}, False)
                invoke(k, "start", [SRC, 0], {SRC: rom}, False)
                invoke(k, "initIrq", [board, mode, 0, 0, latch], {}, False)
                state = {DST: bytes(2048+64*64), SRC: rom}
                snapshots = []
                total = 0
                for first in range(0, 262, 64):
                    state, count = invoke(k, "frame", [DST, first], state, True)
                    snapshots.append(bytes(state[DST]))
                    total += count
                results.append((snapshots, total))
            assert results[0][0] == results[1][0] == results[2][0], (board, mode, latch)
            print(f"VRC{board} mode {mode} latch {latch}, CPU frame C++/previous/PPC:",
                  *(r[1] for r in results))


if __name__ == "__main__":
    main()
