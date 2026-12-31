"""Compare SPC700 delay loops and direct-page words at clock boundaries."""
from itertools import product
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from snes_color import build_ppu, run

WRAPPERS = """
#include "engine.c"
void *inputs[] = { A.ram };
void *memset(void *dst, int byte, size_t n) {
    for (size_t i = 0; i < n; i++) ((volatile U8 *)dst)[i] = byte;
    return dst;
}
void *memcpy(void *dst, const void *src, size_t n) {
    for (size_t i = 0; i < n; i++) ((volatile U8 *)dst)[i] = ((const U8 *)src)[i];
    return dst;
}
void countdown(U32 *out, U32 pc, U32 clocks, U32 value, U32 psw, U32 debt, U32 resume)
{
    A.pc = pc;
    A.psw = psw;
    A.clock = 0xfffffff0;
    A.stopped = 0;
    A.sp = 0xff;
    A.a = A.x = A.y = value;
    A.in[0] = value;
    A.out[0] = 0;
    A.timerOut[0] = value & 15;
    spcOwed = -(I32)debt;
    spcGo(clocks);
    if (resume) {
        A.in[0] = 0xcc;
        spcGo(resume);
    }
    out[0] = A.pc; out[1] = A.psw; out[2] = A.clock; out[3] = spcOwed;
    out[4] = A.a; out[5] = A.x; out[6] = A.y; out[7] = A.stopped;
    out[8] = A.out[0]; out[9] = A.timerOut[0];
}
void timer(U32 *out, U32 i, U32 target, U32 div, U32 clock, U32 pc, U32 clocks, U32 flags)
{
    U8 code[] = {flags & 1 ? 0xeb : 0xe4, 0xfd+i, 0xf0, 0xfc, 0xff};
    for (int j = 0; j < 5; ++j) A.ram[(pc+j) & 65535] = code[j];
    A.pc = pc;
    A.clock = clock;
    A.control = flags & 2 ? 0 : 1u << i;
    A.timerTarget[i] = target;
    A.timerDiv[i] = div;
    A.timerOut[i] = 0;
    A.timerSeen[i] = clock;
    A.psw = A.stopped = spcOwed = 0;
    A.a = A.y = 255;
    for (int j = 0; j < 3; ++j) {
        spcGo(j ? 9 : clocks);
        *out++ = A.clock;
        *out++ = spcOwed;
        *out++ = A.pc;
        *out++ = A.psw;
        *out++ = A.a;
        *out++ = A.y;
        *out++ = A.timerSeen[i];
        *out++ = A.timerOut[i];
        *out++ = A.timerDiv[i];
        *out++ = A.stopped;
    }
    /* Write a new target after a long interval, then read twice. */
    ioWrite(0xfa+i, target ^ 0xff, A.clock+0x123456);
    *out++ = A.timerDiv[i];
    *out++ = A.timerOut[i];
    *out++ = ioRead(0xfd+i, A.clock+0x654321);
    *out++ = A.timerDiv[i];
    *out++ = ioRead(0xfd+i, A.clock+0x654321);
}
"""


def main():
    with TemporaryDirectory() as tmp:
        kernels = [build_ppu(Path(tmp), portable, WRAPPERS, "audio.S",
                             ("countdown", "timer"), "ag_spc_delay") for portable in (True, False)]
    rng = Random(49)
    cases = 0

    def compare(code, pc, value, clocks, psw, debt=0, start=0, measure=False, resume=0):
        nonlocal cases
        ram = bytearray(65552)
        ram[0x42 | ((psw & 32) << 3)] = value
        for i, byte in enumerate(code + b"\xff"):
            ram[(pc + i) & 65535] = byte
        args = (pc + start) & 65535, clocks, value, psw, debt, resume
        ref, asm = [run(k, "countdown", args, bytes(40), (bytes(ram),), measure, mutable=(0,))
                    for k in kernels]
        assert ref[0] == asm[0], (code, pc, args, ref[0][:40], asm[0][:40])
        if measure:
            print(f"SPC700 {code.hex()} 128 iterations: C {ref[1]}, PPC {asm[1]} instructions")
        cases += 1

    for code in (b"\xfe\xfe", b"\x6e\x42\xfd", b"\x1d\xd0\xfd", b"\xdc\xd0\xfd", b"\x9c\xd0\xfd"):
        cost = 7 if code[0] == 0x6e else 6
        for value, pc in product((0, 1, 2, 3, 127, 255), (0x200, 65535)):
            end = (value or 256) * cost - 2
            for clocks in (*range(16), *range(end - 4, end + 4), rng.randrange(end)):
                compare(code, pc, value, clocks, rng.randrange(256), rng.randrange(3))
        if code[1] == 0xd0:
            for value in (0, 1, 2, 90):
                compare(code, 0x200, value, 30, 0x81, start=1)
        # With a zero counter the loop takes 256 iterations. Stop well
        # before termination and on each side of a taken branch.
        for clocks in range(128 * cost - cost, 128 * cost + cost):
            compare(code, 0x200, 0, clocks, 0xff)
        compare(code, 0x200, 128, 128 * cost - 2, 0, measure=True)
    for addr, pc in ((0xf4, 512), (0xfd, 512), (0x42, 0x42), (0x42, 0x41)):
        compare(bytes([0x6e, addr, 0xfd]), pc, 9, 35, 0)
    compare(b"\x6e\x42\xfe", 0x40, 9, 35, 0)  # write changes displacement to -3
    compare(b"\x00\xfe\xfd", 0x200, 9, 35, 0)
    compare(b"\x00\xd0\xfd", 0x200, 9, 35, 0)
    # Polling loads, register compares, and immediate compares. Check
    # partially executed periods and the first taken or untaken branch.
    for op, addr, branch in product((0x78, 0xe4, 0xeb, 0x3e, 0x7e),
                                     (0xf4, 0xf5, 0xf6, 0xf7), (0xd0, 0xf0)):
        prefix = bytes((op, 0xcc, addr)) if op == 0x78 else bytes((op, addr))
        code = prefix + bytes((branch, 254-len(prefix)))
        for clocks in range(31):
            compare(code, 0xffff if clocks & 1 else 0x200, (0, 0xcc, 7)[clocks % 3],
                    clocks, rng.randrange(256) & ~32, rng.randrange(3))
        compare(code, 0xfffc, 0xcc, 145, 0xff)  # second direct page
        compare(code, 0x200, 7, 128, 1, start=len(prefix))
        compare(code, 0x200, 7, 128, 1, start=len(prefix), debt=3)
    for code in (b"\x78\xcc\xf4\xd0\xfb", b"\xe4\xf4\xd0\xfc",
                 b"\xeb\xf4\xd0\xfc", b"\x3e\xf4\xf0\xfc", b"\x7e\xf4\xf0\xfc"):
        compare(code, 512, 1, 128 * (9 if code[0] == 0x78 else 7), 0, measure=True)
        for first in range(60, 80):
            compare(code, 512, 1, first, 0, resume=30)
    print(f"PASS {cases} SPC700 delay runs, clock debt, I/O, self-modification, wraparound and ABI")
    check_words(kernels)
    check_timers(kernels)


def check_timers(kernels):
    cases = 0
    for i, target, start, clocks in product(range(3), (0, 1, 2, 7, 64, 255),
                                             (0, 15, 127, 0xfffffff0),
                                             (*range(16), 127, 128, 129, 1792, 32769)):
        div = (0, target-1 & 255, target, 255)[clocks % 4]
        pc = (512, 0xfffd, 0xfffe, 0xffff)[cases % 4]
        flags = (cases // 4) % 4
        args = i, target, div, start, pc, clocks, flags
        ref, ppc = [run(k, "timer", args, bytes(140), (), False)[0] for k in kernels]
        assert ref == ppc, (args, ref, ppc)
        cases += 1
    print(f"PASS {cases} SPC700 timer polls, branch debt, lowered targets, wrap and clear-on-read")


def check_words(kernels):
    rng = Random(51)
    cases = 0
    words = (0xba, 0xda, 0x3a, 0x1a, 0x7a, 0x9a, 0x5a)
    indirect = tuple(base + op for base in (0, 32, 64, 96, 128, 160, 192, 224) for op in (7, 23))
    for psw, op, addr in product((0, 0xff), words + indirect,
                                 (0, 1, 0x42, 0x43, 0xee, 0xef, 0xf4, 0xfc, 0xfd, 0xfe, 0xff)):
        ram = bytearray(65552)
        dp = (psw & 32) << 3
        ram[dp + addr] = rng.randrange(256)
        ram[dp + ((addr + 1) & 255)] = 0x80
        measure = addr == 0x42 and not psw and op in (*words, 0x97, 0xe7)
        value = 0 if op in indirect else rng.randrange(256)
        repeats = 64 if measure else 1
        code = bytes([op, addr]) * repeats + b"\xff"
        ram[512:512 + len(code)] = code
        args = 512, 1024, value, psw, 0, 0
        ref, asm = [run(k, "countdown", args, bytes(40), (bytes(ram),), measure, mutable=(0,))
                    for k in kernels]
        assert ref[0] == asm[0], (op, psw, addr, ref[0][:40], asm[0][:40])
        if measure:
            print(f"SPC700 {op:02x} x64: C {ref[1]}, PPC {asm[1]} instructions")
        cases += 1
    print(f"PASS {cases} SPC700 word and indirect operations, both pages, I/O and wrapping")


if __name__ == "__main__":
    main()
