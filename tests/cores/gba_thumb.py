"""Exercise real Thumb interpreter dispatch inside the GBA display/DMA loop.

This deliberately measures interpreter execution, excluding native JIT
traces, system firmware, audio synthesis and host frame pacing.
"""
from pathlib import Path
import random
import struct
from tempfile import TemporaryDirectory

from unicorn import UC_HOOK_BLOCK
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_LR, UC_PPC_REG_PC
from gba_frame import frame_source
from gba_gb_render import CODE, GBA, GUARD, INPUT, OUT, STACK, STOP, build_renderer


def build(folder):
    root = GBA / "vba/gba"
    mem = (root / "GBAinline.h").read_text()
    cpu = (root / "GBAcpu.h").read_text()
    thumb = (root / "GBA-thumb.cpp").read_text()
    header = (root / "GBA.h").read_text()
    source = """
#define VBA_JIT 0
#define INSN_REGPARM
#define PROFILER_INC(...)
#define PROFILER_START_TIMER(...)
#define PROFILER_DECLARE_BAILOUT_FLAG(...)
#define PROFILER_CLEAR_BAILOUT_FLAG(...)
#define PROFILER_ADD_TIME(...)
#define JIT_LOG_STATE_CPP(...)
#define JIT_LOG_FALLBACK(...)
#define FALLBACK_UNREADABLE_8() __builtin_trap()
u32 armNextPC, busPrefetchCount, cpuPrefetch[2], saveType;
u8 cpuBitsSet[256], cpuLowestBitSet[256];
bool busPrefetch, busPrefetchEnable, cheatsEnabled;
const u32 objTilesAddress[] = {0x10000,0x14000,0x14000};
CPUFlags gbaFlags;
memoryMap map[256];
void cpuMasterCodeCheck() { __builtin_trap(); }
void CPUSoftwareInterrupt(int) { __builtin_trap(); }
void CPUUndefinedException() { __builtin_trap(); }
void soundEvent(u32,u8) { __builtin_trap(); }
""" + mem[mem.index("#define CPUReadByteQuick"):mem.index("static inline u32 CPUReadOpenBus")] + """
""" + mem[mem.index("static inline s16 CPUReadHalfWordSigned"):mem.index("static inline void CPUWriteMemory")] + """
""" + mem[mem.index("static inline void CPUWriteByte"):mem.rindex("#endif")] + """
""" + cpu[cpu.index("#define GBA_DCBT"):cpu.index("extern int SWITicks")] + """
""" + cpu[cpu.index("// Waitstates when accessing data"):cpu.index("// Emulates the Cheat System")] + """
""" + thumb[thumb.index("static int clockTicks;"):] + """
extern "C" void PREF_alu(u32 seed) {
    static const u32 boundaries[] = {0, 1, 0x7fffffff, 0x80000000, 0xfffffffe, 0xffffffff, 32, 64};
    u32 *p = (u32*)0x300000;
    for (unsigned op=0x1800; op<0x4600; ++op) {
        if (op >= 0x4000 && op < 0x4080) continue;
        if (op >= 0x4200 && op < 0x4240) continue;
        if (op >= 0x4300 && op < 0x4500) continue;
        for (int r=0;r<16;++r) {
            reg[r].I = seed < 8 ? boundaries[(r+seed)&7] : (op*0x1f1f1f1fu + seed) * (2*r+1);
        }
        if ((op >= 0x4080 && op < 0x4140) || (op >= 0x41c0 && op < 0x4200))
            reg[(op>>3)&7].B.B0 = (op & 63) + 64*(seed & 3);
        armNextPC = 0x08000000;
        busPrefetchCount = seed & 3;
        clockTicks = 0;
        gbaFlags.C = seed & 1;
        gbaFlags.V = (seed >> 1) & 1;
        gbaFlags.N = gbaFlags.Z = 0;
        thumbInsnTable[op>>6](op);
        for (int r=0;r<16;++r) *p++ = reg[r].I;
        *p++=gbaFlags.N; *p++=gbaFlags.Z; *p++=gbaFlags.C; *p++=gbaFlags.V;
        *p++=clockTicks; *p++=busPrefetchCount;
    }
}
"""
    init = """
    armState=false;
    map[8]={rom,0x1ffffff};
    map[2]={workRAM,0x3ffff};
    map[3]={internalRAM,0x7fff};
    armNextPC=0x08000000;
    reg[15].I=armNextPC+2;
    reg[13].I=0x03007ff0;
    reg[0].I=0x06000000;
    reg[1].I=0;
    reg[2].I=0x02000000;
    reg[3].I=0x7fffffff;
    reg[4].I=0x7c1f;
    reg[5].I=0x10001;
    reg[6].I=0x02000100;
    reg[7].I=0x10203040;
    for (int i=0; i<256; ++i) cpuBitsSet[i]=__builtin_popcount(i);
    THUMB_PREFETCH;
    busPrefetchEnable=timers;
"""
    save = """
    u32 *p=(u32*)0x331000;
    for (int i=0;i<16;++i) *p++=reg[i].I;
    *p++=gbaFlags.N; *p++=gbaFlags.Z; *p++=gbaFlags.C; *p++=gbaFlags.V;
    *p++=armNextPC; *p++=cpuPrefetch[0]; *p++=cpuPrefetch[1];
    *p++=busPrefetchCount; *p++=cpuTotalTicks; *p++=thumbOpcodeCount;
"""
    code = frame_source(source, init, save)
    types = header[header.index("typedef struct {"):header.index("extern memoryMap map")]
    types = types[:types.index("typedef struct __attribute__")] + types[types.index("typedef union"):]
    code = code.replace("struct { u32 I; } reg[16];", types + " reg_pair reg[45];")
    return build_renderer(folder, code, "video affine objects")


def main():
    with TemporaryDirectory() as tmp:
        cpu, symbols = build(Path(tmp))
    rng = random.Random(396)
    image = bytes(cpu.mem_read(CODE, STOP - CODE))
    cases = 0x2800 + 0x180 + 0xc0 + 0x100
    for seed in range(12):
        for variant in ("ref_alu", "ppc_alu"):
            cpu.reg_write(UC_PPC_REG_0+1, STACK)
            cpu.reg_write(UC_PPC_REG_0+3, seed)
            cpu.reg_write(UC_PPC_REG_LR, STOP)
            cpu.mem_write(OUT, bytes(cases * 88))
            cpu.emu_start(symbols[variant], STOP, timeout=5000000)
            assert cpu.reg_read(UC_PPC_REG_PC) == STOP
            result = cpu.mem_read(OUT, cases * 88)
            if variant == "ref_alu":
                expected = result
            else:
                assert result == expected, (seed, next(i//88 for i,(x,y) in
                                                       enumerate(zip(expected,result)) if x != y))
    print("PASS", cases * 12, "Thumb encodings and states, all shift counts, flags and cycles")
    memory = bytearray(rng.randbytes(0x81000))
    for i in range(128):
        struct.pack_into("<4H", memory, 0x80000 + i*8, i*11 % 160,
                         0x4000 | (i*13 % 240), 512 + (i*4 % 480), 0)
    cpu.mem_write(0x600000, rng.randbytes(0x20000))
    count = 0

    def block(uc, addr, size, user):
        nonlocal count
        count += size // 4

    cpu.hook_add(UC_HOOK_BLOCK, block)
    cpu.ctl_flush_tb()
    # Read a scanline of halfwords from WRAM, accumulate color, then
    # paint a strip in Mode 3. The 120-pixel loop branches at each edge.
    paint = [0x5a55, 0x1964, 0x5244, 0x3102, 0x29f0, 0xd1f9, 0x2100]
    # Exercise carry propagation, wrapping, shifts and mixed compare/update.
    math = [0x191b, 0x415d, 0x3b01, 0x406f, 0x1aff, 0x41a5, 0x2b20, 0x3401]
    stack = [0xb438, 0x00ec, 0x409f, 0xbc38, 0x3301, 0x3c01, 0x429c]
    for label, body, args in (("math", math, (0,0,0,0)), ("stack", stack, (0,0,0,0)),
                              ("paint", paint, (1,0,0,0)), ("paint+DMA", paint, (1,1,1,1))):
        program = body + [0xe000 | ((-len(body)-2) & 0x7ff)]
        cpu.mem_write(0x500000, struct.pack(f"<{len(program)}H", *program))
        for variant in ("ref_draw", "ppc_draw"):
            cpu.mem_write(CODE, image)
            cpu.mem_write(INPUT, bytes(memory))
            cpu.mem_write(OUT-32, GUARD + bytes(0x32000))
            cpu.reg_write(UC_PPC_REG_0 + 1, STACK)
            cpu.reg_write(UC_PPC_REG_LR, STOP)
            for i, value in enumerate(args):
                cpu.reg_write(UC_PPC_REG_0 + 3 + i, value)
            count = 0
            cpu.emu_start(symbols[variant], STOP, timeout=45000000)
            assert cpu.reg_read(UC_PPC_REG_PC) == STOP
            state = struct.unpack(">35I", cpu.mem_read(OUT+0x30000, 140))
            registers = struct.unpack(">26I", cpu.mem_read(OUT+0x31000, 104))
            assert state[:2] == (2, 2*args[0]) and registers[-1] > 0, (state, registers)
            assert 0x08000000 <= registers[20] < 0x08000000 + 2*len(program), registers
            if label.startswith("paint"):
                assert cpu.mem_read(INPUT+0x60000, 240) != memory[0x60000:0x600f0]
            assert cpu.mem_read(OUT-32, 32) == GUARD
            result = state, registers, cpu.mem_read(OUT, 0x32000), cpu.mem_read(INPUT, len(memory))
            if variant == "ref_draw":
                expected, baseline = result, count
            else:
                assert result == expected, (label, state, registers, expected[:2])
                print(label, baseline, count, f"{100*(1-count/baseline):.2f}%", flush=True)


if __name__ == "__main__":
    main()
