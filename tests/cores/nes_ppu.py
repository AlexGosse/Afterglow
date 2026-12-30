"""Old FCEUX PPU $2007 reads and writes, including hook-visible state."""
from pathlib import Path
import random
import tempfile

from unicorn.ppc_const import UC_PPC_REG_0
from nes_engine import NES, DST, build, invoke


def source():
    ppu = (NES / "fceultra/ppu.cpp").read_text()
    defs = "\n".join(line for line in ppu.splitlines() if line.startswith((
        "#define INC32", "#define SpriteON", "#define ScreenON", "#define GRAYSCALE",
        "#define READUPAL(", "#define READPAL(")))
    ports = ppu[ppu.index("#if NES_BROADWAY\n// Fixed addresses"):ppu.index("static DECLFR(A2007)")]
    read = ppu.split("//OLDPPU\n")[1].split("static DECLFW(B2000)")[0]
    write = ppu.split("static DECLFW(B2007)")[1].split("static DECLFW(B4014)")[0]
    write = write.split("RefreshAddr = ppur.get_2007access();")[1].split("} else {", 1)[1]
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
""" + write


def main():
    rng = random.Random(2007)
    with tempfile.TemporaryDirectory() as tmp:
        builds = [build(Path(tmp), portable, source, "read_port", "video.S", "nes_ppu_read")
                  for portable in (True, False)]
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
