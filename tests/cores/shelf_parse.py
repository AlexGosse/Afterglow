"""Compare direct shelf metadata extraction to Favorite_Parse on big-endian PPC."""
from pathlib import Path
import random
import struct
import tempfile

from quick_input import ROOT, SRC, compile_test, run


def build(tmp):
    patch = (ROOT / "nintendont/start-menu.patch").read_text()
    patch = "\n".join(line[1:] for line in patch.splitlines())
    end = patch.index("} Favorite;") + len("} Favorite;")
    favorite = patch[patch.rindex("typedef struct", 0, end):end]
    start = patch.index("static bool take(char *to, u32 size, const char *from)")
    parse = patch[start:patch.index("static void put32(", start)]
    scope = patch[patch.index("enum { GAMECUBE, WII, SNES, NES, N64, GBA, EXTRAS, SYSTEMS };"):]
    item = scope[:scope.index("static char *text")]
    list_decl = scope[scope.index("typedef struct { char *text; Item *items;"):scope.index("static List fresh;")]
    add = scope[scope.index("static bool addGame("):scope.index("/* Melee's settings are in Afterglow")]
    # The freestanding harness needs just the libc calls used in the reference.
    c = """
typedef unsigned int u32;
typedef unsigned char u8;
typedef _Bool bool;
#define true 1
#define false 0
#define NULL ((void*)0)
static u32 strlen(const char *s) { const char *p=s; while (*p) ++p; return p-s; }
static char *strchr(char *s, int c) { while (*s && *s!=c) ++s; return *s ? s : NULL; }
static u32 strcspn(char *s, const char *chars) {
    u32 n=0; while (s[n] && s[n]!=*chars) ++n; return n;
}
static int strncmp(const char *a, const char *b, u32 n) {
    for (u32 i=0; i<n; ++i) {
        if (a[i]!=b[i]) return 1;
        if (!a[i]) return 0;
    }
    return 0;
}
static int strcmp(const char *a, const char *b) { return strncmp(a,b,~0u); }
static void snprintf(char *out, u32 n, const char *fmt, const char *s) {
    while (--n && *s) *out++ = *s++;
    *out = 0;
}
static void strcpy(char *dst, const char *src) { while ((*dst++ = *src++)); }
#ifdef AFTERGLOW_PORTABLE
void *memcpy(void *dst, const void *src, u32 n) {
    for (u32 i=0;i<n;++i) ((u8*)dst)[i]=((const u8*)src)[i];
    return dst;
}
void *memset(void *dst, int v, u32 n) {
    for (u32 i=0;i<n;++i) ((u8*)dst)[i]=v;
    return dst;
}
#define memmove memcpy
#else
#define AG_SHELF_NAV
#endif
""" + favorite + "\n#ifdef AFTERGLOW_PORTABLE\n" + parse + "\n#endif\n" + item + list_decl + add + """
void entry(char *line, int n, Item *out, u32 *results) {
    List l = {line, out, 0, -1};
    for (int i=0; i<n; ++i) {
        results[i] = addGame(&l, line);
        line += strlen(line) + 1;
    }
    results[n] = l.count;
}
"""
    return compile_test(tmp, c, "shelf_parse.S")


def check(state):
    rng = random.Random(65537)
    systems = [b"GC", b"WII", b"SNES", b"NES", b"N64", b"GBA", b"APP"]
    fields = [b"GC", b"GG1234", b"Caf\xc3\xa9", b"usb1:/games/item", b"thumb", b"program"]
    cases = [b"\t".join(fields[:n]) for n in range(7)]
    cases += [b"\t".join([sys, *fields[1:]]) for sys in systems + [b"G", b"GCX", b"wii", b""]]
    for i, size in [(1, 8), (2, 64), (3, 256), (4, 128), (5, 128)]:
        for n in [0, 1, size - 1, size, size + 1]:
            cases.append(b"\t".join([*fields[:i], b"a" * n, *fields[i + 1:]]))
    for n in [61, 62, 63]:
        cases.append(b"NES\t\t" + b"x" * n + b"\xc3\xa9\tpath")
    for size in [2047, 2048]:
        cases.append(b"APP\t\tt\tp\t" + b"a" * (size - 9))
    alphabet = bytes(i for i in range(1, 256) if i not in (9, 10, 13))
    for _ in range(200):
        title = bytes(rng.choices(alphabet, k=rng.randrange(100)))
        row = [rng.choice(systems), b"ID", title, b"path", rng.choice([b"", b"pic"])]
        row += [b"extra"] * rng.randrange(33)
        cases.append(b"\t".join(row))

    records = b"".join(line + b"\0" for line in cases)
    records += bytes(-len(records) % 4)
    n = len(cases)
    dest = SRC + len(records)
    results = dest + n * 88
    data = records + b"\xcd" * (n * 88 + (n + 1) * 4)
    args = [SRC, n, dest, results]
    ref, _ = run(state, "portable", args, data, len(data), SRC)
    asm, _ = run(state, "native", args, data, len(data), SRC)
    assert ref == asm, next(i for i, (x, y) in enumerate(zip(ref, asm)) if x != y)
    assert asm[:len(records)] == records
    accepted = struct.unpack(">I", asm[-4:])[0]
    assert 0 < accepted < n
    print("shelf records passed", n, "accepted", accepted)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        check(build(Path(temp)))
