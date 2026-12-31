"""65C816 indexed transfer loops at page, compare and event boundaries."""
from itertools import product
from random import Random

from snes_color import run
from snes_shifts import WRAPPER, build_dispatch


def program(width, src, dst, limit, op):
    mask = (1 << (width * 8)) - 1
    code = bytearray([0xbd]) + src.to_bytes(2, "little")
    if op:
        code.append(op)
        code += (0xa579 & mask).to_bytes(width, "little")
    code.append(0x9d)
    code += dst.to_bytes(2, "little") + b"\xe8"*width
    code.append(0xe0)
    code += limit.to_bytes(2, "little")
    code += bytes([0xd0, 254-len(code), 0xdb])
    return bytes(code)


def main():
    wrapper = WRAPPER.replace("C.rd[8] = program;", """
        if (slow == 4) C.wr[2] = program;
        C.rd[8] = program;
    """)
    kernels = build_dispatch((0xbd, 0x9d, 0xe8, 0xe0, 0xd0, 0x49, 0x29, 0x09),
                             "PPC_INDEX_LOOP", wrapper)
    rng = Random(987)
    data = rng.randbytes(65536) + bytes(4096)
    cases = 0

    def compare(width, code, left, slow=0, x=0, memory=data, measure=False):
        nonlocal cases
        flags = (32 if width == 1 else 0) | 0xcf
        args = flags, 0xe17a, x, 0, left, slow
        ref, ppc = [run(k, "execute", args, memory, (code,), measure, mutable=(0,)) for k in kernels]
        assert ref[0] == ppc[0], (args, code.hex(), ref[0][-80:], ppc[0][-80:])
        if measure:
            print(f"SNES {width}-byte {code.hex()} C {ref[1]}, PPC {ppc[1]}")
            assert ppc[1] < ref[1]
        cases += 1

    for width in (1, 2):
        for op in (0, 0x49, 0x29, 0x09):  # OR is a similar-looking fallback.
            code = program(width, 257, 8195, 512, op)
            clocks = (len(code)-1)*6 + 18 + width*22
            for left in range(3*clocks - 5, 4*clocks + 5):
                compare(width, code, left)
            for src, dst in ((0x1ff9, 17), (1, 0x1ffb), (37, 38), (38, 37), (4, 4)):
                for slow, limit in product(range(4), (6, 17, 128)):
                    compare(width, program(width, src, dst, limit, op), 1010, slow, 2)
            if op != 0x09:
                compare(width, code, 16000, measure=True)
        # Page two mirrors the code. Preserve the CPX opcode during the
        # first store, then change its immediate so the second pass exits.
        code = program(width, 0, 0x4007, 128, 0)
        prefix = (b"\xe0\x02" if width == 1 else b"\xe8\xe0\x04\x00")
        compare(width, code, 1600, 4, memory=prefix + data[len(prefix):])
    print(f"PASS {cases} SNES indexed transfers, callbacks, overlap, code aliasing and clocks")


if __name__ == "__main__":
    main()
