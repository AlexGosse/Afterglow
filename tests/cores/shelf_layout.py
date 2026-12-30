"""Differential tests for both shelf grids, viewport search and row navigation."""
from pathlib import Path
import random
import struct
import tempfile

from unicorn.ppc_const import UC_PPC_REG_MSR
from quick_input import ROOT, SRC, compile_test, run


def build(tmp):
    patch = (ROOT / "nintendont/start-menu.patch").read_text()
    scope = patch[patch.index("+++ b/loader/source/shelf.c"):]
    scope = "\n".join(line[1:] for line in scope.splitlines())
    item = scope[scope.index("enum { WANTED,"):scope.index("static char *text")]
    dims = scope[scope.index("static float coverW("):scope.index("static float limit(")]
    layout = scope[scope.index("static bool has[SYSTEMS]"):scope.index("static void aim(")]
    nav = scope[scope.index("static int firstAtY("):scope.index("static void moveSystem(")]
    c = """
typedef unsigned char u8;
typedef unsigned int u32;
typedef _Bool bool;
#define true 1
#define SYSTEMS 7
#define memset __builtin_memset
#define fabsf __builtin_fabsf
#ifndef AFTERGLOW_PORTABLE
#define AG_SHELF_NAV
#endif
""" + item + """
static Item *items;
static int count;
static volatile int sel;
static float contentH;
static bool small;
""" + dims + layout + nav + """
void entry(Item *list, int n, int compact, int *out) {
    items = list;
    count = n;
    small = compact;
    layout();
    for (int i=0; i<SYSTEMS; i++) *out++ = has[i];
    *out++ = (int)contentH;
    *out++ = firstAtY(-1);
    *out++ = firstAtY(contentH);
    for (int i=0; i<count; ++i) {
        sel = i;
        moveRow(1);
        *out++ = sel;
        sel = i;
        moveRow(-1);
        *out++ = sel;
        *out++ = firstAtY(items[i].y);
        *out++ = firstAtY(items[i].y + 0.25f);
        *out++ = firstAtY(items[i].y - 0.25f);
    }
}
"""
    cpu, sym = compile_test(tmp, c, "shelf_layout.S")
    cpu.reg_write(UC_PPC_REG_MSR, cpu.reg_read(UC_PPC_REG_MSR) | 0x2000)
    return cpu, sym


def check(state):
    rng = random.Random(1479)
    for n in (0, 1, 5, 6, 7, 9, 10, 32, 100, 1500):
        for systems in ([0] * n, [i % 7 for i in range(n)], sorted(rng.randrange(7) for _ in range(n))):
            data = b"".join(struct.pack(">IIBBh64sfff", 0, 0, 0, sys, -1, b"title", -1, -1, 0.75)
                            for sys in systems) + bytes(40 + 20 * n)
            for small in (0, 1):
                args = [SRC, n, small, SRC + 88 * n]
                count = n == 100 and systems[-1] == 6
                ref, a = run(state, "portable", args, data, len(data), SRC, count)
                asm, b = run(state, "native", args, data, len(data), SRC, count)
                assert asm == ref, (n, small, next(i for i, (x, y) in enumerate(zip(ref, asm)) if x != y))
                if count:
                    print("shelf geometry and navigation C/PPC instructions", small, a, b)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        check(build(Path(temp)))
