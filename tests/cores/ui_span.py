"""Run the real UI text and card code against synthetic glyph masks on PPC."""
from pathlib import Path
import random
import subprocess
import sys
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ppc"))
from check import ROOT, SRC, STOP, ZIG, run


def build(tmp):
    patch = (ROOT / "nintendont/start-menu.patch").read_text()
    a = patch.index("+++ b/loader/pages/uidraw.h")
    body = patch[patch.index("+#define UI ", a):patch.index("+#undef UI", a)]
    body = "\n".join(line[1:] for line in body.splitlines())
    c = """
#define PAGE_W 640
#define PAGE_H 480
#define NULL ((void*)0)
#define HW_RVL
#define memcpy __builtin_memcpy
#define memset __builtin_memset
enum { PAGE_SAME, PAGE_CHANGED, PAGE_EMPTY };
static unsigned page_buffer;
static unsigned char (*page_fb)[PAGE_W][4];
void Page_ShowBands(unsigned char *bands);
typedef struct { int x,y,w,h,adv,off_lo,off_hi; } Glyph;
static Glyph g18[95], g23[95], g44[95];
static unsigned char *a18, *a23, *a44;
""" + body + """
void entry(unsigned char *data, int x, int n, unsigned rgba, int masked) {
    C color = {rgba >> 24, rgba >> 16, rgba >> 8};
    page_fb = (void *)data;
    ui_band[0] = PAGE_CHANGED;
    if (masked) {
        g18[0] = (Glyph){0, 0, n, 1, 1, 0, 0};
        a18 = data + PAGE_W * 4;
        text(x, 0, " ", 18, color, 1);
    } else {
        ui_line(x, 0, n, color, rgba & 255);
    }
}
"""
    (tmp / "ui.c").write_text(c)
    for name, opts in [("portable", ["-DAFTERGLOW_PORTABLE"]), ("native", [])]:
        subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi", "-ffreestanding",
                        "-O3", "-c", "ui.c", "-Dentry=" + name, *opts, "-o", name + ".o"],
                       cwd=tmp, check=True)
    subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi", "-c",
                    ROOT / "nintendont/ppc/ui_span.S", "-o", "span.o"], cwd=tmp, check=True)
    subprocess.run([ZIG, "ld.lld", "-m", "elf32ppc", "-Ttext=0x100000", "-e", "native",
                    "portable.o", "native.o", "span.o", "-o", "test.elf"], cwd=tmp, check=True)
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


def test(state):
    rng = random.Random(4130)
    cases = [(-19, 17), (-13, 23), (0, 0), (0, 1), (0, 2), (0, 3), (0, 4),
             (0, 640), (511, 140), (639, 5), (640, 2)]
    for masked in [0, 1]:
        for x, n in cases:
            for a in [1, 127, 150, 254, 255]:
                for empty in [False, True]:
                    row = bytes(2560) if empty else rng.randbytes(2560)
                    mask = bytearray(rng.randbytes(n))
                    mask[::3] = bytes(len(mask[::3]))
                    mask[1::3] = b"\xff" * len(mask[1::3])
                    data = row + mask
                    args = [SRC, x & 0xffffffff, n, rng.randrange(1 << 24) << 8 | a, masked]
                    count = n == 640 and (a == 150 or (a == 255 and not masked))
                    ref, before = run(state, "portable", args, data, len(data), SRC, count)
                    asm, after = run(state, "native", args, data, len(data), SRC, count)
                    assert ref == asm, (masked, x, n, a, empty)
                    assert asm[2560:] == mask
                    if count:
                        print("glyph" if masked else f"card alpha {a}", "empty" if empty else "over",
                              "PPC instructions", before, "->", after)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        test(build(Path(temp)))
