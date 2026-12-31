"""Compare the core's mapped DMA path and bus timing against portable VBA."""
from pathlib import Path
import random
from tempfile import TemporaryDirectory

from unicorn import UC_HOOK_BLOCK
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_LR, UC_PPC_REG_PC
from gba_gb_render import GBA, GUARD, INPUT, OUT, STACK, STOP, build_renderer


def dma_source():
    core = (GBA / "vba/gba/GBA.cpp").read_text()
    mem = (GBA / "vba/gba/GBAinline.h").read_text()
    return """
#include <stddef.h>
#include "vba/common/Port.h"
#include "broadway.h"
namespace PREF {
#define LIKELY(x) __builtin_expect(!!(x),1)
#define UNLIKELY(x) __builtin_expect(!!(x),0)
#define CORVETTE 0x435641
#define FALLBACK_UNREADABLE_32() __builtin_trap()
#define FALLBACK_UNREADABLE_16() __builtin_trap()
#define JIT_RECORD_MEMORY_WRITE(...)
#define JIT_SMC_GUARD(a,p) do { if ((p)==2 || (p)==3) ++smc; } while (0)
unsigned smc, hooks;
u8 *workRAM=(u8*)0x400000, *internalRAM=(u8*)0x440000, *paletteRAM=(u8*)0x450000;
u8 *vram=(u8*)0x460000, *oam=(u8*)0x480000, *rom=(u8*)0x500000;
u8 *bios, *ioMem, biosProtected[4], ioReadable[1024];
struct GBAReadPageTable { u8 *readPages[256]; u32 readMasks[256]; };
struct { u32 I; } reg[16];
bool cpuDmaHack, cpuSramEnabled, cpuFlashEnabled, cpuEEPROMEnabled, cpuEEPROMSensorEnabled;
bool eepromInUse, timer0On, timer1On, timer2On, timer3On;
u32 cpuDmaLast, RomIdCode;
int cpuDmaCount, cpuDmaTicksToUpdate, cpuTotalTicks;
int timer0Ticks, timer1Ticks, timer2Ticks, timer3Ticks;
int timer0ClockReload, timer1ClockReload, timer2ClockReload, timer3ClockReload;
u16 TM1CNT, TM2CNT, TM3CNT, DISPCNT;
""" + core[core.index("u8 memoryWait[16]"):core.index("// The videoMemoryWait constants")] + """
u16 rtcRead(u32 a) { ++hooks; return a ^ 0xdead; }
bool rtcWrite(u32, u32) { ++hooks; return true; }
void CPUUpdateRegister(u32 a, u32 v) { hooks = hooks*17 + a + v; }
void eepromWrite(u32,u32) { __builtin_trap(); }
u32 eepromRead(u32) { __builtin_trap(); }
u32 flashRead(u32) { __builtin_trap(); }
u32 systemGetSensorX() { __builtin_trap(); }
u32 systemGetSensorY() { __builtin_trap(); }
void (*cpuSaveGameFunc)(u32,u8);
""" + core[core.index("GBAReadPageTable gbaReadTable;"):core.index("void CPUInit(const char *, bool)")] + """
""" + mem[mem.index("static inline u32 CPUReadMemory("):mem.index("static inline s16 CPUReadHalfWordSigned")] + """
""" + mem[mem.index("static inline void CPUWriteMemory("):mem.index("static inline void CPUWriteByte(")] + """
""" + core[core.index("#if defined(AG_VBA_PPC) && !defined(VBAGX_DEBUG)", core.index("void CPUCompareVCOUNT()")):
           core.index("// WII OPTIMIZATION: Template unrolling for CPUCheckDMA")]


def build(folder):
    code = dma_source() + """
extern "C" void PREF_init() {
    GBA_InitMemoryPages();
    for (unsigned i=0;i<16;++i) {
        memoryWait[i]=i+1; memoryWait32[i]=i+2;
        memoryWaitSeq[i]=i+3; memoryWaitSeq32[i]=i+4;
    }
    reg[15].I=0x08000000;
    RomIdCode=CORVETTE;
    DISPCNT=3;
}
extern "C" void PREF_draw(u32 s, u32 d, u32 si, u32 di, u32 n, u32 wide) {
    cpuDmaLast = 0xdeadbeef;
    cpuDmaTicksToUpdate = 42;
    hooks = smc = 0;
    doDMA(s, d, si, di, n, wide);
    u32 *out = (u32*)0x300000;
    out[0]=s; out[1]=d; out[2]=cpuDmaLast; out[3]=cpuDmaCount;
    out[4]=cpuDmaTicksToUpdate; out[5]=cpuDmaHack; out[6]=hooks; out[7]=smc;
}
}
"""
    return build_renderer(folder, code, "video")


def main():
    with TemporaryDirectory() as tmp:
        cpu, symbols = build(Path(tmp))
    rng = random.Random(773)
    data = rng.randbytes(0x81000)
    cpu.mem_write(0x500000, rng.randbytes(0x40000))
    cpu.mem_map(0x1500000, 0x40000)
    cpu.mem_write(0x1500000, rng.randbytes(0x40000))
    count = 0
    fast = False

    def tick(uc, addr, size, user):
        nonlocal count, fast
        count += size // 4
        fast |= addr in fast_addresses

    fast_addresses = {symbols["ag_gba_dma_words"], symbols["ag_gba_dma_halves"]}
    cpu.hook_add(UC_HOOK_BLOCK, tick)

    def run(name, args=()):
        cpu.reg_write(UC_PPC_REG_0 + 1, STACK)
        cpu.reg_write(UC_PPC_REG_LR, STOP)
        for i, v in enumerate(args):
            cpu.reg_write(UC_PPC_REG_0 + 3 + i, v & 0xffffffff)
        cpu.emu_start(symbols[name], STOP, timeout=10000000)
        assert cpu.reg_read(UC_PPC_REG_PC) == STOP

    run("ref_init")
    run("ppc_init")
    cases = 0

    def compare(s, d, si, di, n, wide, use_fast, label=""):
        nonlocal count, fast, cases
        args = (s, d, si, di, n, wide)
        for variant in ("ref_draw", "ppc_draw"):
            cpu.mem_write(INPUT-32, GUARD + data + GUARD)
            cpu.mem_write(OUT, bytes(32))
            count = 0
            fast = False
            run(variant, args)
            result = cpu.mem_read(OUT, 32), cpu.mem_read(INPUT-32, len(data)+64)
            if variant == "ref_draw":
                expected, baseline = result, count
            else:
                assert fast == use_fast, (args, fast)
                assert expected == result, (args, expected[0].hex(), result[0].hex())
                if label:
                    print(label, "portable", baseline, "PPC", count, flush=True)
        cases += 1

    for wide in (0, 1):
        for si in (0, 4):
            for source in (0x02000000, 0x03000010, 0x08001000, 0x09000100):
                for dest in (0x05000000, 0x0600fe00, 0x07000000):
                    for n in (*range(1, 18), 31, 63, 255, 256):
                        compare(source+rng.randrange(4), dest+rng.randrange(4), si, 4, n, wide, n >= 8)
        for src, dst, si, di in (
                (0x0203fff8, 0x06000000, 4, 4), (0x03007ff8, 0x06000000, 4, 4),
                (0x02000000, 0x050003fc, 4, 4), (0x02000000, 0x070003fc, 4, 4),
                (0x02000000, 0x06017ff8, 4, 4), (0x02000000, 0x02000004, 4, 4),
                (0x07000000, 0x07000004, 4, 4), (0x06000000, 0x06000004, 4, 4),
                (0x02000100, 0x040000a0, 4, 0), (0x02000000, 0x03000000, 4, 4),
                (0x00000000, 0x06000000, 4, 4), (0x080000c0, 0x06000000, 4, 4),
                (0x02000100, 0x06000100, -4, 4), (0x02000100, 0x06000100, 4, -4),
                (0x02000100, 0x06000100, 4, 0)):
            compare(src, dst, si, di, 17, wide, False)
    compare(0x02000000, 0x040000a0, 4, 0, 4, 1, False, "audio FIFO")
    compare(0x02000000, 0x06000000, 4, 4, 1, 0, False, "single halfword")
    compare(0x02000000, 0x06000000, 4, 4, 8, 0, True, "eight halfwords")
    compare(0x02000000, 0x07000000, 4, 4, 256, 1, True, "1 KiB OAM")
    compare(0x08001000, 0x05000000, 4, 4, 512, 0, True, "1 KiB palette")
    compare(0x02000000, 0x06000000, 4, 4, 19200, 1, True, "240x160 image")
    compare(0x03000000, 0x06000000, 0, 4, 24576, 1, True, "96 KiB fill")
    compare(0x02000000, 0x06000000, 4, 4, 0, 1, True, "zero count 32-bit")
    compare(0x02000000, 0x06000000, 4, 4, 0, 0, False, "zero count 16-bit")
    print("PASS", cases, "DMA transfers, open bus, memory, hooks, addresses and wait states")


if __name__ == "__main__":
    main()
