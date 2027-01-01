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
from gba_gb_render import CODE, GBA, GUARD, INPUT, OUT, STACK, build_renderer

STOP = OUT - 4096  # The combined ARM interpreters exceed 1 MiB.


def build_interpreter(folder, arm_test=None):
    root = GBA / "vba/gba"
    mem = (root / "GBAinline.h").read_text()
    cpu = (root / "GBAcpu.h").read_text()
    guest = (root / ("GBA-arm.cpp" if arm_test else "GBA-thumb.cpp")).read_text()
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
void cpuMasterCodeCheck() { hooks = hooks * 31 + armNextPC; cpuTotalTicks += 3; }
void CPUSoftwareInterrupt(int) { __builtin_trap(); }
void CPUUndefinedException() { __builtin_trap(); }
void soundEvent(u32 a,u8 b) { hooks=hooks*31+a+b; }
""" + mem[mem.index("#define CPUReadByteQuick"):mem.index("static inline u32 CPUReadOpenBus")] + """
""" + mem[mem.index("static inline s16 CPUReadHalfWordSigned"):mem.index("static inline void CPUWriteMemory")] + """
""" + mem[mem.index("static inline void CPUWriteByte"):mem.rindex("#endif")] + """
""" + cpu[cpu.index("#define GBA_DCBT"):cpu.index("extern int SWITicks")] + """
""" + cpu[cpu.index("// Waitstates when accessing data"):cpu.index("// Emulates the Cheat System")] + """
"""
    if arm_test:
        source += """
int armMode=0x1f;
// The pages with translated Thumb code, which arm.S leaves to the handlers.
struct { u8 *smcPageFlags; } jitCache = { (u8*)0x3d0000 };
unsigned modeSwitches;
void CPUUpdateFlags() { __builtin_trap(); }
void CPUUpdateCPSR() { __builtin_trap(); }
void CPUSwitchMode(int,bool) { ++modeSwitches; }
""" + header[header.index("#define R13_USR"):header.index("\n", header.index("#define R12_FIQ"))] + "\n"
    source += guest[guest.index("static int clockTicks;"):]
    source += arm_test or """
extern "C" void PREF_pipeline(u32 seed) {
    u32 *p=(u32*)0x300000;
    for (unsigned i=0;i<256;++i) map[i]={rom+i*256,255};
    for (unsigned i=0;i<16;++i) {
        memoryWait[i]=i+1;
        memoryWaitSeq[i]=i+3;
    }
    const unsigned queues[]={0,1,2,3,0xff,0x100,0x101,0x1ff,0x200,0x12345678,0xfffffffe,0xffffffff};
    for (unsigned page=0;page<16;++page)
    for (unsigned pos=0;pos<4;++pos)
    for (unsigned q: queues) {
        armState=holdState=false;
        SWITicks=cpuTotalTicks=hooks=0;
        cpuNextEvent=1;
        armNextPC=(page<<24) | (0xfffff8+2*pos);
        const u32 oldPC=armNextPC;
        reg[15].I=oldPC+2;
        reg[0].I=seed*77;
        cpuPrefetch[0]=(seed&1)?0x30a7:0xe001;
        cpuPrefetch[1]=0x2142;
        cheatsEnabled=seed&2;
        busPrefetchCount=q;
        busPrefetch=true;
        const bool jit=seed&4;
#ifdef AG_VBA_PPC
        int result=ag_thumb_run(&thumbContext,jit);
#else
        int result=thumbExecute();
        if (jit && armNextPC!=oldPC+2) result=2;
#endif
        *p++=result;
        *p++=reg[0].I;
        *p++=reg[15].I;
        *p++=armNextPC;
        *p++=cpuPrefetch[0];
        *p++=cpuPrefetch[1];
        *p++=busPrefetchCount;
        *p++=busPrefetch;
        *p++=clockTicks;
        *p++=cpuTotalTicks;
        *p++=hooks;
    }
}

extern "C" void PREF_block(u32 seed) {
    u32 *p=(u32*)0x300000;
    GBA_InitMemoryPages();
    ioMem=(u8*)0x3e0000;
    for (unsigned i=0; i<1024; ++i) ioReadable[i]=1;
    for (unsigned i=0; i<256; ++i) {
        map[i]={workRAM + ((i*2048)&0x3ffff), (i&1) ? 0x7ffu : 0x3ffu};
        cpuBitsSet[i]=__builtin_popcount(i);
    }
    const u32 bases[] = {0x02010001,0x03000102,0x02fffff4,0x03007ffb,
                         0x04000040,0x06000360,0x02040004,0x03000020};
    for (unsigned op=0xb400; op<0xd000; ++op) {
        if (op>=0xb600 && op<0xbc00) continue;
        if (op>=0xbe00 && op<0xc000) continue;
        for (u32 r=0; r<16; ++r) reg[r].I=op*0x19ad83u+r*0x8731beu;
        reg[op<0xc000 ? 13 : ((op>>8)&7)].I=bases[seed&7];
        armNextPC=0x08000004;
        busPrefetchCount=seed<16 ? 0 : 0x103;
        busPrefetchEnable=seed>=8;
        cpuPrefetch[0]=0x123456; cpuPrefetch[1]=0x654321;
        clockTicks=0;
        thumbInsnTable[op>>6](op);
        for (int r=0;r<16;++r) *p++=reg[r].I;
        *p++=armNextPC; *p++=clockTicks; *p++=busPrefetch; *p++=busPrefetchCount;
        *p++=cpuPrefetch[0]; *p++=cpuPrefetch[1]; *p++=smc; *p++=hooks;
    }
}

extern "C" void PREF_branch(u32 seed) {
    u32 *p=(u32*)0x300000;
    // Distinct mapped pages and masks expose both local and region wrap.
    for (unsigned i=0; i<256; ++i)
        map[i]={workRAM + ((i*2048)&0x3ffff), (i&1) ? 0x7ffu : 0x3ffu};
    for (unsigned op=0x4440; op<0x10000; ++op) {
        if (op>=0x4500 && op<0x4600) continue;
        if (op>=0x4780 && op<0xd000) continue;
        if (op>=0xde00 && op<0xe000) continue;
        if (op>=0xe800 && op<0xf000) continue;
        for (u32 r=0; r<16; ++r)
            reg[r].I=op*0x76d483u+seed*0x11931u+r*0x93dea5bu;
        reg[15].I=(seed<<24)-2;
        if (seed<4 && op>=0x4700 && op<0x4780)
            reg[(op>>3)&15].I=0x08fffffcu+seed;
        armState=false;
        armNextPC=reg[15].I-2;
        busPrefetchCount=seed<8 ? seed : (seed&3)|0x100;
        cpuPrefetch[0]=0xabcdef; cpuPrefetch[1]=0x123456;
        gbaFlags.N=seed>>3; gbaFlags.Z=(seed>>2)&1;
        gbaFlags.C=(seed>>1)&1; gbaFlags.V=seed&1;
        clockTicks=0;
        thumbInsnTable[op>>6](op);
        for (int r=0;r<16;++r) *p++=reg[r].I;
        *p++=armNextPC; *p++=busPrefetchCount; *p++=clockTicks; *p++=armState;
        *p++=cpuPrefetch[0]; *p++=cpuPrefetch[1];
        *p++=(gbaFlags.N<<3)|(gbaFlags.Z<<2)|(gbaFlags.C<<1)|gbaFlags.V;
    }
}

extern "C" void PREF_memory(u32 seed) {
    u32 *p=(u32*)0x300000;
    ioMem=(u8*)0x3e0000;
    for (unsigned i=0; i<1024; ++i) ioReadable[i]=1;
    GBA_InitMemoryPages();
    map[2]={workRAM,0x3ffff}; map[3]={internalRAM,0x7fff}; map[4]={ioMem,0x3ff};
    map[6]={vram,0x1ffff}; map[8]={rom,0x1ffffff};
    const u32 regions[]={0x02000000,0x03000000,0x04000000,0x06000000};
    for (u32 op=0x4800; op<0xb100; ++op) {
        u32 base=seed>=12 ? 0x08000000 : regions[seed&3];
        unsigned rn=(op>>3)&7, rm=(op>>6)&7;
        unsigned rd=op<0x5000 || op>=0x9000 ? (op>>8)&7 : op&7;
        reg[rd].I=0x81ad972fu ^ (op*0x19da7u);
        reg[13].I=base;
        reg[15].I=base | (seed&2);
        armNextPC=((op ^ seed) & 15)<<24 | 4;
        if (op>=0x5000 && op<0x6000) {
            u32 target=base+((op*17+seed)&255);
            // When both operands alias the address must be even.
            reg[rm].I=(op*0xa5161u)^seed;
            reg[rn].I=rn==rm ? target/2 : target-reg[rm].I;
        } else if (op>=0x6000 && op<0x9000)
            reg[rn].I=base+((op*23+seed)&127);
        busPrefetchEnable=(seed&4)!=0;
        busPrefetchCount=seed<8 || seed==12 ? 0 : (seed&3)|0x100;
        clockTicks=0;
        thumbInsnTable[op>>6](op);
        *p++=reg[rd].I; *p++=reg[13].I; *p++=clockTicks;
        *p++=busPrefetchCount; *p++=busPrefetch;
        *p++=smc; *p++=hooks; *p++=reg[15].I;
    }
}

extern "C" void PREF_alu(u32 seed) {
    static const u32 boundaries[] = {0, 1, 0x7fffffff, 0x80000000, 0xfffffffe, 0xffffffff, 32, 64};
    u32 *p = (u32*)0x300000;
    for (unsigned op=0; op<0x4600; ++op) {
        if (op >= 0x4400 && op < 0x4500) continue;
        busPrefetchEnable = (seed & 4) != 0;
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
    if arm_test:
        init = init.replace("armState=false", "armState=true").replace("armNextPC+2", "armNextPC+4")
        init = init.replace("THUMB_PREFETCH", "ARM_PREFETCH")
        save = save.replace("thumbOpcodeCount", "armOpcodeCount")
        code = frame_source(init=init, save=save, arm_handler=source)
    else:
        code = frame_source(source, init, save)
    types = header[header.index("typedef struct {"):header.index("extern memoryMap map")]
    types = types[:types.index("typedef struct __attribute__")] + types[types.index("typedef union"):]
    code = code.replace("struct { u32 I; } reg[16];", types + " reg_pair reg[45];")
    return build_renderer(folder, code, "video affine objects thumb arm", STOP)


def run_interpreter(cases, programs, arm_test=None):
    with TemporaryDirectory() as tmp:
        cpu, symbols = build_interpreter(Path(tmp), arm_test)
    rng = random.Random(396)
    image = bytes(cpu.mem_read(CODE, STOP - CODE))
    width, fmt = (4, "I") if arm_test else (2, "H")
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
    print("PASS", cases * 12, "ARM" if arm_test else "Thumb", "ALU cases, flags and cycles")
    if arm_test:
        size = 16 * 16 * 16 * 32
        for seed in range(6):
            for variant in ("ref_dispatch", "ppc_dispatch"):
                cpu.mem_write(CODE, image)
                cpu.mem_write(OUT, bytes(size) + GUARD)
                cpu.reg_write(UC_PPC_REG_0+1, STACK)
                cpu.reg_write(UC_PPC_REG_0+3, seed)
                cpu.reg_write(UC_PPC_REG_LR, STOP)
                cpu.emu_start(symbols[variant], STOP, timeout=5000000)
                assert cpu.reg_read(UC_PPC_REG_PC) == STOP
                result = cpu.mem_read(OUT, size)
                assert cpu.mem_read(OUT+size, 32) == GUARD
                if variant == "ref_dispatch":
                    expected = result
                else:
                    assert result == expected, seed
        print("PASS 24576 ARM dispatches, all conditions, pipeline and queue")
        size = 8 * 4 * 256 * 28
        for seed in range(16):
            for variant in ("ref_shift", "ppc_shift"):
                cpu.mem_write(OUT, bytes(size) + GUARD)
                cpu.reg_write(UC_PPC_REG_0+1, STACK)
                cpu.reg_write(UC_PPC_REG_0+3, seed)
                cpu.reg_write(UC_PPC_REG_LR, STOP)
                cpu.emu_start(symbols[variant], STOP, timeout=5000000)
                assert cpu.reg_read(UC_PPC_REG_PC) == STOP
                result = cpu.mem_read(OUT, size)
                assert cpu.mem_read(OUT+size, 32) == GUARD
                if variant == "ref_shift":
                    expected = result
                elif result != expected:
                    i = next(i for i, pair in enumerate(zip(result, expected))
                             if pair[0] != pair[1]) // 28
                    raise AssertionError((seed, i//1024, (i>>8)&3, i&255))
        print("PASS 131072 ARM register shifts including PC, all counts and carry")
    if not arm_test:
        size = 16 * 4 * 12 * 11 * 4
        cpu.mem_write(0x500000, random.Random(177).randbytes(65536))
        for seed in range(8):
            for variant in ("ref_pipeline", "ppc_pipeline"):
                cpu.mem_write(CODE, image)
                cpu.mem_write(OUT, bytes(size) + GUARD)
                cpu.reg_write(UC_PPC_REG_0+1, STACK)
                cpu.reg_write(UC_PPC_REG_0+3, seed)
                cpu.reg_write(UC_PPC_REG_LR, STOP)
                cpu.emu_start(symbols[variant], STOP, timeout=5000000)
                assert cpu.reg_read(UC_PPC_REG_PC) == STOP
                result = cpu.mem_read(OUT, size)
                assert cpu.mem_read(OUT+size, 32) == GUARD
                if variant == "ref_pipeline":
                    expected = result
                elif result != expected:
                    i = next(i for i, pair in enumerate(zip(result, expected)) if pair[0]!=pair[1]) // 44
                    raise AssertionError((seed, i, result[i*44:i*44+44].hex(), expected[i*44:i*44+44].hex()))
        print("PASS 6144 Thumb dispatches, queue states, page crossings, cheat hooks and JIT return codes")
    memory = bytearray(rng.randbytes(0x81000))
    for i in range(128):
        struct.pack_into("<4H", memory, 0x80000 + i*8, i*11 % 160,
                         0x4000 | (i*13 % 240), 512 + (i*4 % 480), 0)
    cpu.mem_write(0x600000, rng.randbytes(0x20000))
    size = (4096 if arm_test else 5120) * 24 * 4
    for seed in range(24):
        for variant in ("ref_block", "ppc_block"):
            cpu.mem_write(INPUT, bytes(memory))
            cpu.mem_write(0x3e0000, bytes(1024))
            cpu.mem_write(CODE, image)
            cpu.mem_write(OUT, bytes(size) + GUARD)
            cpu.reg_write(UC_PPC_REG_0+1, STACK)
            cpu.reg_write(UC_PPC_REG_0+3, seed)
            cpu.reg_write(UC_PPC_REG_LR, STOP)
            cpu.emu_start(symbols[variant], STOP, timeout=5000000)
            assert cpu.reg_read(UC_PPC_REG_PC) == STOP
            result = cpu.mem_read(OUT, size) + cpu.mem_read(INPUT, len(memory))
            assert cpu.mem_read(OUT + size, 32) == GUARD
            if variant == "ref_block":
                expected = result
            elif result != expected:
                i = next(i for i, pair in enumerate(zip(result, expected))
                         if pair[0] != pair[1]) // 4
                raise AssertionError((seed, i//24, i%24))
    if arm_test:
        print("PASS 98304 ARM multi-register cases, timing and hooks")
    else:
        print("PASS 122880 Thumb stack and multi-register cases, timing and hooks")
    size = (8208 if arm_test else 10304) * 23 * 4
    for seed in range(16):
        cpu.mem_write(INPUT, bytes(memory))
        for variant in ("ref_branch", "ppc_branch"):
            cpu.mem_write(CODE, image)
            cpu.mem_write(OUT, bytes(size) + GUARD)
            cpu.reg_write(UC_PPC_REG_0+1, STACK)
            cpu.reg_write(UC_PPC_REG_0+3, seed)
            cpu.reg_write(UC_PPC_REG_LR, STOP)
            cpu.emu_start(symbols[variant], STOP, timeout=5000000)
            assert cpu.reg_read(UC_PPC_REG_PC) == STOP
            result = cpu.mem_read(OUT, size)
            assert cpu.mem_read(OUT + size, 32) == GUARD
            if variant == "ref_branch":
                expected = result
            elif result != expected:
                i = next(i for i, pair in enumerate(zip(result, expected))
                         if pair[0] != pair[1]) // 4
                raise AssertionError((seed, i//23, i%23))
    if arm_test:
        print("PASS 131328 ARM branches, modes and pipeline refills")
    else:
        print("PASS 164864 Thumb branches, modes, high registers and pipeline refills")
    trace_size = 0x25000 + 1280 * 44 if arm_test else 0x6900 * 32
    for seed in range(12 if arm_test else 16):
        for variant in ("ref_memory", "ppc_memory"):
            cpu.mem_write(CODE, image)
            cpu.mem_write(INPUT, bytes(memory))
            cpu.mem_write(0x3e0000, bytes(1024))
            cpu.mem_write(OUT, bytes(trace_size))
            cpu.reg_write(UC_PPC_REG_0+1, STACK)
            cpu.reg_write(UC_PPC_REG_0+3, seed)
            cpu.reg_write(UC_PPC_REG_LR, STOP)
            cpu.emu_start(symbols[variant], STOP, timeout=5000000)
            assert cpu.reg_read(UC_PPC_REG_PC) == STOP
            result = cpu.mem_read(OUT, trace_size), cpu.mem_read(INPUT, len(memory))
            if variant == "ref_memory":
                expected = result
            else:
                assert result == expected, seed
    if arm_test:
        print("PASS 64512 ARM transfers, 6144 swaps and 2304 fetches at mapping boundaries")
    else:
        print("PASS 430080 Thumb transfer and address cases, timing and hooks")
    count = 0

    def block(uc, addr, size, user):
        nonlocal count
        count += size // 4

    cpu.hook_add(UC_HOOK_BLOCK, block)
    cpu.ctl_flush_tb()
    for label, body, args in programs:
        jump = (0xea000000, 0xffffff) if arm_test else (0xe000, 0x7ff)
        program = body + [jump[0] | ((-len(body)-2) & jump[1])]
        cpu.mem_write(0x500000, struct.pack(f"<{len(program)}{fmt}", *program))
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
            assert 0x08000000 <= registers[20] < 0x08000000 + width*len(program), registers
            if label.startswith(("paint", "copy")):
                assert cpu.mem_read(INPUT+0x60000, 240) != memory[0x60000:0x600f0]
            assert cpu.mem_read(OUT-32, 32) == GUARD
            result = state, registers, cpu.mem_read(OUT, 0x32000), cpu.mem_read(INPUT, len(memory))
            if variant == "ref_draw":
                expected, baseline = result, count
            else:
                assert result == expected, (label, state, registers, expected[:2])
                print(label, baseline, count, f"{100*(1-count/baseline):.2f}%", flush=True)


if __name__ == "__main__":
    # Read a scanline of halfwords from WRAM, accumulate color, then
    # paint a strip in Mode 3. The 120-pixel loop branches at each edge.
    paint = [0x5a55, 0x1964, 0x5244, 0x3102, 0x29f0, 0xd1f9, 0x2100]
    # Exercise carry propagation, wrapping, shifts and mixed compare/update.
    math = [0x191b, 0x415d, 0x3b01, 0x406f, 0x1aff, 0x41a5, 0x2b20, 0x3401]
    stack = [0xb438, 0x00ec, 0x409f, 0xbc38, 0x3301, 0x3c01, 0x429c]
    # LSL, LSR, ASR, EOR, ORR, BIC, MVN, TST, AND, MUL.
    bits = [0x00e9, 0x0b5b, 0x17fc, 0x406f, 0x430d, 0x439f, 0x43e4, 0x4229, 0x402b, 0x436c]
    # Immediate word/byte/halfword stores and loads, SP and PC address adds.
    mem = [0x6154, 0x6953, 0x7355, 0x7b54, 0x8294, 0x8a95, 0x9301, 0x9b01, 0xa90f, 0xa605]
    # Move through r8, branch on compares, BL into a BX LR subroutine.
    # The unconditional branch skips the subroutine on return.
    branch = [0x4698, 0x4643, 0x3301, 0x2b00, 0xd000, 0x3401,
              0xf000, 0xf801, 0xe001, 0x3501, 0x4770]
    # Preserve base across STM/LDM pairs by moving through r8.
    block = [0x4690, 0xc2fb, 0x4642, 0xcafb, 0x4642]
    programs = (("block", block, (1,1,1,1)), ("branch", branch, (0,0,0,0)), ("memory", mem, (1,0,0,0)), ("bits", bits, (0,0,0,0)),
                ("math", math, (0,0,0,0)), ("stack", stack, (0,0,0,0)),
                ("paint", paint, (1,0,0,0)), ("paint+DMA", paint, (1,1,1,1)))
    run_interpreter(0x4500, programs)
