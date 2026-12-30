"""Run the shelf folder matching loops against synthetic directory listings."""
from pathlib import Path
import random
import struct
import tempfile

from quick_input import ROOT, SRC, compile_test, run

DST = 0x300020


def build(tmp):
    patch = (ROOT / "nintendont/start-menu.patch").read_text()
    part = patch.split("+++ b/loader/source/shelffix.c\n")[1].split("diff --git")[0]
    src = "\n".join(s[1:] for s in part.splitlines() if s.startswith("+"))
    table = src[src.index("static const char *const order"):src.index("static const char *const *had")]
    fields = src[src.index("#if defined(__powerpc__)"):src.index("#ifdef AG_FIX_PPC\n_Static_assert(sizeof(WCHAR)")]
    index = src[src.index("#ifdef AG_FIX_PPC\ntypedef struct {\n\tu32 head"):src.index("static int oneFolder(")]
    folder = src[src.index("static int oneFolder("):]
    prepare = folder[folder.index("const char *const place"):folder.index("if (strcasecmp(place")]
    lookup = folder[folder.index("#ifdef AG_FIX_PPC\n\t\tif (ok && folderIndex)"):folder.index("if (!ok || known)")]
    c = """
#define HW_RVL
#define true 1
#define false 0
#define NULL ((void *)0)
typedef unsigned int u32;
typedef unsigned char u8;
typedef _Bool bool;
typedef int DIR;
static unsigned strlen(const char *s) { unsigned n=0; while (s[n]) n++; return n; }
static unsigned strcspn(const char *s, const char *end) {
    unsigned n=0;
    while (s[n] && s[n]!=end[0] && s[n]!=end[1]) n++;
    return n;
}
#ifdef AFTERGLOW_PORTABLE
static int strncmp(const char *a,const char *b,unsigned n) {
    while (n && *a && *a == *b) { a++; b++; n--; }
    return n ? *a - *b : 0;
}
static int strcmp(const char *a, const char *b) { return strncmp(a,b,~0u); }
static const char *strchr(const char *s,int c) {
    while (*s && *s != c) ++s;
    return *s ? s : NULL;
}
static void memcpy(char *d, const char *s, unsigned n) { while (n--) *d++ = *s++; }
extern int strncasecmp(const char *, const char *, unsigned);
extern int strcasecmp(const char *, const char *);
#else
static int fold(unsigned char c) { return c >= 65 && c <= 90 ? c+32 : c; }
int strncasecmp(const char *a, const char *b, unsigned n) {
    for (; n; ++a, ++b, --n) {
        int delta = fold(*a)-fold(*b);
        if (delta || !*a) return delta;
    }
    return 0;
}
int strcasecmp(const char *a, const char *b) { return strncasecmp(a,b,~0u); }
void *memset(void *p, int v, unsigned n) {
    volatile unsigned char *d = p;
    while (n--) *d++ = v;
    return p;
}
#endif
""" + table + fields + index + """
void entry(const char **had, int hadCount, int names, u8 *out, void *buffer) {
    u8 *seen = out + 4;
    const char *folder = had[hadCount];
#ifdef AG_FIX_PPC
    folderIndex = buffer;
#endif
    for (int j=0; j<hadCount; j++) seen[j] = 0;
""" + prepare + """
    *(int *)out = like;
    for (int j=0; j<names; j++) {
        const char *name = had[hadCount+1+j];
        bool known = false;
""" + lookup + """
        seen[hadCount+j] = known;
    }
}
"""
    return compile_test(tmp, c, ("shelf_fix.S", "shelf_path.S", "shelf_index.S"))


def main():
    rng = random.Random(2039)
    with tempfile.TemporaryDirectory() as tmp:
        state = build(Path(tmp))

        def check(records, folder, names, measure=False):
            strings = [*records, folder, *names]
            data = bytearray(4*len(strings))
            for i, s in enumerate(strings):
                struct.pack_into(">I", data, 4*i, SRC + len(data))
                data.extend(s.encode() + b"\0")
            args = (SRC, len(records), len(names), DST)
            size = 4 + len(records) + len(names)
            ref, before = run(state, "portable", (*args, 0), bytes(data), size, DST, measure)
            scratch = 0x400020
            limit = scratch + 1024 + len(records)*8
            state[0].mem_write(scratch-32, b"\xda" * (limit-scratch+64))
            for buffer in (scratch, 0):
                out, after = run(state, "native", (*args, buffer), bytes(data), size, DST, measure)
                assert ref == out, (folder, names, ref, out)
                if measure and buffer:
                    indexed = after
                elif measure:
                    print("Directory PPC instructions with synthetic libc (C, scan, indexed)", before, after, indexed)
                    assert indexed < min(before, after)
            for at in (scratch-32, limit):
                assert bytes(state[0].mem_read(at, 32)) == b"\xda"*32

        names = ["A", "a", "Mixed", "Other", "Ab", "AC", "x"*255, "猫", "", "not present"]
        paths = ["sd:/games", "usb:/games", "usb1:/games", "sd:/games2", "SD:/games", "/games"]
        lines = [f"GC\tid\tTitle\t{p}/{n}/disc.iso\tthumb\n" for p in paths for n in names[:-1]]
        lines += ["bad", "", "WII\t\t\tsd:/games/" + "x"*301, "GC\t\t\tsd:/games/A\n"]
        for folder in paths + ["sd:/missing", "usb:/GAMES"]:
            check(lines, folder, names)
            check([], folder, names)
        for _ in range(24):
            check(rng.choices(lines, k=rng.randrange(32)), rng.choice(paths), rng.choices(names, k=12))
        sample = [f"Game {i}" for i in range(64)]
        check([f"GC\tid\tTitle\tsd:/games/{n}/disc.iso\n" for n in sample], "sd:/games", sample, True)
        # Every title in one bucket. Two discs must both be marked seen.
        sample = [f"Abc{i:03}" for i in range(32)]
        check([f"GC\tid\tTitle\tsd:/games/{n}/{disc}\n" for n in sample for disc in (1, 2)],
              "sd:/games", sample, True)
        check(["GC\tid\tTitle\tsd:/games/" + "x"*length for length in (255, 256, 289, 290)],
              "sd:/games", ["x"*255])
        # Drive parsing stops at the first colon, even when it occurs after
        # a slash. Paths without a drive must still compare from byte zero.
        tricky = ["", "s", "sd", "sd:", "sd::", "://", "usb1:/", "/foo:", "usb:/foo:bar/"]
        for folder in tricky:
            entries = [f"GC\tid\tName\t{p}/A\tignored:/A" for p in tricky]
            entries += ["GC\tid\tName\t" + p + "/A\n:/other" for p in tricky]
            check(entries, folder, ["A", "", "foo:bar"])
        for _ in range(64):
            entries = ["\t\t\t" + "".join(rng.choices("sd:/a\t\n", k=rng.randrange(36)))
                       for _ in range(16)]
            check(entries, rng.choice(["", "sd:", "/", "usb:/a", "sd:/a"]), ["a", "sd", "", "s"])
        print("PASS 116 folder scans including duplicate names, drive aliases and allocation fallback")


if __name__ == "__main__":
    main()
