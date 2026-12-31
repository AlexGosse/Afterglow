"""Compare startup interrupt output across the entire 640x480 framebuffer."""
from pathlib import Path
import tempfile

from quick_input import ROOT, SRC, compile_test, run


def build(tmp):
    patch = (ROOT / "nintendont/games-ppc.patch").read_text()
    hunk = patch.split("+++ b/source/menu/home.cpp\n")[1].split("diff --git")[0]
    plot = "\n".join(line[1:] for line in hunk.splitlines()[1:] if line.startswith((" ", "+")))
    plot = plot[:plot.index("static void spin(")]
    body = patch.split("+++ b/source/gui/ag_spinner.S\n")[1].split("diff --git")[0]
    asm = tmp / "spinner.S"
    asm.write_text("\n".join(line[1:] for line in body.splitlines()[1:] if line.startswith("+")) + "\n")
    code = """
#define HW_RVL 1
typedef unsigned char u8;
typedef signed char s8;
static int wide;
static int tvWide(){return wide;}
""" + plot + """
extern "C" void entry(u8 *fb,int step,int aspect){
    wide=aspect;
    plot(fb, step);
}
"""
    state = compile_test(tmp, code, asm, cpp=True)
    assert "ag_spinner" in state[1]
    return state


def main():
    with tempfile.TemporaryDirectory() as folder:
        state = build(Path(folder))
        data = bytes(range(256)) * 2400
        for wide in (0, 1):
            for step in [*range(8), -1, -97, 2147483647]:
                args = (SRC, step, wide)
                ref, old = run(state, "portable", args, data, len(data), SRC, True)
                new, count = run(state, "native", args, data, len(data), SRC, True)
                assert ref != data and ref == new, (wide, step, next(
                    (i for i,(a,b) in enumerate(zip(ref,new)) if a!=b), None))
                assert count < old
            print(f"spinner wide={wide} PPC instructions {old} -> {count}")
    print("PASS 22 startup spinner frames including both aspect ratios")


if __name__ == "__main__":
    main()
