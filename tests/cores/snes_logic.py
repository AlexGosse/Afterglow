"""65C816 logical operations, loads and stores in all accumulator widths."""
from itertools import product
from random import Random

from snes_color import run
from snes_shifts import build_dispatch

# Low opcode bits shared by ORA, AND, EOR, LDA and (except immediate) STA.
MODES = {
    0x01: 1, 0x03: 1, 0x05: 1, 0x07: 1, 0x09: 1, 0x0d: 2, 0x0f: 3,
    0x11: 1, 0x12: 1, 0x13: 1, 0x15: 1, 0x17: 1, 0x19: 2, 0x1d: 2, 0x1f: 3,
}
OPS = {base+mode: length for base in (0, 32, 64, 128, 160)
       for mode, length in MODES.items() if base+mode != 0x89}


def main():
    kernels = build_dispatch(tuple(OPS), "PPC_LOGIC")
    rng = Random(0xa5)
    data = rng.randbytes(65536) + bytes(128)
    cases = 0
    totals = [0, 0]

    def compare(code, flags, a, x, d, left, slow, label=None):
        nonlocal cases
        args = flags, a, x, d, left, slow
        ref, fast = [run(k, "execute", args, data, (code + b"\xdb",), bool(label)) for k in kernels]
        assert ref[0] == fast[0], (args, code[:12], ref[0][-128:], fast[0][-128:])
        cases += 1
        if label:
            print(f"{label} flags {flags:02x}: C {ref[1]}, PPC {fast[1]}")
            totals[0] += ref[1]
            totals[1] += fast[1]

    for flags in (0, 16, 32, 48, 304):
        width = 1 if flags & 32 else 2
        for op, size in OPS.items():
            if op & 31 == 9:
                size = width
            for at, slow, x in product((0, 0xff, 0x1fff, 0xffff, 0xffffff), range(4), (0, 0x81)):
                code = bytes([op]) + at.to_bytes(3, "little")[:size]
                d = (at & 0xff00) | (1 if slow == 3 else 0)
                compare(code, flags | rng.choice((0, 0xcf)), rng.getrandbits(16), x, d,
                        rng.choice((1, 12, 18, 24, 40, 256)), slow)
        for op, at in product((0x09, 0x29, 0x49, 0xa9), (0, 1, 0x80, 0x8000, 0xffff)):
            code = bytes([op]) + at.to_bytes(2, "little")[:width] + b"\x85\x10"
            for left in (1, 6*(width+1), 6*(width+1)+1, 80):
                compare(code, flags | 0xcf, 0xff55, 0x23, 0x10, left, 3)
        # Stop on either side of each specialized dispatch, including
        # mapped callbacks and 16-bit transfers spanning the 8 KiB edge.
        for slow in range(4):
            read_cost = 12 if slow & 1 else 8
            for code, stop in (
                    (bytes.fromhex("a5 ff 85 01"), 12 + width*read_cost),
                    (bytes.fromhex("ad ff 1f 8d ff 3f"), 18 + width*read_cost),
                    (b"\xa9" + b"\xff"*width + b"\x29" + b"\x80"*width, 6*(width+1)),
            ):
                for left in (stop-1, stop, stop+1, stop+12, 200):
                    compare(code, flags | 0xcf, 0xabcd, 0x33, 0x1f00, left, slow)
        for label, block in (
                ("immediate", b"".join(bytes([op]) + rng.randbytes(width)
                                        for op in (0xa9, 0x29, 0x49, 0x09))),
                ("direct", bytes.fromhex("a5 06 25 04 45 02 05 08 85 20")),
                ("absolute", bytes.fromhex("ad 40 10 2d 50 10 4d 60 10 0d 70 10 8d 80 10")),
                ("indexed", bytes.fromhex("bd 40 10 39 50 10 5d 60 10 19 70 10 9d 80 10")),
                ("copy", bytes.fromhex("a5 40 85 80")),
        ):
            compare(block*128, flags, 0x7654, 17, 0x100, 50000, 0, label)
    print(f"25 logic/load/store chains, C {totals[0]}, PPC {totals[1]}")
    assert totals[1] < totals[0]
    print(f"PASS {cases} SNES logical operations and transfers")


if __name__ == "__main__":
    main()
