"""Check FatFs drive aliases, path boundaries and extensions on Broadway."""
from pathlib import Path
import random
import struct
import tempfile
from quick_input import ROOT, SRC, compile_test, run


def build(tmp):
    patch = (ROOT / "nintendont/start-menu.patch").read_text()
    part = patch.split("+/* usb1:/x and usb:/x")[1].split("+_Static_assert(sizeof(WCHAR)")[0]
    body = "\n".join(line[1:] for line in part.splitlines()[1:]).rsplit("#ifdef AG_FIX_PPC", 1)[0]
    code = """
typedef unsigned int u32;
typedef _Bool bool;
#define NULL ((void *)0)
#ifndef AFTERGLOW_PORTABLE
#define AG_FIX_PPC
static int fold(unsigned char c) { return c >= 65 && c <= 90 ? c+32 : c; }
int strncasecmp(const char *a, const char *b, unsigned n) {
    for (; n; ++a, ++b, --n) {
        int delta = fold(*a)-fold(*b);
        if (delta || !*a) return delta;
    }
    return 0;
}
int strcasecmp(const char *a, const char *b) { return strncasecmp(a,b,~0u); }
#else
extern int strncasecmp(const char *, const char *, unsigned);
extern int strcasecmp(const char *, const char *);
static unsigned strlen(const char *s) { unsigned n=0; while (s[n]) n++; return n; }
static int strncmp(const char *a,const char *b,unsigned n) {
    while (n && *a && *a == *b) { a++; b++; n--; }
    return n ? *a - *b : 0;
}
static const char *strchr(const char *s,int c) {
    while (*s && *s != c) ++s;
    return *s ? s : NULL;
}
static unsigned strcspn(const char *s,const char *end) {
    unsigned n=0; while (s[n] && s[n]!=*end) n++; return n;
}
#endif
""" + body + """
void entry(const char **in, unsigned *out, unsigned n) {
    while (n--) {
        const char *path = *in++, *folder = *in++;
        out[0] = (unsigned)afterDrive(path);
        out[1] = sameDrive(path, folder);
        out[2] = (unsigned)entryOf(path, folder, out+3);
        out[4] = endsWith(path, folder);
        out += 5;
    }
}
"""
    return compile_test(tmp, code, "shelf_path.S")


def main():
    drives = ["", "sd:", "usb:", "usb1:", "SD:", "s", "sd", ":"]
    pairs = [(a + "/Games/Title/disc.iso", b + "/games") for a in drives for b in drives]
    pairs += [(a, b) for a in ("", "sd:", "/", "/foo/", "/FOO", "game.GCT", ".gct", "/fooX",
                                "usb:/foo//file", "/foo/\u732b/", "/foo/one:two") for b in
              ("", "/foo", "/foo/", "/fo", "/fooxx", "sd:/", ".gct", "/foo/\u732b")]
    rng = random.Random(2119)
    for _ in range(1024):
        p = "".join(rng.choices("abc:/XYZ", k=rng.randrange(30)))
        pairs.append((p, rng.choice([p, p[:rng.randrange(14)], p.swapcase(), ""])))
    with tempfile.TemporaryDirectory() as tmp:
        state = build(Path(tmp))
        for cases in [pairs, [("usb1:/games/title%d/file" % i, "usb:/games") for i in range(256)]]:
            data = bytearray(len(cases)*8)
            for i, s in enumerate(s for pair in cases for s in pair):
                struct.pack_into(">I", data, 4*i, SRC+len(data))
                data.extend(s.encode() + b"\0")
            args = (SRC, 0x300020, len(cases))
            measure = cases is not pairs
            ref, before = run(state, "portable", args, bytes(data), len(cases)*20, args[1], measure)
            out, after = run(state, "native", args, bytes(data), len(cases)*20, args[1], measure)
            for i, pair in enumerate(cases):
                assert ref[i*20:i*20+20] == out[i*20:i*20+20], pair
            if measure:
                print(f"Shelf paths, synthetic libc: C {before}, PPC {after}")
                assert after < before
        print("PASS", len(pairs)+256, "path pairs")


if __name__ == "__main__":
    main()
