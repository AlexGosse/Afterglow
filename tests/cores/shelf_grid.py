"""Verify the order and geometry of shelf draw calls and pointer selections."""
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
    point = scope[scope.index("bool edge = false;"):scope.index("// pointing at the top")]
    grid = scope[scope.index("#ifdef AG_SHELF_NAV\nextern void ag_shelf_grid"):]
    grid = grid[:grid.index("\n\t{\n\t\tconst Item *t = &items[sel]")]
    c = """
typedef unsigned char u8;
typedef _Bool bool;
#define false 0
#define TOP 62.f
#define BOTTOM 411.f
#define VIEW (BOTTOM - TOP)
#define SOFT 0
#define Draw_Clip(x,y) ((void)0)
#define Draw_Ease(dt,speed) (dt)
#define floorf(x) ((float)(int)(x))
#ifndef AFTERGLOW_PORTABLE
#define AG_SHELF_NAV
#endif
""" + item + """
typedef struct { int px, py, pointer, moved; float dt; } PageInput;
static Item *items;
static int count, small;
static volatile int sel;
static float scroll;
static float *log;
static const int name[] = {0,1,2,3,4,5,6};
static int firstAtY(float y) {
    int i=0; while (i<count && items[i].y<y) ++i; return i;
}
static void Draw_Text(int font,int sys,float x,float y,unsigned color,float align) {
    *log++ = -1;
    *log++ = sys;
    *log++ = x;
    *log++ = y;
}
static void drawCover(const Item *t,float x,float y,float w,float h,bool on) {
    *log++ = t-items;
    *log++ = x;
    *log++ = y;
    *log++ = w;
    *log++ = h;
}
""" + dims + """
static void select_item(const PageInput *in) {
""" + point + """
}
""" + grid + """
}
void entry(Item *list, int n, int compact, int selected, float *params) {
    items=list; count=n; small=compact; sel=selected;
    scroll=params[0];
    log=params+1;
    PageInput in={0,0,1,1,0.125f};
    draw(&in);
    for (int y=62; y<412; y+=17) {
        in.py=y;
        for (int x=0; x<640; x+=17) {
            in.px=x;
            sel=selected;
            select_item(&in);
            *log++=sel;
        }
    }
}
"""
    cpu, sym = compile_test(tmp, c, "shelf_grid.S")
    cpu.reg_write(UC_PPC_REG_MSR, cpu.reg_read(UC_PPC_REG_MSR) | 0x2000)
    return cpu, sym


def check(state):
    rng = random.Random(1591)
    for compact in [0, 1]:
        ncol = 9 if compact else 6
        for n in [1, 22, 89]:
            items = bytearray()
            for i in range(n):
                row, col = divmod(i, ncol)
                x = 43 + col * 62 if compact else 40.5 + col * 95
                y = 6 + row * 86 if compact else 34 + row * 130 + row // 2 * 34
                items += struct.pack(">IIBBh64sfff", 0, 0, 0, row // 2 % 7, row, b"title", x, y, 0.25)
            for scroll in [-3, 0, 0.25, 34, 89.75, 106, 164, 326.9375, 1937]:
                data = bytes(items) + struct.pack(">f", scroll) + bytes(8192)
                args = [SRC, n, compact, rng.randrange(n), SRC + len(items)]
                ref, _ = run(state, "portable", args, data, len(data), SRC)
                asm, _ = run(state, "native", args, data, len(data), SRC)
                assert ref == asm, (n, compact, scroll, next(i for i, (x, y) in enumerate(zip(ref, asm)) if x != y))
    print("shelf draw order and pointer checks passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        check(build(Path(temp)))
