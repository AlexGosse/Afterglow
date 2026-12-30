"""Differential test of the FCEUX sound path with synthetic, non-musical data.

Run with zig (or set ZIG), pyelftools and unicorn. Compiles the same filter.cpp
functions twice and executes both builds as big-endian PowerPC machine code.
"""
import random
import struct
import subprocess
import tempfile
from pathlib import Path

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32, UC_HOOK_BLOCK
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_LR, UC_PPC_REG_PC
from nes_engine import BASE, STOP, STACK, GUARD, SRC, DST, NES, ZIG, words


INFO = DST + 0x30000


def build(tmp, portable):
    source = (NES / "fceultra/filter.cpp").read_text()
    body = source[source.index("static int32 sq2coeffs"):source.index("void MakeFilters(")]
    harness = """
#include "kernels.h"
typedef int32_t int32;
typedef uint32_t uint32;
typedef int64_t int64;
#define NCOEFFS 484
#define SQ2NCOEFFS 1024
static struct { int SndRate, SoundVolume, soundq, lowpass; } FSettings;
static struct { void (*NeoFill)(int32 *,int); } GameExpSound;
static int calls;
static void fill(int32 *out, int count) {
    calls++;
    for(int i=0;i<count;i++) out[i]+=i&15;
}
""" + body + """
static void snapshot(int32 *info, int count, int leftover) {
    info[0]=count;
    info[1]=leftover;
    info[2]=mrindex;
    info[3]=calls;
    for (int i=0;i<3;i++) {
        int64 a=i==0?sexyAcc1:i==1?sexyAcc2:sexy2Acc;
        info[4+2*i]=(int32)(a>>32);
        info[5+2*i]=(int32)a;
    }
}
extern "C" void setup(int quality, int volume, int rate, int step, int options, int phase) {
    SexyFilterReset();
    FSettings.soundq=quality;
    FSettings.SoundVolume=volume;
    FSettings.SndRate=rate;
    FSettings.lowpass=options&1;
    GameExpSound.NeoFill=(options&2)?fill:0;
    calls=0;
    int n=quality==2?SQ2NCOEFFS:NCOEFFS;
    mrindex=((n+1)<<16)+phase;
    mrratio=step;
    int32 *c=quality==2?sq2coeffs:coeffs;
    for(int i=0;i<n/2;i++) c[i]=c[n-1-i]=((i*119)%3253)-1127;
    firPrefix[0]=0;
    for(int i=0;i<n;i++) firPrefix[i+1]=firPrefix[i]+c[i];
    firPrefix[n+1]=0;
}
extern "C" void neo(int32 *in, int32 *out, int n, int32 *info) {
    int32 leftover=0;
    int count=NeoFilterSound(in,out,n,&leftover);
    snapshot(info,count,leftover);
}
extern "C" void basic(int32 *in, int32 *out, int n, int32 *info, int mode) {
    if(mode==0) SexyFilter(in,out,n);
    if(mode==1) SexyFilter(in,in,n);
    if(mode==2) SexyFilter2(in,n);
    snapshot(info,n,0);
}
"""
    (tmp/"test.cpp").write_text(harness)
    for i, path in enumerate((tmp/"test.cpp", NES/"kernels.S", NES/"filter.S")):
        subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi",
                        "-ffreestanding", "-DHW_RVL", "-O3", "-fwrapv",
                        *(["-DAFTERGLOW_PORTABLE"] if portable else []),
                        "-I", str(NES), "-c", str(path), "-o", f"{i}.o"], cwd=tmp, check=True)
    subprocess.run([ZIG, "ld.lld", "-m", "elf32ppc", "-Ttext=0x100000", "-e", "setup",
                    "0.o", "1.o", "2.o", "-o", "test.elf"], cwd=tmp, check=True)
    cpu = Uc(UC_ARCH_PPC, UC_MODE_BIG_ENDIAN | UC_MODE_PPC32)
    cpu.mem_map(BASE, 0x210000)
    with (tmp/"test.elf").open("rb") as f:
        elf = ELFFile(f)
        for sec in elf.iter_sections():
            if sec["sh_flags"] & 2 and sec.data_size:
                assert sec["sh_addr"] + sec.data_size < STOP
                cpu.mem_write(sec["sh_addr"], sec.data())
        symbols = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
    assert ("nes_resample" in symbols) != portable
    return cpu, symbols


def invoke(state, name, args, data=b"", measure=False):
    cpu, symbols = state
    buffers = {SRC: data, DST: b"\xcc"*len(data), INFO: bytes(40)}
    for addr, buf in buffers.items():
        cpu.mem_write(addr-32, GUARD + buf + GUARD)
    cpu.reg_write(UC_PPC_REG_LR, STOP)
    cpu.reg_write(UC_PPC_REG_0+1, STACK)
    protected = [2, *range(13, 32)]
    for i in protected:
        cpu.reg_write(UC_PPC_REG_0+i, 0x12340000+i)
    for i, value in enumerate(args, 3):
        cpu.reg_write(UC_PPC_REG_0+i, value)
    count = 0

    def block(_cpu, _addr, length, _user):
        nonlocal count
        count += length // 4

    if measure:
        hook = cpu.hook_add(UC_HOOK_BLOCK, block)
        cpu.ctl_flush_tb()
    cpu.emu_start(symbols[name], STOP, count=8_000_000)
    if measure:
        cpu.hook_del(hook)
        cpu.ctl_flush_tb()
        assert count > 0
    assert cpu.reg_read(UC_PPC_REG_PC) == STOP
    assert cpu.reg_read(UC_PPC_REG_0+1) == STACK
    assert all(cpu.reg_read(UC_PPC_REG_0+i) == 0x12340000+i for i in protected)
    output = {}
    for addr, buf in buffers.items():
        assert cpu.mem_read(addr-32, 32) == GUARD
        assert cpu.mem_read(addr+len(buf), 32) == GUARD
        output[addr] = cpu.mem_read(addr, len(buf))
    return output, count


def main():
    rng = random.Random(37)
    with tempfile.TemporaryDirectory() as directory:
        states = [build(Path(directory), portable) for portable in (True, False)]

        def compare(name, args, data=b"", label=""):
            (ref, c), (result, p) = [invoke(s, name, args, data, bool(label)) for s in states]
            for addr in ref:
                if ref[addr] != result[addr]:
                    i = next(i for i, (a,b) in enumerate(zip(ref[addr],result[addr])) if a != b) & ~3
                    raise AssertionError((name, args, hex(addr), i, ref[addr][i:i+4], result[addr][i:i+4]))
            if label:
                print(f"{label} PPC instructions (LLVM -O3): C {c}, assembly {p}")
            return struct.unpack(">10I", ref[INFO])

        for q, vol, rate in ((0,100,32000), (1,0,44100), (2,87,48000), (1,150,96000)):
            for mode in (0,1,2):
                compare("setup", [q, vol, rate, 50<<16, 0, 0])
                for n in (0,1,2,5,511,533):
                    samples = [0x7fffffff,0x80000000,32767,-32768,0] + [rng.getrandbits(32) for _ in range(n)]
                    compare("basic", [SRC,DST,n,INFO,mode], words(samples[:n]),
                            f"filter mode {mode}, 533" if q == 0 and n == 533 else "")
        # Drive history to the negative limit and reverse direction. A
        # 32-bit subtraction of target minus history would overflow here.
        compare("setup", [1, 100, 32000, 50<<16, 1, 0])
        for v in (-32768, 32767, -32768, 0):
            compare("basic", [SRC,DST,320,INFO,2], words([v]*320))
        for q, span, size, options in ((1,0,30000,0), (2,140,30000,3),
                                       (1,11,12000,2), (1,1,9060,0), (2,1,9060,1)):
            compare("setup", [q, 100, 32000, 3665454, options, 65535])
            taps = 1024 if q == 2 else 484
            for round_no, n in enumerate((taps+2, size, size)):
                if span:
                    steps = [rng.randint(-30000,30000) for _ in range((n+span-1)//span)]
                    data = words([steps[i//span] for i in range(n)])
                else:
                    data = words([27001]*n)
                info = compare("neo", [SRC,DST,n,INFO], data,
                               f"Neo q={q} n={n} span={span}" if round_no == 1 else "")
                assert info[1] == taps+1
                assert info[3] == (round_no+1 if options & 2 else 0)
        # Leave and re-enter constant windows. A transition one input
        # beyond floor(phase) still affects the interpolated second sum.
        for q, taps in ((1, 484), (2, 1024)):
            for phase in (0, 1, 32768, 65535):
                for offset in (-1, 0, 1, 2):
                    compare("setup", [q, 100, 32000, 47<<16, 3, phase])
                    first = taps+1 + 47*5 + offset
                    samples = [0x7fffffff]*first + [-123456789]*(taps+400) + [0]*(taps+233)
                    compare("neo", [SRC, DST, len(samples), INFO], words(samples))
    print("NES filter tests passed")


if __name__ == "__main__":
    main()
