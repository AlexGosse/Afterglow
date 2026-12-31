"""Compare 65C816 stack data, flags, bus callbacks and timing across all five modes."""
from itertools import product
from random import Random

from snes_color import run
from snes_shifts import WRAPPER, build_dispatch

STACK = (0x08, 0x28, 0x48, 0x68, 0xda, 0xfa, 0x5a, 0x7a, 0x8b, 0xab, 0x4b,
         0x0b, 0x2b, 0xf4, 0xd4, 0x62, 0x20, 0x60, 0x22, 0x6b)
EXTRA = {0xf4: b"\xcd\xab", 0xd4: b"\x01", 0x62: b"\xff\x8f",
         0x20: b"\x04\x00\xdb\x60", 0x22: b"\x05\x00\x01\xdb\x6b"}


def main():
    wrapper = WRAPPER.replace("0x1ff, d, 0,", "d, 0x1ffe, 0x650000,")
    kernels = build_dispatch(STACK, "PPC_STACK", wrapper)
    rng = Random(0x1ff)
    data = rng.randbytes(65536) + bytes(256)
    cases = 0
    totals = [0, 0]

    def compare(code, flags, s, left, slow, label=None):
        nonlocal cases
        args = flags | 0xcf, 0x9a73, 0x5a if flags & 16 else 0x7654, s, left, slow
        ref, fast = [run(k, "execute", args, data, (code + b"\xdb",), bool(label)) for k in kernels]
        assert ref[0] == fast[0], (code[:12], args, ref[0][-256:], fast[0][-256:])
        cases += 1
        if label:
            print(f"{label} flags {flags:03x}: C {ref[1]}, PPC {fast[1]}")
            totals[0] += ref[1]
            totals[1] += fast[1]

    for flags in (0, 16, 32, 48, 304):
        stacks = (0x100, 0x101, 0x102, 0x103, 0x17f, 0x1fc, 0x1fd, 0x1fe, 0x1ff)
        if flags != 304:
            stacks += (0, 1, 2, 0x1ffe, 0x1fff, 0x2000, 0x2001, 0xfffe, 0xffff)
        for op, s, slow in product(STACK, stacks, range(4)):
            if op in (0x60, 0x6b):
                continue  # returns are executed after calls below
            code = bytes([op]) + EXTRA.get(op, b"")
            for left in (1, 20, 21, 28, 29, 40, 41, 140):
                # Native-width long calls in emulation mode may leave page 1.
                # Stop before fetching a return address from the wrong page.
                if op == 0x22 and flags == 304 and s < 0x103 and left > 54:
                    continue
                compare(code, flags, s, left, slow)
        for label, block in (
            ("registers", bytes.fromhex("48 da 5a 7a fa 68")),
            ("bank", bytes.fromhex("8b 4b ab ab")),
            ("direct", bytes.fromhex("0b 2b")),
            ("effective", bytes.fromhex("f4 34 12 2b 62 01 00 2b")),
            ("status", bytes.fromhex("08 28")),
        ):
            compare(block*128, flags, 0x1ff, 60000, 0, label)
        for call, ret, label in ((b"\x20\x00\x04", b"\x60", "JSR/RTS"),
                                 (b"\x22\x00\x04\x01", b"\x6b", "JSL/RTL")):
            code = (call*128 + b"\xdb").ljust(1024, b"\xdb") + ret
            compare(code, flags, 0x1ff, 60000, 0, label)
    print(f"35 stack chains, C {totals[0]}, PPC {totals[1]}")
    assert totals[1] < totals[0]
    print(f"PASS {cases} SNES stack comparisons")
    check_interrupts()


def check_interrupts():
    # Exercise interrupt entry separately so vector callbacks can inspect
    # the completed stack before the first handler opcode runs.
    wrapper = WRAPPER.replace("cpu_run(&C);", """
    C.r.s = d;
    C.r.pc = a;
    C.r.k = 0xab0000;
    C.lowSize = slow & 4 ? 0 : 8192;
    interrupt(&C, x);
    """).replace("*trace++ = at; *trace++ = C.left;", """
    *trace++ = at; *trace++ = C.left;
    *trace++ = C.r.s; *trace++ = C.r.p;
    *trace++ = C.r.k; *trace++ = ram[(C.r.s + 1) & 65535];
    """)
    kernels = build_dispatch((0xea,), "PPC_STACK", wrapper)
    rng = Random(0xffea)
    data = rng.randbytes(65536) + bytes(256)
    count = 0
    for flags in (0, 16, 32, 48, 304):
        stacks = (0x100, 0x101, 0x102, 0x103, 0x1fe, 0x1ff)
        if flags != 304:
            stacks += (0, 1, 2, 3, 4, 0x1ffe, 0x1fff, 0x2000, 0x2001, 0xfffe, 0xffff)
        for stack, vector, slow in product(stacks, (10, 14), range(8)):
            args = flags | (rng.randrange(256) & 0xcf), rng.randrange(65536), vector, stack, 9, slow
            measure = stack == 0x1ff and vector == 10 and slow == 0
            ref, ppc = [run(k, "execute", args, data, (), measure) for k in kernels]
            assert ref[0] == ppc[0], args
            if measure:
                print(f"Interrupt flags {flags:03x}: C {ref[1]}, PPC {ppc[1]}")
            count += 1
    print(f"PASS {count} IRQ/NMI frames, mapped and unmapped stack writes and vector reads.")


if __name__ == "__main__":
    main()
