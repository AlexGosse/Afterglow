"""The mixers for lines with blending, fades and windows in tiles.S against a plain C version, on random lines."""
import random
import struct
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from unicorn import UC_HOOK_BLOCK
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_LR, UC_PPC_REG_PC
from gba_gb_render import CODE, GUARD, INPUT, OUT, STACK, STOP, build_renderer

source = """
typedef unsigned u32;
struct Windows { const unsigned char *win0, *win1; const u32 *obj; u32 active0, active1, mask0, mask1, outside, objMask; int bright; };
#define A(m) extern "C" void ag_gba_tiled##m##_fx(u32*, const u32*const*, const u32*, u32, u32, int, int, int); \\
extern "C" void ag_gba_tiled##m##_windows(u32*, const u32*const*, const u32*, u32, u32, int, int, const Windows*);
A(0) A(1) A(2)
#ifdef AFTERGLOW_PORTABLE
static u32 field(u32 c, int n) { return (c >> n) & 31; }
static void mix(int mode, bool windows, u32 *out, const u32 *const *bg, const u32 *obj, u32 back, u32 control, int a, int b, int bright, const Windows *w) {
    if (windows) bright = w->bright;
    for (int x = 0; x < 240; ++x) {
        u32 mask = 63;
        if (windows) mask = w->win0[x] && w->active0 ? w->mask0 : w->win1[x] && w->active1 ? w->mask1 :
                            !(w->obj[x] >> 31) ? w->objMask : w->outside;
        u32 front = back, behind = back, top = 32, second = 32;
        for (int i = 0; i < 5; ++i) {
            if (i < 4 && ((mode == 1 && i == 3) || (mode == 2 && i < 2))) continue;
            if (!(mask >> i & 1)) continue;
            u32 c = i == 4 ? obj[x] : bg[i][x];
            if (c >> 24 < front >> 24) { behind = front; second = top; front = c; top = 1u << i; }
            else if (c >> 24 < behind >> 24) { behind = c; second = 1u << i; }
        }
        const bool semi = front >> 16 & 1;
        const int effect = control >> 6 & 3;
        u32 c = front;
        const bool first = (control & top) && ((mask & 32) || semi);
        if ((control >> 8 & second) && (semi || (effect == 1 && first))) {
            u32 v[3];
            for (int n = 0; n < 3; ++n) {
                v[n] = (field(front, 5 * n) * a + field(behind, 5 * n) * b) >> 4;
                if (v[n] > 31) v[n] = 31;
            }
            c = v[0] | v[1] << 5 | v[2] << 10;
        } else if (first && effect >= 2) {
            u32 v[3];
            for (int n = 0; n < 3; ++n) {
                u32 f = field(front, 5 * n);
                v[n] = effect == 2 ? f + ((31 - f) * bright >> 4) : f - (f * bright >> 4);
            }
            c = v[0] | v[1] << 5 | v[2] << 10;
        }
        out[x] = c & 0x7fff;
    }
}
#endif
extern "C" void PREF_mix(u32 mode, const Windows *w, u32 control, int a, int b, int bright) {
    const u32 *const bg[] = {(u32*)0x401000, (u32*)0x402000, (u32*)0x403000, (u32*)0x404000};
    u32 *out = (u32*)0x300000, *obj = (u32*)0x405000;
    const u32 back = 0x30000000 | (control * 77 & 0x7fff);
#ifdef AFTERGLOW_PORTABLE
    mix(mode, w, out, bg, obj, back, control, a, b, bright, w);
#else
    if (w) (mode == 0 ? ag_gba_tiled0_windows : mode == 1 ? ag_gba_tiled1_windows : ag_gba_tiled2_windows)(out, bg, obj, back, control, a, b, w);
    else (mode == 0 ? ag_gba_tiled0_fx : mode == 1 ? ag_gba_tiled1_fx : ag_gba_tiled2_fx)(out, bg, obj, back, control, a, b, bright);
#endif
}
"""


def main(lines=3000):
    with TemporaryDirectory() as tmp:
        cpu, symbols = build_renderer(Path(tmp), source, "tiles")
    rng = random.Random(31)
    count = {"ref_mix": 0, "ppc_mix": 0}
    now = ""
    cpu.hook_add(UC_HOOK_BLOCK, lambda uc, at, size, user: count.__setitem__(now, count[now] + size // 4))
    for line in range(lines):
        solid = rng.choice([0, .1, .5, .9, 1])
        for bg in range(4):
            high = rng.randrange(4) * 0x2000000 + 0x1000000
            part = rng.choice([0, solid, rng.random(), 1])
            cpu.mem_write(INPUT + 0x1000 * (bg + 1), struct.pack(">240I", *(
                high | rng.randrange(0x8000) if rng.random() < part else 0x80000000 for _ in range(240))))
        part = rng.choice([0, .3, 1])
        cpu.mem_write(INPUT + 0x5000, struct.pack(">240I", *(
            rng.randrange(4) << 25 | (rng.randrange(4) == 0) << 16 | rng.randrange(0x8000) if rng.random() < part
            else 0x80000000 | rng.randrange(4) << 25 for _ in range(240))))
        cpu.mem_write(INPUT + 0x6000, bytes(rng.randrange(2) for _ in range(512)))
        cpu.mem_write(INPUT + 0x7000, struct.pack(">240I", *(rng.choice([1, 0x80000000]) for _ in range(240))))
        masks = [rng.randrange(64) | rng.randrange(4) << 6 for _ in range(4)]
        cpu.mem_write(INPUT, struct.pack(">10I", INPUT + 0x6000, INPUT + 0x6100, INPUT + 0x7000,
                                         rng.randrange(2), rng.randrange(2), *masks, rng.randrange(17)))
        args = [line % 3, INPUT if line % 2 else 0, rng.choice([rng.randrange(0x4000), 0x3f7f, 0x3fbf, 0x3fff, 0x3f3f]),
                rng.randrange(17), rng.randrange(17), rng.randrange(17)]
        seen = []
        for now in ("ref_mix", "ppc_mix"):
            cpu.mem_write(OUT - 32, GUARD + bytes(960) + GUARD)
            kept = {r: 0xbb000000 + r for r in range(14, 32)}
            for r, value in {**kept, 1: STACK, **dict(enumerate(args, 3))}.items():
                cpu.reg_write(UC_PPC_REG_0 + r, value)
            cpu.reg_write(UC_PPC_REG_LR, STOP)
            cpu.emu_start(symbols[now], STOP, count=200000)
            assert cpu.reg_read(UC_PPC_REG_PC) == STOP
            assert all(cpu.reg_read(UC_PPC_REG_0 + r) == value for r, value in kept.items())
            assert cpu.mem_read(OUT - 32, 32) == cpu.mem_read(OUT + 960, 32) == GUARD
            seen.append([v & 0x7fff for v in struct.unpack(">240I", cpu.mem_read(OUT, 960))])
        if seen[0] != seen[1]:
            x = next(i for i in range(240) if seen[0][i] != seen[1][i])
            sys.exit(f"FAIL line {line} {[hex(a) for a in args]} x {x}: {seen[0][x]:04x} and {seen[1][x]:04x}")
    print(f"PASS {lines} lines with effects, {lines // 2} of them with windows; "
          f"{count['ppc_mix'] / lines / 240:.1f} instructions for each pixel")


if __name__ == "__main__":
    main(*map(int, sys.argv[1:]))
