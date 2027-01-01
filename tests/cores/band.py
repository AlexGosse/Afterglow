"""The menu music with band.S against its own C code, on a model of the Wii's processor with paired singles."""
from array import array
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ppc"))
from check import ROOT, ZIG
from gekko import Gekko, encode, library

FILE, OUT, INTRO = 0x81000000, 0x80E00000, 0x80C00000
source = (ROOT / "sound/source/agband.c").read_text()
patch = (ROOT / "nintendont/start-menu.patch").read_text(errors="replace")
part = patch[patch.index("diff --git a/loader/source/agband.c "):]
part = part[part.index("@@"):].split("\n", 1)[1]
part = part[:part.index("\ndiff --git ")] if "\ndiff --git " in part else part
assert "".join(l[1:] + "\n" for l in part.splitlines() if l.startswith("+")) == source, "two different agband.c"

# The C code cuts off a fraction three times for each voice. Without that it has to give the same as band.S.
exact = source
for old, new in (
        ("int *l, int *r, int *room)", "double *l, double *r, double *room)"),
        ("static int l[TICK], r[TICK], room[TICK];", "static double l[TICK], r[TICK], room[TICK];"),
        ("	a = (int)(v->now * 4096 * 8);", "	double aa = v->now * 4., ii = (g * 4. - aa) / TICK;"),
        ("	i = (int)(g * 4096 * 8);\n", ""), ("	i = (i - a) / TICK;\n", ""),
        ("	gl = (int)(v->l * 1024);\n	gr = (int)(v->r * 1024);\n	gs = (int)(v->send * 1024);\n", ""),
        ("int s = (v->hist[0]", "double s = (v->hist[0]"), ("* c[3]) >> 14;", "* c[3]) / 16384.;"),
        ("s = (int)((long long)s * a >> 13);", "s *= aa;"), ("			a += i;\n", "			aa += ii;\n"),
        ("l[k] += s * gl >> 10", "l[k] += s * v->l"), ("r[k] += s * gr >> 10", "r[k] += s * v->r"),
        ("room[k] += s * gs >> 10", "room[k] += s * v->send")):
    assert exact.count(old) == 1, old
    exact = exact.replace(old, new)


def build(tmp, name, text, *more):
    (tmp / f"{name}.c").write_text(text)
    subprocess.run([ZIG, "cc", "-target", "powerpc-linux-musl", "-O2", "-static", "-w", "-I", ROOT / "sound/source",
                    "-Wl,--image-base=0x80010000", "-Wl,-e,AgBand_Render", "-Wl,-u,AgBand_Open", "-Wl,-u,AgBand_Seek",
                    "-Wl,-u,AgBand_Intro", "-Wl,-u,AgBand_Follow", "-nostartfiles", f"{name}.c", *more, "-o", f"{name}.elf", "-lm"],
                   cwd=tmp, check=True, stderr=subprocess.DEVNULL)
    return tmp / f"{name}.elf"


def play(elf, where):
    wii = Gekko(elf)
    music, intro = ((ROOT / f"sound/files/{n}.agband").read_bytes() for n in ("music", "intro"))
    wii.write(FILE, music)
    wii.write(INTRO, intro)
    if where is None:       # the opening, which the music follows after some bars
        assert wii.call("AgBand_Intro", INTRO, len(intro)) == 1
    else:
        assert wii.call("AgBand_Open", FILE, len(music)) == 1
        wii.call("AgBand_Seek", *where)
    out, ran, clock = array("h"), 0, 0
    for i in range(24 if where else 50):
        if where is None and i == 12:
            assert wii.call("AgBand_Follow", FILE, len(music), 64000) == 1
        wii.call("AgBand_Render", OUT, 4096)
        out.frombytes(wii.read(OUT, 4096 * 4))
        ran, clock = ran + wii.ran, clock + wii.clock
    out.byteswap()
    return out, ran, clock


with tempfile.TemporaryDirectory() as t:
    tmp = Path(t)
    (tmp / "band.S").write_text(encode((ROOT / "nintendont/ppc/band.S").read_text()))
    library()
    elves = [build(tmp, "portable", source), build(tmp, "exact", exact), build(tmp, "band", "#define AG_BAND\n" + source, "band.S")]
    places = {"opening": None, "first round": (0, 0), "third round": (2, 1600000)}
    with ThreadPoolExecutor() as pool:
        jobs = {(n, i): pool.submit(play, e, w) for n, w in places.items() for i, e in enumerate(elves)}
    for name in places:
        (old, ran0, clock0), (want, *_), (got, ran1, clock1) = (jobs[name, i].result() for i in range(3))
        frames = len(got) // 2
        most, off = (max(abs(a - b) for a, b in zip(got, other)) for other in (want, old))
        assert max(map(abs, got)) > 2000
        assert most <= 1, (name, most)
        assert off <= 64, (name, off)
        print(f"{name}: {most} from the exact sound, {off} from the C code's; for a frame {ran0 / frames:.0f} to {ran1 / frames:.0f} "
              f"instructions, about {clock0 / frames:.0f} to {clock1 / frames:.0f} cycles")
print("PASS menu music")
