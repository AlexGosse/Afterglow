"""Check shelf cover matching, executable lookup and launch cache pruning."""
from pathlib import Path
import random
import struct
import tempfile

from quick_input import ROOT, SRC, compile_test, run


def build(tmp):
    patch = (ROOT / "nintendont/start-menu.patch").read_text()
    scope = patch[patch.index("+++ b/loader/source/shelf.c"):]
    scope = "\n".join(line[1:] for line in scope.splitlines())
    item = scope[scope.index("enum { WANTED,"):scope.index("static char *text")]
    slots = scope[scope.index("typedef struct { void *pixels; int item; }"):scope.index("static CoverSlot slot")]
    match = scope[scope.index("bool Shelf_SetPicture("):]
    match = match[match.index("#ifdef AG_SHELF_NAV"):match.index("\t\tc = malloc(sizeof(Changed)")]
    match = match.replace("Changed *c;", "")
    program = scope[scope.index("bool Shelf_Program("):]
    program = program[program.index("const char *c;"):program.index("if (strncmp(items[i].line")]
    cover = scope[scope.index("// the fifth field"):scope.index("if (n < sizeof(path))")]
    prune = scope[scope.index("#ifdef AG_SHELF_NAV\n\tkeep = ag_shelf_prune"):]
    c = """
typedef unsigned char u8;
typedef unsigned int u32;
#define HW_RVL
#define COVERS_MAX 100
#define GAMES_MAX 1500
#define NULL ((void*)0)
#define VALID 1
#define false 0
static u32 strlen(const char *p) { u32 n=0; while (p[n]) ++n; return n; }
static int strncmp(const char *a, const char *b, int n) {
    for (int i=0; i<n; ++i) {
        if (a[i]!=b[i]) return 1;
        if (!a[i]) return 0;
    }
    return 0;
}
static const char *strchr(const char *p,int c) {
    while (*p && *p!=c) ++p;
    return *p ? p : NULL;
}
static const char *strstr(const char *p,const char *s) {
    while (*p) { if (!strncmp(p,s,strlen(s))) return p; ++p; }
    return NULL;
}
static u32 strcspn(const char *p,const char *s) {
    u32 n=0; while (p[n] && p[n]!=*s) ++n; return n;
}
""" + item + slots + """
static int lookup(const Item *items, int i, int count, u32 *out) {
    int state=VALID;
    float rested=1;
""" + program + """
    out[2]=c-items[i].line;
    out[3]=n;
    int best=i;
""" + cover + """
    out[4]=c-items[i].line;
    out[5]=n;
    return 1;
}
int entry(Item *items, int all, int slots, int sel, const char *path, u32 *out) {
    int state=VALID;
    int i;
    int keep=0;
    CoverSlot *slot=(CoverSlot*)(items+all);
    for (i=0; i<all; ++i) lookup(items,i,all,out+i*6);
""" + match + """
        out[i*6]=at-line;
        out[i*6+1]=end-line;
    }
""" + prune[:prune.index("#endif") + 6] + """
    out[all*6]=keep;
    return 1;
}
"""
    return compile_test(tmp, c, "shelf_fields.S")


def check(state):
    rng = random.Random(7549)
    records = []
    for sys in [b"WII", b"GC", b"GBA"]:
        for ident in [b"ABCD01", b"ABCD02", b"ABCD012", b"A"]:
            for extra in [b"", b"\tprog", b"\tp", b"\tplaypm=", b"\tx\tplaypm=1", b"\tplaypm", b"\tplaypm2"]:
                for pic in [b"", b"pic", b"a" * 127]:
                    records.append(b"\t".join([sys, ident, b"title", b"usb:/game", pic]) + extra)
    n = len(records)
    for path in [b"@WII/ABCD01", b"@GC/ABCD02", b"@WII/A", b"@WII/ABCD012",
                 b"usb:/game", b"usb:/game2", b"usb:/gam", b"@GBA/ABCD01"]:
        for slots in [[], [-1], [0], [2, -1, 3, 3], [rng.randrange(-1, n) for _ in range(100)]]:
            header = 88 * n + 8 * len(slots)
            strings = bytearray(path + b"\0")
            data = bytearray()
            for line in records:
                data += struct.pack(">IIBBh64sfff", SRC + header + len(strings),
                                    0x500000, 1, 0, 0, b"title", 0, 0, 0)
                strings.extend(line + b"\0")
            data += b"".join(struct.pack(">Ii", 0x400000, i) for i in slots)
            data += strings
            data += bytes(-len(data) % 4)
            args = [SRC, n, len(slots), 3, SRC + header, SRC + len(data)]
            data += b"\xff" * (n * 24 + 4)
            ref, _ = run(state, "portable", args, bytes(data), len(data), SRC)
            asm, _ = run(state, "native", args, bytes(data), len(data), SRC)
            assert ref == asm, (path, slots, next(i for i, (x, y) in enumerate(zip(ref, asm)) if x != y))
    print("shelf field cases", n * 40)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        check(build(Path(temp)))
