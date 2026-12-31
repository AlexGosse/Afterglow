"""Replay PPU/IRQ collisions and DMA overshoot in the real SNES event loop."""
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from snes_color import SNES, build_ppu, run

HARNESS = """
#include "ag.h"
SCHEDULER
#ifdef PPC_SCHEDULE
U32 timing;
void *inputs[] = {&timing};
#else
void *inputs[] = {&S};
#endif
static U32 *trace;
static void mark(U32 id)
{
    *trace++ = id;
    *trace++ = S.line;
    *trace++ = S.phase;
    *trace++ = now();
    *trace++ = S.irqAt;
    *trace++ = C.irq | (C.nmi << 8) | (S.inIrq << 16) | (S.vblank << 24);
}
static bool ppu_overscan(void) { return false; }
static bool ppu_interlace(void) { return false; }
static bool ppu_oddField(void) { return false; }
static void ppu_line(U32 line) { mark(1); }
static void ppu_frame(void) { mark(2); }
static void ppu_vblank(void) { mark(3); }
static void hdma_run(void) { mark(4); C.left -= 83; }
static void hdma_begin(void) { mark(5); C.left -= 17; }
void advance(U32 *out, U32 phase, U32 t, U32 irq, U32 line, U32 flags)
{
    trace = out;
    S.line = line;
    S.phase = phase;
    S.frame = S.clock = 0;
    S.irqAt = irq;
    S.nmitimen = flags;
    S.htime = 19;
    S.vtime = line + 1;
    S.hdmaOn = flags & 1;
    S.hdmaBegin = S.inNmi = S.inIrq = 0;
    S.vblank = line >= 225;
    C.nmi = C.irq = 0;
    cart.frameDone = false;
    cart.lines = 262;
    C.at = phaseAt[phase];
    C.left = (I32)(C.at - t);
    events();
    mark(6);
    *trace++ = C.at;
    *trace++ = C.left;
    *trace++ = S.frame;
    *trace++ = S.clock;
    *trace++ = cart.frameDone;
}
"""


def main():
    system = (SNES / "sys.c").read_text()
    scheduler = system[system.index("#define LINE"):system.index("/* ---", system.index("static void events("))]
    with TemporaryDirectory() as tmp:
        kernels = [build_ppu(Path(tmp), portable, HARNESS.replace("SCHEDULER", scheduler),
                             "", ("advance",), "timing") for portable in (True, False)]
    tests = 0
    for phase, at in enumerate((536, 1104, 1364)):
        for args in product((phase,), (0, at-1, at, at+1, 1365, 4222),
                            (0, at-1, at, at+1, 0xffffffff), (1, 224, 261), (0, 0x91, 0xb1, 0x21)):
            ref, native = [run(kernel, "advance", args, bytes(1024), (), False)[0] for kernel in kernels]
            assert ref == native, args
            tests += 1
    print(f"PASS: {tests} SNES event traces including IRQ ties, HDMA, VBlank and frame rollover.")


if __name__ == "__main__":
    main()
