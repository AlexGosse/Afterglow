"""Exercise all 65C816 comparisons and bit tests with mixed memory and branch timing."""
from itertools import product
from random import Random

from snes_color import run
from snes_shifts import build_dispatch

# Number of operand bytes, before widening immediates.
OPERANDS = {
    0xc1: 1, 0xc3: 1, 0xc5: 1, 0xc7: 1, 0xc9: 1, 0xcd: 2, 0xcf: 3,
    0xd1: 1, 0xd2: 1, 0xd3: 1, 0xd5: 1, 0xd7: 1, 0xd9: 2, 0xdd: 2, 0xdf: 3,
    0xe0: 1, 0xe4: 1, 0xec: 2, 0xc0: 1, 0xc4: 1, 0xcc: 2,
    0x24: 1, 0x2c: 2, 0x34: 1, 0x3c: 2, 0x89: 1,
    0x04: 1, 0x0c: 2, 0x14: 1, 0x1c: 2,
}
IMMEDIATE = (0xc9, 0xc0, 0xe0, 0x89)
BRANCHES = (0xd0, 0xf0, 0x90, 0xb0, 0x10, 0x30, 0x50, 0x70)


def main():
    kernels = build_dispatch((*OPERANDS, *BRANCHES), "PPC_COMPARE")
    rng = Random(0xc9)
    data = rng.randbytes(65536) + bytes(128)
    cases = 0
    totals = [0, 0]

    def compare(code, flags, a, x, d=0, left=100, slow=0, measure=False):
        nonlocal cases
        args = flags, a, x, d, left, slow
        ref, fast = [run(k, "execute", args, data, (code + b"\xdb\xdb",), measure) for k in kernels]
        assert ref[0] == fast[0], (args, code[:10], ref[0][-128:], fast[0][-128:])
        cases += 1
        if measure:
            print(f"SNES {code[0]:02x}/{code[-2]:02x} flags {flags:02x} C {ref[1]}, PPC {fast[1]}")
            totals[0] += ref[1]
            totals[1] += fast[1]

    values = (0, 1, 0x7f, 0x80, 0xff, 0x100, 0x7fff, 0x8000, 0xffff)
    for flags in (0, 16, 32, 48, 304):
        index_mask = 255 if flags & 16 else 65535
        for op in IMMEDIATE:
            size = 1 if flags & (16 if op in (0xc0, 0xe0) else 32) else 2
            for i, (reg, operand) in enumerate(product(values, repeat=2)):
                instr = bytes([op]) + operand.to_bytes(2, "little")[:size]
                for left in (1, (size+1)*6, (size+1)*6+1, (size+3)*6, 100):
                    branch = BRANCHES[i % len(BRANCHES)]
                    compare(instr + bytes([branch, 1]), flags | (0xcf if i & 1 else 0),
                            reg, (reg ^ (0x45 if op == 0xc0 else 0)) & index_mask, left=left)
            if flags in (0, 48) and op != 0x89:
                for branch in BRANCHES[:4]:
                    code = b"".join(bytes([op]) + rng.randbytes(size) + bytes([branch, 0])
                                    for _ in range(256))
                    compare(code, flags, 0x4567, 0x73, left=16000, measure=True)
        for op, size in OPERANDS.items():
            if op in IMMEDIATE:
                continue
            for at, slow, x in product((0, 0xff, 0x1fff, 0xffff, 0xffffff), range(4), (0, 0x81)):
                code = bytes([op]) + at.to_bytes(3, "little")[:size]
                d = (at & 0xff00) | (1 if slow == 3 else 0)
                compare(code + bytes([rng.choice(BRANCHES), 1]), flags | rng.choice((0, 0xcf)),
                        rng.getrandbits(16), x, d, rng.choice((1, 24, 40, 256)), slow)
    print(f"24 compare/branch chains, C {totals[0]}, PPC {totals[1]}")
    assert totals[1] < totals[0]
    print(f"PASS {cases} SNES comparisons, BIT, TRB and TSB across all widths")


if __name__ == "__main__":
    main()
