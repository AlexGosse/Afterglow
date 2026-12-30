"""Check the Nintendont config writer on synthetic parsed launch records."""
from pathlib import Path
import random
import tempfile

from shelf_parse import build
from quick_input import SRC, compile_test, run
from check import DST


def main():
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        prelude, config = build(tmp, settings=True)
        c = prelude + """
#define HW_RVL
#define GC_CFG_SIZE 548
_Static_assert(sizeof(Favorite)==1620, "fixture layout");
unsigned long strtoul(const char *, char **, int);
#ifndef AFTERGLOW_PORTABLE
// Both paths call the same hex-only test stub.
unsigned long strtoul(const char *s, char **end, int base) {
    u32 v = 0;
    for (;;s++) {
        int x = *s;
        if (x >= '0' && x <= '9') x -= '0';
        else if ((x|32) >= 'a' && (x|32) <= 'f') x = (x|32)-'a'+10;
        else break;
        v = v*16+x;
    }
    *end = (char *)s;
    return v;
}
#endif
""" + config.replace("bool Favorite_GameCubeConfig(", "static bool Favorite_GameCubeConfig(") + """
void entry(Favorite *f, u32 extra, u8 *out, int offset) {
    out[0] = Favorite_GameCubeConfig(f,extra,out+4+offset);
}
"""
        state = compile_test(tmp, c, "gc_settings.S")
        rng = random.Random(735)
        path = b"usb:/games/Melee.iso"
        good = b"400,A,9,4,1,2,3,ff"
        cases = [(path, good, 0, 0)]
        cases += [(p, good, 0, 0) for p in (b"", b"sd", b":", b"usb:x", b":/"+b"a"*253)]
        cases += [(path, a, 0, 0) for a in (b"", good+b",", good[:-2], b","+good,
                  good.replace(b",", b";"), b"1"+good.replace(b"400", b""), good.replace(b",4,", b",5,"))]
        for i in range(100):
            v = [rng.getrandbits(32) for _ in range(8)]
            v[0] &= ~1
            v[3] = i % 5
            cases.append((rng.choice([b"sd:/", path, b"usb1:/x"]), b",".join(b"%x"%x for x in v),
                          rng.getrandbits(32), i % 4))
        for i, (p, a, extra, offset) in enumerate(cases):
            buf = bytearray(1620)
            buf[8:12] = b"GALE"
            buf[80:80+len(p)] = p
            buf[592:592+len(a)] = a
            buf[1616:] = len(a).to_bytes(4, "big")
            args = (SRC, extra, DST, offset)
            ref, before = run(state, "portable", args, bytes(buf), 556, DST, i == 0)
            out, after = run(state, "native", args, bytes(buf), 556, DST, i == 0)
            assert out == ref, (i, p, a, out[:32], ref[:32])
            if not i:
                assert out[0] == 1
                print("Config instructions with test libc", before, after)
        print("PASS", len(cases), "GameCube settings cases")


if __name__ == "__main__":
    main()
