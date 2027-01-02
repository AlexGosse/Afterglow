"""Compare direct shelf metadata extraction to Favorite_Parse on big-endian PPC."""
from pathlib import Path
import random
import struct
import tempfile

from quick_input import ROOT, SRC, compile_test, run


def build(tmp, whole=False, launch=False, settings=False):
    patch = (ROOT / "nintendont/start-menu.patch").read_text()
    patch = "\n".join(line[1:] for line in patch.splitlines())
    end = patch.index("} Favorite;") + len("} Favorite;")
    favorite = patch[patch.rindex("typedef struct", 0, end):end]
    start = patch.index("++ b/loader/source/favorite.c")
    first = patch.index("#if defined(__powerpc__)", start)
    parse = patch[first:patch.index("#if defined(__powerpc__)", first+1)]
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
static char *strchr(const char *s, int c) { while (*s && *s!=c) ++s; return *s ? (char *)s : NULL; }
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
""" + favorite
    if settings:
        start = first + len(parse)
        return c, patch[start:patch.index("\niff --git ", start)]
    prelude = c
    c += "\n#ifdef AFTERGLOW_PORTABLE\n" + parse + "\n#endif\n" + item + list_decl + add + """
void entry(char *line, int n, Item *out, u32 *results) {
    List l = {line, out, 0, -1};
    for (int i=0; i<n; ++i) {
        results[i] = addGame(&l, line, strlen(line));
        line += strlen(line) + 1;
    }
    results[n] = l.count;
}
"""
    if launch:
        c = prelude + "\n#define HW_RVL\n" + parse.replace("bool Favorite_Parse(", "static bool Favorite_Parse(") + """
void entry(char *data, int count, u32 *out) {
    for (int i=0; i<count; i++) {
        u32 len = strlen(data);
        *out = Favorite_Parse(data, (Favorite *)(out+1));
        data += len+1;
        out += 406;
    }
}
"""
        return compile_test(tmp, c, "favorite_parse.S")
    if whole:
        start = scope.index("#ifdef AG_SHELF_NAV\n\textern bool ag_shelf_read")
        loop = scope[start:scope.index("addOnline(l, ", start)]
        hide = scope[scope.index("static void hideOwn("):scope.index("/* ------------------------------------------------------------ Slippi Online")]
        melee = patch[patch.index("static inline bool Favorite_IsMelee("):].split("#endif")[0]
        c = c[:c.index("void entry(")] + """
#define FOLDERS_MAX 32
#ifdef AFTERGLOW_PORTABLE
extern char *strdup(const char *);
int memcmp(const void *a, const void *b, __SIZE_TYPE__ n) {
    const u8 *s=a, *t=b;
    while (n--) if (*s++ != *t++) return 1;
    return 0;
}
""" + melee + """
#else
void *memmove(void *to, const void *from, unsigned n) {
    u8 *d=to; const u8 *s=from;
    while (n--) *d++ = *s++;
    return to;
}
static int remaining;
char *strdup(const char *s) { return remaining-- ? (char *)s : NULL; }
#endif
""" + hide + """
static bool readRows(List *l, int games, int withFolders, char **folder, int *num) {
    char *line, *next;
    #define folders (*num)
""" + loop + """
    #undef folders
    hideOwn(l);
    return true;
}
void entry(char *text, int games, int withFolders, int prior, int capacity, u32 *out) {
    List l = {text, (Item *)(out + 36), 0, -1};
#ifndef AFTERGLOW_PORTABLE
    remaining = capacity;
#else
    extern void setCapacity(int);
    setCapacity(capacity);
#endif
    out[0] = readRows(&l, games, withFolders, (char **)(out+3), &prior);
    out[1] = l.count;
    out[2] = prior;
    out[35] = l.own;
}
#ifndef AFTERGLOW_PORTABLE
void setCapacity(int n) { remaining = n; }
#endif
"""
        return compile_test(tmp, c, ("shelf_parse.S", "shelf_read.S"))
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


def check_rows(state):
    game = b"WII\tRSBE01\tBrawl\tusb:/wbfs/Brawl\tthumb"
    folder = b"#folder\tusb:/wbfs"
    rng = random.Random(674)
    total = 0

    def compare(body, games=1, keep=1, previous=0, capacity=32, measure=False):
        nonlocal total
        text = b"#shelf 1\t1\t12345678\n" + body + b"\0"
        text += bytes(-len(text) % 4)
        output = SRC + len(text)
        data = text + b"\xcd" * (144 + games * 88)
        args = [SRC, games, keep, previous, capacity, output]
        ref, before = run(state, "portable", args, data, len(data), SRC, measure)
        asm, after = run(state, "native", args, data, len(data), SRC, measure)
        assert ref == asm, (body[:120], games, keep, previous, capacity)
        total += 1
        if measure:
            print("Shelf read", games, "games, synthetic libc, C and PPC", before, after)
            assert after < before
        return struct.unpack_from(">III", asm, len(text))

    for ending in (b"\n", b"\r\n", b"\rignored\r\n"):
        valid = ending.join([b"", b"#comment", folder, game, b""])
        assert compare(valid) == (1, 1, 1)
        assert compare(valid[:-1])[0] == 0
        assert compare(valid, keep=0, previous=1) == (1, 1, 1)
        assert compare(valid, keep=0)[0] == 0
        assert compare(valid, capacity=0)[0] == 0
        assert compare(valid, previous=32)[0] == 0
        assert compare(valid, games=2)[0] == 0
    options = [game, b"", folder, b"#", b"#folder", b"#folder\t", b"#other", b"bad",
               b"\r" + game, game + b"\rjunk", game + b"X" * 2048]
    for _ in range(80):
        body = b"\n".join(rng.choices(options, k=10)) + b"\n"
        compare(body, rng.randrange(1, 4), rng.randrange(2), rng.choice([0, 1, 31]), rng.randrange(4))
    assert compare(folder + b"\n" + (game+b"\n")*512, 512, measure=True) == (1, 512, 1)
    hundred = [b"WII\tR%03d01\tGame %03d\tusb:/wbfs/Game %03d/game.wbfs\tcovers/R%03d01.png"
               % (i, i, i, i) for i in range(100)]
    assert compare(b"\n".join([folder, *hundred, b""]), 100, measure=True) == (1, 100, 1)
    melee = b"GC\tGALE01\tMelee\tsd:/games/Melee"
    app = b"APP\t\tMelee Settings\tsd:/apps/settings"
    for i in range(6):
        for j in range(6):
            if i == j:
                continue
            rows = [game]*6
            rows[i], rows[j] = melee, app
            assert compare(b"\n".join([folder, *rows, b""]), 6) == (1, 5, 1)
    for ident in (b"GALE0", b"GALE011", b"GALP01", b"gale01", b""):
        line = melee.replace(b"GALE01", ident)
        assert compare(b"\n".join([folder, app, line, b""]), 2) == (1, 2, 1)
    assert compare(b"\n".join([folder, app, app, melee, b""]), 3) == (1, 2, 1)
    print("PASS", total, "shelf row streams, truncation, folder limits and duplication failures")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        check(build(Path(temp)))
        check_rows(build(Path(temp), whole=True))
