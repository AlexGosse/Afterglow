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
    grid = scope[scope.index("#ifdef AG_SHELF_NAV\n_Static_assert(DRAW_GLOW"):]
    grid = grid[:grid.index("Draw_Clip(0, 480);")]
    c = """
typedef unsigned char u8;
typedef unsigned int u32;
typedef _Bool bool;
#define false 0
#define true 1
#define NULL ((void*)0)
#define TOP 62.f
#define BOTTOM 411.f
#define VIEW (BOTTOM - TOP)
#define SOFT 0xECD0DCFF
#define CARD 0x5C3A70FF
enum { DRAW_GLOW, DRAW_SHADOW, DRAW_PILL };
#define Draw_Clip(x,y) ((void)0)
#define Draw_Ease(dt,speed) (dt)
#define sinf(x) (0.25f)
#ifndef AFTERGLOW_PORTABLE
#define AG_SHELF_NAV
#define API
#else
#define API static
#endif
""" + item + """
typedef struct { int px, py, pointer, moved; float dt; } PageInput;
static Item *items;
static int count, small;
static volatile int sel;
static float scroll;
static float *log;
static const char *const name[] = {"0","1","2","3","4","5","6"};
static int firstAtY(float y) {
    int i=0; while (i<count && items[i].y<y) ++i; return i;
}
static void strcpy(char *d, const char *s) { while ((*d++ = *s++)); }
static char *strtok_r(char *s, const char *delim, char **save) {
    if (!s) s=*save;
    while (*s==' ') ++s;
    if (!*s) return NULL;
    char *word=s;
    while (*s && *s!=' ') ++s;
    if (*s) *s++=0;
    *save=s;
    return word;
}
API float floorf(float x) { return (float)(int)x; }
API const char *Draw_Fit(int font, const char *s, float width) {
    *log++=width; return s;
}
API void Draw_Text(int font,const char *s,float x,float y,unsigned color,float align) {
    *log++ = -1;
    *log++ = font;
    *log++ = color >> 16;
    *log++ = color & 65535;
    *log++ = align;
    *log++ = x;
    *log++ = y;
    while (*s) *log++ = *s++;
}
API void Draw_Nine(int image,float x,float y,float w,float h,float b,unsigned color) {
    *log++ = image;
    *log++ = b;
    *log++ = color >> 16;
    *log++ = color & 65535;
    *log++ = x;
    *log++ = y;
    *log++ = w;
    *log++ = h;
}
API void Draw_Cover(const void *pixels,float x,float y,float w,float h) {
    *log++ = (unsigned)pixels;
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
                title = [b"title", b"  two  words ", b"X" * 63, b"", b"a b c d e f g h"][i % 5]
                items += struct.pack(">IIBBh64sfff", 0, i if i % 2 else 0, i % 3,
                                     row // 2 % 7, row, title, x, y, 0.25)
            for scroll in [-3, 0, 0.25, 34, 89.75, 106, 164, 326.9375, 1937]:
                data = bytes(items) + struct.pack(">f", scroll) + bytes(32768)
                args = [SRC, n, compact, rng.randrange(n), SRC + len(items)]
                ref, _ = run(state, "portable", args, data, len(data), SRC)
                asm, _ = run(state, "native", args, data, len(data), SRC)
                assert ref == asm, (n, compact, scroll, next(i for i, (x, y) in enumerate(zip(ref, asm)) if x != y))
    print("shelf draw order and pointer checks passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        check(build(Path(temp)))
