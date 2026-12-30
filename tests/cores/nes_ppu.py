"""Old FCEUX PPU $2007 reads and writes, including hook-visible state."""
from pathlib import Path
import random
import tempfile

from unicorn.ppc_const import UC_PPC_REG_0
from nes_engine import NES, DST, SRC, build, invoke


def source():
    ppu = (NES / "fceultra/ppu.cpp").read_text()
    defs = "\n".join(line for line in ppu.splitlines() if line.startswith((
        "#define INC32", "#define SpriteON", "#define ScreenON", "#define GRAYSCALE",
        "#define READUPAL(", "#define READPAL(")))
    ports = ppu[ppu.index("#if NES_BROADWAY\n// Fixed addresses"):ppu.index("static DECLFR(A2007)")]
    read = ppu.split("//OLDPPU\n")[1].split("static DECLFW(B2000)")[0]
    write = ppu.split("static DECLFW(B2007)")[1].split("static DECLFW(B4014)")[0]
    write = write.split("RefreshAddr = ppur.get_2007access();")[1].split("} else {", 1)[1]
    hit = ppu[ppu.index("static int32 sphitx;"):ppu.index("//spork the world")]
    scroll = ppu[ppu.index("static INLINE void Fixit2(void) {"):ppu.index("void MMC5_hb(int);")]
    return """
#include "kernels.h"
typedef uint8_t uint8;
typedef uint32_t uint32;
""" + defs + """
uint8 *VPage[8], *vnapage[4], PALRAM[32], UPALRAM[3], PPUGenLatch, VRAMBuffer, PPU[4];
uint8 PPUCHRRAM, PPUNTARAM, qtaintramreg, QTAINTRAM[2048];
uint32 RefreshAddr, hooks[8], calls, lineChange;
int scanline, QTAIHack, debug_loggingCD, fceuindbg, LogAddress, MMC5Hack;
int newppu = 0;
void (*PPU_hook)(uint32);
static void hook(uint32 a) {
    hooks[calls++] = a;
    hooks[calls++] = RefreshAddr;
    hooks[calls++] = (PPUGenLatch << 8) | VRAMBuffer;
    if (a < 8192) VPage[a>>10] = VPage[0] + 1;
}
static int GetCHRAddress(uint32 a) { return a; }
static uint8 *MMC5BGVRAMADR(uint32 a) { return VPage[0]+a; }
static void FCEUPPU_LineUpdate() { RefreshAddr += lineChange; }
extern "C" void setup(uint8 *memory, uint32 addr, uint32 flags, int line, uint32 masks,
                      uint32 qt, uint32 delta) {
    for (int i=0; i<8; i++) VPage[i] = memory;
    for (int i=0; i<4; i++) vnapage[i] = memory + 8192 + 1024*(3-i);
    for (int i=0; i<32; i++) PALRAM[i] = memory[12288+i];
    for (int i=0; i<3; i++) UPALRAM[i] = memory[12320+i];
    PPUGenLatch = 0x91; VRAMBuffer = 0x42;
    RefreshAddr = addr; PPU[0] = flags >> 8; PPU[1] = flags;
    PPUCHRRAM = masks; PPUNTARAM = masks >> 8; scanline = line;
    QTAIHack = qt >> 8; qtaintramreg = qt;
    debug_loggingCD = flags & 0x10000; fceuindbg = flags & 0x20000;
    PPU_hook = flags & 0x40000 ? hook : nullptr;
    calls = 0; lineChange = delta; LogAddress = -1;
}
""" + ports + """
extern "C" uint8 read_port() {
    uint8 ret;
    uint32 tmp = RefreshAddr & 0x3fff;
    {
""" + read + """
extern "C" void write_port(uint8 V) {
    uint32 tmp = RefreshAddr & 0x3fff;
    {
""" + write + """
typedef int32_t int32;
#define INLINE inline
#define PPU_status PPU[2]
uint32 TempAddr;
static uint8 *Plinef;
""" + hit + scroll + """
extern "C" void fix(uint32 *out, uint32 start, uint32 tmp, int mode) {
    PPU[1]=mode;
    for (uint32 i=0; i<4096; i++) {
        RefreshAddr=start+i;
        TempAddr=tmp^i;
        Fixit1();
        *out++=RefreshAddr;
        Fixit2();
        *out++=RefreshAddr;
    }
}
extern "C" void hits(uint32 *out, uint8 *line, int pos, int p) {
    Plinef=line;
    for (int m=0; m<256; m++) {
        PPU_status=0x80;
        sphitx=pos;
        sphitdata=m;
        CheckSpriteHit(p);
        *out++=sphitx | PPU_status << 16;
    }
}
"""


def main():
    rng = random.Random(2007)
    with tempfile.TemporaryDirectory() as tmp:
        builds = [build(Path(tmp), portable, source, "read_port", "video.S", "nes_ppu_read")
                  for portable in (True, False)]
        def compare(name, args, data, count=False):
            ref, asm = [invoke(b, name, args, data, count) for b in builds]
            assert ref[0] == asm[0], (name, args)
            if count:
                print(f"NES {name} C++ {ref[1]}, PPC {asm[1]}")

        for mode in (0, 8, 16, 24):
            for start in [*range(0, 65536, 4096), 0xfffff000]:
                compare("fix", [DST,start,rng.getrandbits(32),mode], {DST: bytes(32768)},
                        mode == 8 and start in (0, 0x7000))
        for pos in (0, 1, 7, 127, 247, 248, 254, 255, 256):
            for p in (0, 16 + pos, 17 + pos, 23 + pos, 272):
                for line in (bytes(264), b"\x40"*264, rng.randbytes(264)):
                    compare("hits", [DST,SRC,pos,p], {DST: bytes(1024), SRC: line},
                            pos == 127 and p == 272)
        memory = rng.randbytes(12353)
        variables = dict(PALRAM=32, UPALRAM=3, PPUGenLatch=1, VRAMBuffer=1,
                         RefreshAddr=4, hooks=32, calls=4, LogAddress=4, QTAINTRAM=2048)

        def check(fn, addr, flags=0, line=0, masks=0xfff, qt=0, delta=0, label=""):
            results, counts = [], []
            args = [rng.randrange(256)] if fn == "write_port" else []
            for state in builds:
                cpu, symbols = state
                invoke(state, "setup", [DST, addr, flags, line, masks, qt, delta], {DST: memory}, False)
                _, count = invoke(state, fn, args, {}, bool(label))
                counts.append(count)
                out = {name: cpu.mem_read(symbols[name], size) for name, size in variables.items()}
                out["memory"] = cpu.mem_read(DST-32, len(memory)+64)
                if not args:
                    out["return"] = cpu.reg_read(UC_PPC_REG_0+3)
                results.append(out)
            for key in results[0]:
                assert results[0][key] == results[1][key], (fn, hex(addr), hex(flags), key)
            if label:
                print(f"NES {fn} {label}: C++ {counts[0]}, PPC {counts[1]}")

        for fn in ("read_port", "write_port"):
            for addr, label in ((0x1143, "CHR"), (0x2523, "name"), (0x3f02, "colour"),
                                (0x3f10, "mirror"), (0x3f08, "unused")):
                check(fn, addr, label=label)
            for addr in [*range(0, 16384, 1024), *range(0x3f00, 0x4000), 0x1fff, 0x3eff, 0xffffffff]:
                for flags in (0, 0x419, 0x40000):
                    check(fn, addr, flags, rng.choice([0, 239, 240]), rng.randrange(4096))
        for row in range(32):
            for fine in range(8):
                check("read_port", (fine << 12) | (row << 5) | 31, 8, 239)
        for flags in (0, 0x10000, 0x20000, 0x40000, 0x70000):
            for addr in (0, 0x1ff0, 0x2354, 0x3f00, 0x3f1b):
                check("read_port", addr, flags | 0x410, 56, delta=0x1234)
        for reg in range(16):
            for addr in range(0x2000, 0x3f00, 73):
                check("write_port", addr, 0x400, masks=0, qt=0x100 | reg)

        def debugger():
            return "#define FCEUDEF_DEBUGGER\n" + source()

        builds = [build(Path(tmp), portable, debugger, "read_port", "video.S", "nes_ppu_read")
                  for portable in (True, False)]
        for flags in (0, 0x20000, 0x70000):
            for addr in (0x1234, 0x3e55, 0x3f00, 0x3f08, 0x3f1e):
                check("read_port", addr, flags | 0x411, 87, delta=32)


if __name__ == "__main__":
    main()
