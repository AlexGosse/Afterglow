"""Run the PCM kernels and integrated mixer on synthetic data, via Unicorn."""
import random
import struct
import subprocess
import tempfile
from pathlib import Path

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32
from unicorn.ppc_const import UC_PPC_REG_3
from check import ROOT, ZIG, STOP, SRC, DST, run


def build(tmp):
    patch = (ROOT / "nintendont/start-menu.patch").read_text()
    section = patch.split("+++ b/loader/source/agsound.c\n")[1].split("diff --git ")[0]
    code = "\n".join(line[1:] for line in section.splitlines() if line.startswith("+"))
    body = code[code.index("#if defined(__powerpc__) && !defined(AFTERGLOW_PORTABLE)"):
                code.index("static int limit(")]
    flow = (ROOT / "menu/afterglow-menu.patch").read_text()
    section = flow.split("+++ b/source/music/agsound.c\n")[1].split("diff --git ")[0]
    code = "\n".join(line[1:] for line in section.splitlines() if line.startswith("+"))
    games = code[code.index("#ifdef AG_GAME_PCM_PPC"):code.index("static int limit(")]
    # Stub the band's buffer provider and optional effects.
    # No external libraries, real recordings or game data required.
    c = """
#define FRAMES 512
#define EFFECTS 4
#define NULL ((void*)0)
static int music = 1, level, levelTarget, levelStep, musicVolume, effectVolume;
static int (*stream)(int *, int);
typedef struct { int *data; } Voice;
static Voice effect[EFFECTS];
static int next(Voice *v, int *l, int *r) {return 0;}
static const short *samples;
static const short *band(int n) {const short *p=samples; if (p) samples+=2*n; return p;}
void *memset(void *p,int v,unsigned n) {
    unsigned i;
    for(i=0;i<n;i++) ((unsigned char*)p)[i]=v;
    return p;
}
""" + body + """
#define AG_GAME_PCM_PPC
#define AgSound_Mix games_native
""" + games + """
#undef AgSound_Mix
#undef AG_GAME_PCM_PPC
#define AgSound_Mix games_reference
""" + games + """
#undef AgSound_Mix
#define AFTERGLOW_PORTABLE
#define mix_ portable
#define AgSound_Mix public_portable
""" + body + """
#undef mix_
#undef AgSound_Mix
void test(short *out, const short *in, int n, int initial, int target, int step, int volume, int mode)
{
    level = initial;
    levelTarget = target;
    levelStep = step;
    musicVolume = volume;
    samples = in;
    if (mode & 4) {
        if (mode & 2) games_reference(out, n);
        else games_native(out, n);
    }
    else if (mode & 2)
        portable(out, n, mode & 1);
    else if (mode)
        mix_(out, n, 1);
    else
        AgSound_Mix(out, n);
}
unsigned final_level(void) {return level;}
/* The original C steady-volume arithmetic and its separate DMA swap pass. */
void original(short *out, const short *in, int n, int gain)
{
    int i, *sum = (int*)0x400000;
    for (i=0; i<n*2; ++i) sum[i] = in[i] * gain >> 12;
    for (i=0; i<n*2; ++i)
        out[i] = sum[i]>32767 ? 32767 : sum[i]<-32768 ? -32768 : sum[i];
    for (i=0; i<n; ++i) {
        const short l = out[i*2];
        out[i*2] = out[i*2+1];
        out[i*2+1] = l;
    }
}
void kernels(short *out, const short *in, int n, int gain)
{
    int *sum = (int*)0x400000;
    ag_pcm_gain(sum, in, n, gain);
    ag_pcm_pack(out, sum, n, 1);
}
"""
    (tmp / "test.c").write_text(c)
    for i, path in enumerate((tmp / "test.c", ROOT / "nintendont/ppc/audio.S")):
        subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi",
                        "-O3", "-std=gnu89", "-ffreestanding", "-c", str(path), "-o", f"{i}.o"],
                       cwd=tmp, check=True)
    subprocess.run([ZIG, "ld.lld", "-m", "elf32ppc", "-Ttext=0x100000", "-e", "test",
                    "0.o", "1.o", "-o", "test.elf"], cwd=tmp, check=True)
    cpu = Uc(UC_ARCH_PPC, UC_MODE_BIG_ENDIAN | UC_MODE_PPC32)
    cpu.mem_map(0x10000, 0x500000)
    with (tmp / "test.elf").open("rb") as stream:
        elf = ELFFile(stream)
        for sec in elf.iter_sections():
            if sec["sh_flags"] & 2 and sec.data_size:
                assert sec["sh_addr"] + sec.data_size < STOP
                cpu.mem_write(sec["sh_addr"], sec.data())
        names = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
    return cpu, names


def pack(samples, fmt="h"):
    return struct.pack(f">{len(samples)}{fmt}", *samples)


def main():
    rng = random.Random(36)
    with tempfile.TemporaryDirectory() as tmp:
        state = build(Path(tmp))
        for n in (0, 1, 2, 5, 15, 511, 512, 513, 1027):
            pcm = [rng.randint(-32768, 32767) for _ in range(2*n)]
            sums = ([-2147483648, 2147483647, -32769, -32768, -32767, 32766, 32767, 32768]
                    + [rng.randint(-65536, 65535) for _ in range(2*n)])[:2*n]
            for gain in (0, 1, 2543, 4095, 4096):
                out, _ = run(state, "ag_pcm_gain", [DST, SRC+2, n, gain],
                             b"xx"+pack(pcm), n*8, DST)
                assert out == pack([x*gain >> 12 for x in pcm], "i")
            for reverse in (0, 1):
                out, _ = run(state, "ag_pcm_pack", [DST+2, SRC, n, reverse],
                             pack(sums, "i"), 4*n, DST+2)
                assert out == pack([max(-32768, min(32767, sums[i ^ reverse])) for i in range(2*n)])
                for start, target, step, vol in ((1<<24, 1<<24, 0, 71), (0, 1<<24, 43111, 100),
                                                  (1<<24, 0, -32769, 42), (1<<24, 1<<24, 0, 0)):
                    expected = []
                    level = start
                    for i in range(n):
                        level = (min if step >= 0 else max)(target, level + step)
                        gain = (level >> 12) * vol // 100
                        expected.extend(pcm[2*i + (j ^ reverse)] * gain >> 12 for j in range(2))
                    for mode in ((1, 3) if reverse else (0, 2, 4, 6)):
                        args = [DST, SRC, n, start, target, step & 0xffffffff, vol, mode]
                        output, _ = run(state, "test", args, pack(pcm), n*4, DST)
                        assert output == pack(expected)
            # A late producer must output silence rather than stale sums.
            args = [DST, 0, n, 1<<24, 1<<24, 0, 100, 1]
            output, _ = run(state, "test", args, pack(pcm), n*4, DST)
            assert output == bytes(n*4)
        # Keep a partial and a completed ramp across chunk boundaries.
        for i in range(96):
            n = rng.choice((1, 3, 4, 31, 128, 511, 512, 513, 1027))
            start, target = rng.randrange(1<<24), rng.randrange(1<<24)
            step = max(1, abs(target-start)//rng.choice((1, 2, 3, 12, 512, 2048)))
            if start > target:
                step = -step
            vol = rng.randrange(1,101)
            expected = min(target,start+step*n) if step>0 else max(target,start+step*n)
            results = []
            for mode in (0, 2, 4, 6):
                args = [DST, SRC, n, start, target, step & 0xffffffff, vol, mode]
                output, _ = run(state, "test", args, pack(pcm[:n*2]), n*4, DST)
                run(state, "final_level", [], b"", 0, DST)
                assert state[0].reg_read(UC_PPC_REG_3) == expected, (i,mode)
                results.append(output)
            assert all(x == results[0] for x in results)
        for mode, label in [(0,"launcher"),(4,"games")]:
            for step in (12345, 200000):
                args = [DST, SRC, 512, 0, 1<<24, step, 67]
                buf = pack(pcm[:1024])
                ref, c = run(state,"test",[*args, mode+2],buf,2048,DST,True)
                got, asm = run(state,"test",[*args, mode],buf,2048,DST,True)
                assert ref == got
                print(label, "fade", step, c, asm)
        args = [DST, SRC, 512, 3000]
        data = pack(pcm[:1024])
        ref, c = run(state, "original", args, data, 2048, DST, count=True)
        got, asm = run(state, "kernels", args, data, 2048, DST, count=True)
        assert ref == got
        print(f"512-frame gain, clamp and DMA order (LLVM -O3 PPC instructions): C {c}, asm {asm}")
        print("PCM mixer tests passed")


if __name__ == "__main__":
    main()
