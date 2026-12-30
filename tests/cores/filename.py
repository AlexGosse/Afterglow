"""Compare FatFs filename conversion, including partial writes on failure."""
from pathlib import Path
import random
import struct
import tempfile

from quick_input import ROOT, SRC, compile_test, run

DST = 0x300020


def build(tmp):
    patch = (ROOT / "nintendont/start-menu.patch").read_text()
    part = patch.split("+++ b/loader/source/shelffix.c\n")[1]
    part = part[part.rindex("+#ifdef AG_FIX_PPC", 0, part.index("+static bool toUTF8(")):part.index("+/* ----------", part.index("+static bool toUTF8("))]
    body = "\n".join(line[1:] for line in part.splitlines())
    code = """
typedef unsigned short WCHAR;
typedef unsigned int u32;
typedef _Bool bool;
#define true 1
#define false 0
#ifndef AFTERGLOW_PORTABLE
#define AG_FIX_PPC
#endif
""" + body + """
void entry(const WCHAR *name, char *out, u32 size) {
    *out = toUTF8(name, out+1, size);
}
"""
    return compile_test(tmp, code, "filename.S")


def main():
    rng = random.Random(850)
    with tempfile.TemporaryDirectory() as tmp:
        state = build(Path(tmp))

        def check(chars, size, measure=False):
            data = struct.pack(f">{len(chars)+1}H", *chars, 0)
            args = [SRC, DST, size]
            a, before = run(state, "portable", args, data, max(size, 1)+1, DST, measure)
            b, after = run(state, "native", args, data, max(size, 1)+1, DST, measure)
            assert a == b, (chars, size, a, b)
            if measure:
                print(f"Filename {len(chars)} units: C {before}, PPC {after}")
                assert after < before

        for chars in ([], [31], [32, 127, 128, 2047, 2048, 65535],
                      [0xd800, 0xdc00], [0xdbff, 0xdfff], [0xd800],
                      [0xd800, 0xd800, 0xdc00, 0xdfff], [0xd7ff, 0xe000]):
            for cap in range(24):
                check(chars, cap)
        for i in range(128):
            check([rng.randrange(65536) for _ in range(i)], rng.randrange(400))
        check(list(b"Super Mario Galaxy 2 [SB4E01].wbfs"), 300, True)
        check([0x65e5, 0x672c, 0x8a9e, 0xd83c, 0xdf00] * 32, 600, True)
        print("PASS 322 FatFs filename cases")


if __name__ == "__main__":
    main()
