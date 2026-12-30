"""Test launcher controls using repeatable synthetic libogc scan snapshots."""
from pathlib import Path
import random
import re
import struct
import subprocess
import sys
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ppc"))
from check import ROOT, SRC, STOP, ZIG, run


def build(tmp):
    patch = (ROOT / "nintendont/start-menu.patch").read_text()
    patch = "\n".join(line[1:] for line in patch.splitlines())
    constants = patch[patch.index("enum { IN_UP = 1"):patch.index("IN_NEXT = 2048 };") + 17]
    tiles = patch[patch.index("enum { DIRS = IN_UP"):patch.index("static const char *const caption[TILES]")]
    section = patch[patch.index("#define AG_QUICK_INPUT"):patch.index("/* While refresh() stops")]
    section = section[section.index("\n") + 1:]
    section = "#if !defined(AFTERGLOW_PORTABLE)\n#define AG_QUICK_INPUT\n" + section
    tile = patch[patch.index("static int homeInput("):patch.index("if ((p & SOUND) && haveSettings")]
    # Use different bits for Remote and Classic events. Actual masks come
    # from libogc at build time, never from the assembly implementation.
    masks = []
    for family in ("PAD_", "WPAD_"):
        controls = sorted(set(re.findall(r"\b" + family + r"[A-Z_0-9]+", section)))
        assert len(controls) <= 32
        masks.extend(f"#define {button} (1u << {i})" for i, button in enumerate(controls))
    c = """
typedef unsigned int u32;
typedef _Bool bool;
#define false 0
#define TILES 6
#define HOST_GAMES 1
typedef struct { u32 g, w; int x, y; } Input;
static int page, wiimotes;
static u32 padsThere;
static Input *sample;
#define PAD_ScanPads() 15
#define WPAD_ScanPads() ((void)0)
#define PAD_ButtonsHeld(i) sample[i].g
#define WPAD_ButtonsHeld(i) sample[i].w
#define PAD_StickX(i) sample[i].x
#define PAD_StickY(i) sample[i].y
""" + constants + "\n" + tiles + "\n".join(masks) + "\n" + section + tile + """
    return tile;
}
typedef struct {
    Input pads[4];
    int wii, games;
    u32 pressed, heldNow;
    int tile, pointed;
    u32 result[4];
} Frame;
void entry(Frame *f, int n) {
    for (int i=0; i<n; ++i, ++f) {
        sample = f->pads;
        wiimotes = f->wii;
        page = f->games;
        f->result[0] = held();
        f->result[1] = remote;
        f->result[2] = afterOldWay(f->heldNow, 0, f->pressed);
        f->result[3] = homeInput(f->pressed, f->tile, f->pointed);
    }
}
"""
    (tmp / "input.c").write_text(c)
    for name, opts in [("portable", ["-DAFTERGLOW_PORTABLE"]), ("native", [])]:
        subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi", "-ffreestanding",
                        "-O3", "-c", "input.c", "-Dentry=" + name, *opts, "-o", name + ".o"],
                       cwd=tmp, check=True)
    subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi", "-c",
                    ROOT / "nintendont/ppc/quick_input.S", "-o", "input.o"], cwd=tmp, check=True)
    subprocess.run([ZIG, "ld.lld", "-m", "elf32ppc", "-Ttext=0x100000", "-e", "native",
                    "portable.o", "native.o", "input.o", "-o", "test.elf"], cwd=tmp, check=True)
    cpu = Uc(UC_ARCH_PPC, UC_MODE_BIG_ENDIAN | UC_MODE_PPC32)
    cpu.mem_map(0x10000, 0x500000)
    with (tmp / "test.elf").open("rb") as f:
        elf = ELFFile(f)
        for sec in elf.iter_sections():
            if sec["sh_flags"] & 2 and sec.data_size:
                assert sec["sh_addr"] + sec.data_size < STOP
                cpu.mem_write(sec["sh_addr"], sec.data())
        symbols = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
    return cpu, symbols


def check(state):
    rng = random.Random(4199)
    idle = bytes(64)

    def frame(pads=idle, wii=1, games=1, pressed=0, h=0, tile=0, point=-1):
        return pads + struct.pack(">6i", wii, games, pressed, h, tile, point) + bytes(16)

    def compare(frames, count=False):
        data = b"".join(frames)
        args = [SRC, len(frames)]
        ref, a = run(state, "portable", args, data, len(data), SRC, count)
        asm, b = run(state, "native", args, data, len(data), SRC, count)
        assert ref == asm, next(i // 104 for i, (x, y) in enumerate(zip(ref, asm)) if x != y)
        if count:
            print("launcher input C/PPC instructions", a, b)

    compare([frame(games=0)], True)
    compare([frame(struct.pack(">4I", 1, 0, 0, 0) + bytes(48))], True)
    compare([frame(tile=t, pressed=p, point=x)
             for t in range(6) for p in range(16) for x in range(-1, 6)])
    for chord in (0x8200, 0x8400, 0x8600):
        compare([frame(pressed=chord, h=chord), frame(h=chord), frame(),
                 frame(pressed=chord, h=chord), frame(pressed=16, h=chord), frame(),
                 frame(pressed=chord, h=chord), frame(games=0), frame()])
    axes = [-128, -46, -45, -44, 0, 44, 45, 46, 127]
    compare([frame(struct.pack(">IIii", 0, 0, x, y) + bytes(48)) for x in axes for y in axes])
    frames = []
    for i in range(1024):
        pads = b"".join(struct.pack(">IIii", rng.getrandbits(16) if rng.randrange(2) else 0,
                                    rng.getrandbits(32) if rng.randrange(2) else 0,
                                    rng.choice(axes), rng.choice(axes)) for _ in range(4))
        frames.append(frame(pads, i % 2, rng.randrange(2), rng.getrandbits(17),
                            rng.getrandbits(17), rng.randrange(6), rng.randrange(-1, 6)))
    compare(frames)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        check(build(Path(temp)))
