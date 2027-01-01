"""Run production alist.c against Broadway on synthetic RSP buffers."""
from pathlib import Path
import random
import struct
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32
from unicorn.ppc_const import UC_PPC_REG_MSR
from nes_engine import BASE, STOP, DST, DELTA, invoke
from n64 import CORE, ZIG
from n64_graphics import model_paired_transfers

OPS = ("add", "mix", "multQ44", "interleave", "clear", "move",
       "copy_every_other_sample", "load", "save", "resample", "resample_zoh")
TRANSFERS = [f"{op}_u{width}" for op in ("load", "store") for width in (8, 16, 32)]


def build(tmp, portable):
    sources = [CORE / "rsp_hle/alist.c", CORE / "rsp_hle/audio.c", CORE / "rsp_hle/memory.c",
               CORE / "mixer.S", CORE / "residuals.S", tmp / "copy.c", tmp / "ramp.c"]
    objects = []
    for path in sources:
        objects.append(path.name + ".o")
        subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi", "-ffreestanding",
                        "-ffunction-sections", "-O3", "-I.", "-I", CORE / "rsp_hle", "-D_BIG_ENDIAN=1",
                        *(["-DAFTERGLOW_PORTABLE"] if portable else []),
                        "-c", path, "-o", objects[-1]], cwd=tmp, check=True)
    # Compare before section GC so even an uncalled command cannot disappear.
    def exports(obj):
        with (tmp / obj).open("rb") as f:
            elf = ELFFile(f)
            return {s.name for s in elf.get_section_by_name(".symtab").iter_symbols()
                    if s["st_info"]["bind"] == "STB_GLOBAL" and s["st_shndx"] != "SHN_UNDEF"}
    if portable:
        assert not exports("mixer.S.o")
        (tmp / "commands").write_text("\n".join(sorted(exports("alist.c.o") | exports("memory.c.o"))))
    else:
        assert not exports("alist.c.o") and not exports("memory.c.o")
        expected = set((tmp / "commands").read_text().splitlines())
        actual = exports("mixer.S.o")
        assert actual == expected, actual ^ expected
        print("PASS matching RSP command and transfer exports", len(actual))
    subprocess.run([ZIG, "ld.lld", "-m", "elf32ppc", "-Ttext=0x100000", "-e", "alist_mix",
                    "--gc-sections", *["--undefined=alist_"+op for op in OPS],
                    *["--undefined="+name for name in TRANSFERS], "--undefined=decode",
                    "--undefined=dispatch", "--undefined=alist_overload",
                    "--undefined=alist_repeat64", "--undefined=alist_copy_blocks", "--undefined=env",
                    "--undefined=alist_filter",
                    "--undefined=alist_polef", "--undefined=alist_iirf",
                    "--undefined=ramp",
                    *objects, "-o", "test.elf"],
                   cwd=tmp, check=True)
    cpu = Uc(UC_ARCH_PPC, UC_MODE_BIG_ENDIAN | UC_MODE_PPC32)
    # The variadic warning stub saves floating-point arguments on entry.
    cpu.reg_write(UC_PPC_REG_MSR, cpu.reg_read(UC_PPC_REG_MSR) | (1 << 13))
    cpu.mem_map(BASE, 0x210000)
    with (tmp / "test.elf").open("rb") as f:
        elf = ELFFile(f)
        for sec in elf.iter_sections():
            if sec["sh_flags"] & 2 and sec.data_size:
                assert sec["sh_addr"] + sec.data_size < STOP
                cpu.mem_write(sec["sh_addr"], sec.data())
        symbols = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
    return cpu, symbols


def check_resampling(machines, rng):
    off = 0
    for i in range(128):
        # Pad the state for sample()'s 12-bit halfword index. Compare all
        # writes, including any into the adjacent state in the C model.
        state = bytearray(rng.randbytes(96 + 8192))
        struct.pack_into(">I", state, 0, DELTA)
        struct.pack_into(">I", state, 84, DST + 12)
        buffers = {DST: bytes(state), DELTA: rng.randbytes(4096)}
        pitch = (0, 32768, 65536, 90000, 131070, 0xffffffff, rng.getrandbits(32))[i % 7]
        dst = (0, 2, 1024, 8188)[i // 2 % 4]
        src = (0, 10, 1024, 8190, 65535)[i % 5]
        addr = (32, 0xff000044, 4000)[i % 3]
        n = (0, 1, 2, 7, 32, 256)[i % 6]
        for j in range(4):
            if j == 3:
                op = "alist_resample_zoh"
                args = (DST, dst, src, n, pitch, rng.getrandbits(32))
            else:
                op = "alist_resample"
                args = (DST, int(j == 0 and i % 3 != 0), int(j == 1), dst, src, n, pitch, addr)
            measure = i == 17 and j in (0, 3)
            a, b = [invoke(m, op, args, buffers, measure) for m in machines]
            # Floats can differ by one in what is written there.
            x, y = (struct.unpack(f">{len(state)//2}h", m[0][DST]) for m in (a, b))
            apart = [k for k, (v, w) in enumerate(zip(x, y)) if v != w]
            off += len(apart)
            assert a[0][DELTA] == b[0][DELTA] and all(abs(x[k]-y[k]) < 2 and op == "alist_resample" and
                                                      0 <= k-48-(dst >> 1) < n//2 for k in apart), (i, j, op, args)
            if measure:
                print(op, "instructions C / PPC", a[1], b[1])
            buffers = {key: bytes(value) for key, value in a[0].items()}
    assert off
    print("PASS N64 RSP 512 successive resample blocks,", off, "off by one, pitch, history, warning and wrap")


def check_transfers(machines, rng):
    cases = 0
    for name in TRANSFERS:
        step = int(name.split("_u")[1]) // 8
        for count in (*range(20), 64, 255):
            for overlap in ([False, True] if step < 4 else [False]):
                buffers = {DST: rng.randbytes(2048), DELTA: rng.randbytes(2048)}
                offset = 8 * step
                if name.startswith("load"):
                    args = (DST + offset + step, DST if overlap else DELTA, offset, count)
                else:
                    args = (DST, offset + step, DST + offset if overlap else DELTA, count)
                measure = count == 64 and not overlap
                a, b = [invoke(m, name, args, buffers, measure) for m in machines]
                assert a[0] == b[0], (name, args)
                if measure:
                    print(name, "instructions C / PPC", a[1], b[1])
                cases += 1
    print("PASS RSP memory transfers", cases)


def check_decoder(machines, rng):
    for i in range(256):
        state = bytearray(struct.pack(">I", DELTA) + rng.randbytes(92+4096))
        ram = rng.randbytes(4096)
        src = (0, 256, 4089, 65534)[i % 4]
        dst = (512, 512, 4090, 0)[i // 4 % 4]
        for two in (0, 1):
            state[96 + (src & 4095)] = i
            buffers = {DST: bytes(state), DELTA: ram}
            for block, flags in enumerate((1, 0, 2)):
                size = (0 if block == 2 and i % 8 == 0 else 32 * (1 + i % 4))
                args = (DST, flags | two << 2, dst, src, size, DELTA + 1024)
                measure = i == 55 and block == 0
                ref, native = [invoke(m, "decode", args, buffers, measure) for m in machines]
                assert ref[0] == native[0], (i, block, args)
                if measure:
                    print("ADPCM", 2 if two else 4, "bits C / PPC", ref[1], native[1])
                buffers = {key: bytes(value) for key, value in ref[0].items()}
    print("PASS N64 ADPCM 1536 blocks across both sample widths, init, resume and loop")


def check_dispatch(machines, rng):
    for i in range(128):
        state = bytearray(rng.randbytes(96 + 4096))
        struct.pack_into(">II", state, 0, DELTA, DST + 96)
        struct.pack_into(">I", state, 84, DST + 12)
        count = i % 33
        struct.pack_into(">II", state, 96 + 0xff0, 0xff000100, count * 8)
        ram = bytearray(rng.randbytes(4096))
        for j in range(count):
            ram[256 + 8*j] = rng.choice((0, 1, 2, 3, 127, 128, 129, 130))
            ram[257 + 8*j] = rng.choice((0, 1, 3, 4, 63, 129))
        buffers = {DST: bytes(state), DELTA: bytes(ram)}
        for name, args in (("dispatch", (DST,)),
                           ("alist_overload", (DST, 2, i, i*509-32768, rng.randrange(65536)))):
            a, b = [invoke(m, name, args, buffers, i == 32) for m in machines]
            assert a[0] == b[0], (name, i)
            if i == 32:
                print(name, "instructions C / PPC", a[1], b[1])
            if name == "dispatch":
                # The C loop assumes a whole number of command pairs.
                # A trailing word must not be interpreted as another pair.
                short = bytearray(state)
                struct.pack_into(">I", short, 96 + 0xff4, count*8 + 4)
                result, _ = invoke(machines[1], name, args,
                                   {DST: bytes(short), DELTA: bytes(ram)}, False)
                result[DST][96+0xff4:96+0xff8] = state[96+0xff4:96+0xff8]
                assert result == a[0], i
    print("PASS N64 command dispatch, segment access, invalid commands and overload")


def check_moves(machines, rng):
    cases = 0
    for i in range(700):
        src = rng.choice([0, 100, 4000, 70000]) + rng.randrange(40)
        dst = src + (i % 41 - 20 if i % 2 else rng.choice([-700, 300, 4096, 8001]))
        buffers = {DST: struct.pack(">I", DELTA) + rng.randbytes(92+4096), DELTA: rng.randbytes(4096)}
        n = rng.choice([1, 15, 16, 17, 31, 48, rng.randrange(600)])
        for op, args in (("alist_move", (dst & 65535, src & 65535, n)), ("alist_clear", (dst & 65535, n)),
                         ("alist_add", ((dst & 1023) * 2, (src & 1023) * 2, n)),
                         ("alist_load", (dst & 1023, src & 2047, n)), ("alist_save", (dst & 1023, src & 2047, n))):
            ref, native = [invoke(m, op, (DST, *args), buffers, False) for m in machines]
            assert ref[0] == native[0], (op, args)
            cases += 1
    print("PASS moves, clears and transfers at any distance", cases)


def check_blocks(machines, rng):
    cases = 0
    for count in (0, 1, 2, 3, 8):
        for align in range(4):
            src = 512 + align
            for delta in (-256, -32, 32, 64, 128, 1024, 1025):
                dst = src + delta
                buffers = {DST: rng.randbytes(96+4096)}
                for length in (None, 0, 1, 31, 32, 33, 64, 99, 128):
                    if length is None:
                        op, args = "alist_repeat64", (DST, dst, src, count)
                    else:
                        op, args = "alist_copy_blocks", (DST, dst, src, length, count)
                    ref, native = [invoke(m, op, args, buffers, False) for m in machines]
                    assert ref[0] == native[0], (op, args)
                    cases += 1
    print("PASS RSP block transfers and repeating snapshots", cases)


def check_envelope(machines, rng):
    worst = 0
    for i in range(256):
        buffers = {DST: rng.randbytes(96+4096), DELTA: rng.randbytes(20)}
        n = (0, 1, 7, 8, 9, 64, 127, 256)[i % 8]
        if i % 3:       # real inversions, and sometimes quiet samples
            buffers[DELTA] = buffers[DELTA][:12]+struct.pack(">4h", *rng.choices((0, -1), k=2), rng.choice((0, -4)), rng.choice((0, -2)))
        if i % 3 > 1:
            samples = struct.unpack(">2048h", buffers[DST][96:])
            buffers[DST] = buffers[DST][:96]+struct.pack(">2048h", *(v >> 3 for v in samples))
        for swap in (0, 1):
            args = (DST, swap, n, DELTA, (i // 8) % 5)
            a, b = [invoke(m, "env", args, buffers, i == 7 and not swap) for m in machines]
            if i % 3:
                # Floats can differ a little, and more often if channels share a buffer.
                x, y = (struct.unpack(">2048h", m[0][DST][96:]) for m in (a, b))
                worst = max(worst, max(abs(v-w) for v, w in zip(x, y)))
                assert worst < 10 and a[0][DELTA] == b[0][DELTA] and a[0][DST][:96] == b[0][DST][:96], (i, args, worst)
            else:
                assert a[0] == b[0], (i, args)
            if a[1]:
                print("NEAD envelope C / PPC", a[1], b[1])
            buffers = {key: bytes(value) for key, value in a[0].items()}
    print("PASS 512 RSP envelope blocks, at most", worst, "apart, gain wrapping, shared outputs and wet channel swap")


def check_filter(machines, rng):
    for i in range(192):
        n = (i if i < 128 else (16, 256, 512, 1920)[i % 4])
        history = (0, 64, 128)[i % 3]
        coefs = struct.pack(">II", 64, (64, 66, 128, 256)[i % 4])
        buffers = {DST: struct.pack(">I", DELTA) + rng.randbytes(92+4096),
                   DELTA: rng.randbytes(4096), DELTA + 8192: coefs}
        args = (DST, 256, n, history, DELTA+8192)
        ref, native = [invoke(m, "alist_filter", args, buffers, i == 129) for m in machines]
        assert ref[0] == native[0], (i, args)
        if ref[1]:
            print("Eight-tap filter C / PPC", ref[1], native[1])
    print("PASS 192 filter blocks, partial writes, coefficient overlap, history and ABI")


def check_recursive(machines, rng):
    for i in range(128):
        for op in ("alist_polef", "alist_iirf"):
            buffers = {DST: struct.pack(">I", DELTA) + rng.randbytes(92+4096),
                       DELTA: rng.randbytes(4096)}
            src = (256, 258, 1024, 4090)[i % 4]
            for init in (1, 0):
                params = (DST, init, 256, src, (1, 15, 16, 32, 128, 192)[i % 6])
                if op == "alist_polef":
                    params += (rng.randrange(65536),)
                params += (DELTA+512, 0xff000080)
                a, b = [invoke(m, op, params, buffers, i == 10 and init) for m in machines]
                assert a[0] == b[0], (op, i, params)
                if a[1]:
                    print(op, "C / PPC", a[1], b[1])
                buffers = {key: bytes(value) for key, value in a[0].items()}
    print("PASS 512 pole and IIR blocks, startup, resume, input wrap and in-place paths")


def check_ramps(machines, rng):
    worst = 0
    for i in range(128):
        for mode in range(3):
            ram = bytearray(rng.randbytes(4096))
            if i % 4 == 0:
                struct.pack_into(">6h2i", ram, 512, -32768, 32767, -32768, 0, 32767, 0, 7, -8)
            buffers = {DST: struct.pack(">I", DELTA) + rng.randbytes(92+4096),
                       DELTA: bytes(ram)}
            for j in range(3):
                flags = int(j == 0 and i % 5 != 0) | (i & 2) | 4*(i % 7 == 3)
                n = (0, 1, 2, 8, 16, 33, 128, 256)[(i+j) % 8]
                args = (DST, mode, flags, n, DELTA+512)
                a, b = [invoke(m, "ramp", args, buffers, i == 7 and j == 0) for m in machines]
                # Floats can differ a little. What is saved and the input cannot.
                x, y = (struct.unpack(">2048h", m[0][DST][96:]) for m in (a, b))
                worst = max(worst, max(abs(v-w) for v, w in zip(x, y)))
                assert worst < 6 and a[0][DELTA] == b[0][DELTA] and a[0][DST][:96] == b[0][DST][:96], (mode, i, j, args, worst)
                if a[1]:
                    print("Envelope", mode, "C / PPC", a[1], b[1])
                buffers = {key: bytes(value) for key, value in a[0].items()}
    print("PASS 1152, at most", worst, "apart, linear, GE and exponential mixers, gain limits, ramps and saved state")


def main():
    with tempfile.TemporaryDirectory() as path:
        tmp = Path(path)
        (tmp / "sys").mkdir()
        (tmp / "sys/types.h").write_text("#include <stddef.h>\n")
        (tmp / "ramp.c").write_text("""
#include "alist.h"
void ramp(struct hle_t *h, unsigned mode, unsigned flags, unsigned n, short *p) {
    if (mode == 0)
        alist_envmix_lin(h, flags & 1, 0, 512, 1024, 1536, 2048, n,
                         p[0], p[1], p+2, p+4, (int32_t *)(p+6), 128);
    else
        (mode == 1 ? alist_envmix_ge : alist_envmix_exp)(
            h, flags & 1, flags & 2, 0, flags & 4 ? 4 : 512, 1024, 1536, 2048, n,
            p[0], p[1], p+2, p+4, (int32_t *)(p+6), 128);
}
""")
        (tmp / "assert.h").write_text("#define assert(c) ((void)0)\n")
        (tmp / "string.h").write_text("""
#include <stddef.h>
void *memcpy(void*, const void*, size_t);
void *memset(void*, int, size_t);
""")
        (tmp / "copy.c").write_text("""
void alist_envmix_nead(void *, _Bool, unsigned short, unsigned short, unsigned short,
                       unsigned short, unsigned short, unsigned, unsigned short *,
                       unsigned short *, const short *);
void env(void *h, unsigned swap, unsigned n, unsigned short *p, unsigned mode) {
    alist_envmix_nead(h, swap, 0, mode==1 ? 0 : mode==4 ? 4 : 512, 1024, mode==2 ? 1024 : 1536,
                      mode==3 ? 0 : 2048, n, p, p+3, (const short *)(p+6));
}
typedef void (*callback)(void *, unsigned, unsigned);
void alist_process(void *, const callback *, unsigned);
unsigned alist_get_address(void *, unsigned, const unsigned *, unsigned);
void alist_set_address(void *, unsigned, unsigned *, unsigned);
static void read_cmd(void *h, unsigned first, unsigned second) {
    unsigned *p = h;
    p[5] = 31*p[5] + alist_get_address(h, first << 8, p+6, 4) + second;
}
static void write_cmd(void *h, unsigned first, unsigned second) {
    alist_set_address(h, (first << 8 & 0xff000000) | (second & 0xffffff), (unsigned*)h + 6, 4);
}
void dispatch(void *h) {
    static const callback ops[] = {read_cmd, write_cmd};
    alist_process(h, ops, 2);
}
void alist_adpcm(void *, _Bool, _Bool, _Bool, unsigned short, unsigned short,
                 unsigned short, const short *, unsigned, unsigned);
void decode(void *h, unsigned flags, unsigned out, unsigned in, unsigned n, const short *cb) {
    alist_adpcm(h, flags & 1, flags & 2, flags & 4, out, in, n, cb, 0xff000102, 0xaa000042);
}
void *memset(void *d, int value, unsigned n) {
    for(unsigned i=0;i<n;i++) ((unsigned char*)d)[i]=value;
    return d;
}
void HleWarnMessage(void *user, const char *message, ...) {
    *(unsigned char *)user += *message;
}
void *memcpy(void *d, const void *s, unsigned n) {
    for(unsigned i=0;i<n;i++) ((unsigned char*)d)[i]=((const unsigned char*)s)[i];
    return d;
}
""")
        machines = [build(tmp, p) for p in (True, False)]
    model_paired_transfers(machines[1], ("alist_add", "alist_mix", "alist_envmix_nead", "alist_resample", "alist_envmix_exp*"))
    rng, off = random.Random(132), 0
    for i in range(240):
        buffers = {DST: struct.pack(">I", DELTA) + rng.randbytes(92+4096),
                   DELTA: rng.randbytes(4096)}
        n = (0, 1, 2, 3, 4, 7, 256, 511)[i % 8]
        if i >= 120:
            n = i - 120
        src = (0, 2, 4, 1024, 1536)[i // 8 % 5]
        gain = (-32768, -4, 0, 1024, 32767)[i % 5]
        q = (-128, -1, 0, 1, 127)[i % 5]
        start = (4094, 65534, 64)[i % 3]
        out = 2 if i < 40 else (0 if i < 120 else (i // 16 % 4) * 2)
        # Whole words go two samples at a time, quiet ones without a limit.
        to = (2, 2, 0, 4, 6)[i // 3 % 5]
        if i % 4:
            quiet = struct.unpack(">2048h", buffers[DST][96:96+4096])
            buffers[DST] = buffers[DST][:96]+struct.pack(">2048h", *(v >> (3 if i % 4 > 1 or j % 50 else 0) for j, v in enumerate(quiet)))
        args = ((to, src, n), (to, src, n, gain), (2, n, q), (out, src, 2048, n),
                (start, n), (start, src, n), (start, src, n),
                (src+3, 107, n), (src+3, 107, n))
        for op, params in zip(OPS[:-2], args, strict=True):
            measure = i in (30, 70, 86) and op not in ("load", "save")
            ref, native = [invoke(m, "alist_"+op, (DST, *params), buffers, measure)
                           for m in machines]
            if op == "mix" and params[2] > 15:
                # Floats may differ by one from the C code's shift.
                for key in ref[0]:
                    x, y = (struct.unpack(f">{len(v[key])//2}h", v[key]) for v in (ref[0], native[0]))
                    assert all(abs(a-b) < 2 for a, b in zip(x, y)), (op, params)
                    off += sum(a != b for a, b in zip(x, y))
            else:
                assert ref[0] == native[0], (op, params)
            if measure:
                print(op, "instructions C / PPC", ref[1], native[1])
    assert off
    print("off by one:", off)
    print("PASS N64 RSP 2160 mixer, interleave, wrapping, DMA and overlap comparisons")
    check_resampling(machines, rng)
    check_transfers(machines, rng)
    check_decoder(machines, rng)
    check_dispatch(machines, rng)
    check_moves(machines, rng)
    check_blocks(machines, rng)
    check_envelope(machines, rng)
    check_filter(machines, rng)
    check_recursive(machines, rng)
    check_ramps(machines, rng)


if __name__ == "__main__":
    main()
