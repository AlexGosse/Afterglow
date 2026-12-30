"""Check the SNES DMA scheduler, HDMA channels and destination ports on PPC."""
from pathlib import Path
from random import Random
from struct import unpack
from tempfile import TemporaryDirectory

from snes_color import SNES, build_ppu, run

WRAPPER = """
#include "ag.h"
#include "sys.c"
#include "ppu.c"
static void cpu_reset(Cpu *c) {}
static bool chip_there(U32 a) { return false; }
static U32 chip_read(U32 a) { return 0; }
static void chip_write(U32 a, U32 b) {}
static U32 apu_read(U32 a) { return 0; }
static void apu_write(U32 a, U32 b) {}
void *memcpy(void *d, const void *s, size_t n) {
    for (size_t i = 0; i < n; ++i) ((U8 *)d)[i] = ((const U8 *)s)[i];
    return d;
}
void *memset(void *d, int v, size_t n) {
    for (size_t i = 0; i < n; ++i) ((U8 *)d)[i] = v;
    return d;
}
static U32 sizes[] = {sizeof S, sizeof P, sizeof V.pal};
void *inputs[] = { &S, &P, V.pal, sizes };
void transfer(U32 *out, U32 mask, U32 mode, U32 port, U32 n, U32 src, U32 dst, U32 budget)
{
    cart.lines = 262;
    S.irqAt = ~0u;
    S.vblank = !(dst & (1 << 20));
    C.at = 536;
    C.left = budget;
    for (int i = 0; i < 16; i++)
        C.rd[1008+i] = C.wr[1008+i] = S.wram + i*8192;
    S.wramAt = dst & 0x1ffff;
    V.sprites = V.windows = false;
    P.vaddr = dst;
    P.cgAt = dst;
    P.cgSecond = dst >> 17 & 1;
    P.cgLow = 123;
    P.oamAt = dst & 1023;
    ppu_write(0x15, ((dst & (1 << 21)) ? 0 : 0x80) | (dst >> 18 & 3) | (dst >> 20 & 12));
    if (!mask) {
        S.hdmaOn = dst >> 24 & 1;
        Dma *d = &S.dma[0];
        d->mode = mode;
        d->b = port;
        d->size = n;
        d->abank = 0x7e;
        d->aaddr = src;
        dma_start(1);
    } else {
        S.hdmaOn = mask;
        for (int i = 0; i < 8; i++) {
            Dma *d = &S.dma[i];
            d->mode = mode;
            d->b = port;
            d->abank = 0x7e;
            d->ibank = 0x7f;
            d->aaddr = (U16)(src + i*128);
        }
        hdma_begin();
        for (U32 j = 0; j < n; j++)
            hdma_run();
    }
    out[0] = C.left;
    out[1] = C.at;
    out[2] = V.sprites;
    out[3] = V.windows;
}
"""


def main():
    sources = (SNES / "engine.mk").read_text().split("snes_SRC :=", 1)[1].splitlines()[0]
    asm = " ".join(s for s in sources.split() if s.endswith(".S"))
    with TemporaryDirectory() as tmp:
        kernels = [build_ppu(Path(tmp), portable, WRAPPER, asm, ("transfer",), "ag_dma_fill")
                   for portable in (True, False)]
    cpu, _, ptrs = kernels[0]
    size, ppu, pal = unpack(">III", cpu.mem_read(ptrs[3], 12))
    ram = bytearray(Random(65816).randbytes(131072))
    cases = 0

    def check(*args, label=None):
        nonlocal cases
        inputs = (bytes(ram) + bytes(size - len(ram)), bytes(ppu), bytes(pal))
        ref, fast = [run(k, "transfer", args, bytes(16), inputs, bool(label), (0, 1, 2))
                     for k in kernels]
        assert ref[0] == fast[0], (args, next(i for i, (a, b) in enumerate(zip(ref[0], fast[0])) if a != b))
        if label:
            print(f"SNES {label}, C {ref[1]}, PPC {fast[1]} instructions")
            if args[0] == 0:
                assert fast[1] < ref[1]
        cases += 1

    for mode, port in ((8, 0x80), (10, 0x80), (14, 0x80), (1, 0x18), (0, 0x22),
                       (2, 0x22), (0, 4), (0x80, 0x80), (16, 0x80)):
        for n in (1, 2, 3, 4, 5, 7, 8, 15, 64, 257, 544):
            for j, dst in enumerate((0, 0x1fffd, 0x600ff, 0xbfffe)):
                check(0, mode, port, n, (0, 8191, 65533, 123)[j], dst, (536, 27, 33, 80)[j])
        check(0, mode, port, 512, 128, 1024, 536,
              label=f"DMA mode {mode} port {port:02x} 512 bytes" if mode in (8, 1, 0) else None)
        check(0, mode, port, 128, 128, 0x1100000, 32)  # HDMA takes over on the event.
    for config in (0, 0x100000, 0x200000, 0x400000, 0x800000, 0xc00000):
        for dst in (0x7ffe, 0x7fff, 0x4ffff, 0x8ffff):
            for cut in (32, 40, 48):
                check(0, 1, 0x18, 128, 128, dst | config, cut)

    ram[1024:1536] = bytes(512)
    check(0, 0, 4, 512, 1024, 0, 536)  # No change to OAM, sprite cache stays valid.
    ram[1535] = 1
    check(0, 0, 4, 512, 1024, 0, 536)
    for mask in (1, 128, 0x42, 0xa5, 255):
        for mode in range(8):
            for flags in (0, 0x40, 0x80):
                src = 8190
                length = (1, 2, 2, 4, 4, 4, 2, 4)[mode]
                for i in range(8):
                    start = src + 128*i
                    ram[start:start+3] = bytes((0x83, 0xff, 0xff))
                    ram[start + 1 + (2 if flags == 0x40 else length*3)] = 0
                check(mask, mode | flags, 0x0d, 5, src, 0, 536)
        ram[0:1024:128] = bytes([0x9f])*8
        check(mask, 2, 0x0f, 24, 0, 0, 536, label=f"HDMA mask {mask:02x} 24 lines")
    print(f"PASS {cases} SNES DMA and HDMA comparisons")


if __name__ == "__main__":
    main()
