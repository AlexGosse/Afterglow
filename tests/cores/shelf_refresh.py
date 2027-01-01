"""Check cover reuse and file order after a shelf refresh on PowerPC."""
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
    lists = scope[scope.index("typedef struct { char *text; Item *items;"):scope.index("static List fresh;")]
    retain = scope[scope.index("#ifdef AG_SHELF_NAV\n\tag_shelf_retain"):scope.index("\ttaken = false;")]
    rebind = scope[scope.index("#ifdef AG_SHELF_NAV\n\tag_shelf_rebind"):]
    lines = scope[scope.index("#ifdef AG_SHELF_NAV\n\tif (line != NULL)\n\t\tag_shelf_lines"):]
    c = """
typedef unsigned char u8;
typedef unsigned int u32;
#define HW_RVL
#define COVERS_MAX 100
#define GAMES_MAX 1500
#define NULL ((void*)0)
static int strcmp(const char *a, const char *b) {
    while (*a && *a == *b) { a++; b++; }
    return *a - *b;
}
""" + item + slots + lists + """
void entry(Item *items, int count, int newCount, int slots, int own, int accept) {
    List fresh = {NULL, items + count + (own >= 0), newCount, -1};
    CoverSlot *slot = (CoverSlot *)(fresh.items + newCount);
    const char **line = (const char **)(slot + slots);
    int all = count + (own >= 0);
    short *to = (short *)(line + all);
    int i, k;
""" + retain + "\nif (accept) {\n" + rebind[:rebind.index("#endif") + 6] + """
}
{
""" + lines[:lines.index("#endif") + 6] + """
}
}
"""
    return compile_test(tmp, c, "shelf_refresh.S")


def check(state):
    rng = random.Random(110)

    def compare(old, new, slots, own=-1, accept=1, collide=False, count=False):
        strings = bytearray()
        header_size = 88 * (len(old) + len(new)) + 8 * len(slots) + 4 * len(old) + 2 * len(slots)

        def item(n):
            title = b"SAME TITLE" if collide else f"Game {n}".encode()
            addr = SRC + header_size + len(strings)
            strings.extend(b"WII\t" + str(n).encode() + b"\t" + title + b"\tpath\tcover\0")
            return struct.pack(">IIBBh64sfff", addr, 0, 0, 1, 0, title, 0, 0, 0)

        data = b"".join(item(n) for n in old + new)
        data += b"".join(struct.pack(">Ii", 0x700000 + 32 * i, index) for i, index in enumerate(slots))
        data += b"\xa5" * (header_size - len(data)) + strings
        args = [SRC, len(old) - (own >= 0), len(new), len(slots), own & 0xffffffff, accept]
        ref, a = run(state, "portable", args, data, len(data), SRC, count)
        asm, b = run(state, "native", args, data, len(data), SRC, count)
        assert asm == ref, (len(old), len(new), slots, own, accept)
        assert asm[header_size:] == strings
        if count:
            print("shelf refresh C/PPC instructions with synthetic strcmp", a, b)

    compare([], [], [])
    compare([1], [], [-1, 0], own=0)
    compare([3, 2, 1], [1, 2, 1, 3], [0, 2, -1, 2, 1], own=2, collide=True)
    compare([1, 2, 1], [2, 1], [0, 1, 2], own=1, accept=0)
    for _ in range(50):
        old = [rng.randrange(30) for _ in range(rng.randrange(1, 80))]
        new = [rng.randrange(30) for _ in range(rng.randrange(80))]
        slots = [rng.randrange(-1, len(old)) for _ in range(rng.randrange(101))]
        compare(old, new, slots, rng.randrange(-1, len(old)), rng.randrange(2), rng.randrange(2))
    old = list(range(1500))
    new = list(reversed(old))
    compare(old, new, list(range(100)), count=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        check(build(Path(temp)))
