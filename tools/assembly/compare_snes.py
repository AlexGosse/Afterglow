"""Compare direct compilation, assembly round-trip and custom PowerPC on SNES."""
from collections import Counter
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from elftools.elf.elffile import ELFFile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests/cores"))
from snes_frame import replay


def measure(folder):
    labels = ("optimized C", "reassembled compiler output", "custom PPC")
    reference = None
    totals = []
    for index, label in enumerate(labels):
        tmp = folder / str(index)
        tmp.mkdir()
        profiles = {depth: Counter() for depth in (0, 2, 4, 8)}
        scenes = replay(tmp, index != 2, profiles, roundtrip=index == 1)
        with (tmp / "test.elf").open("rb") as f:
            code = b"".join(s.data() for s in ELFFile(f).iter_sections() if s["sh_flags"] & 4)
        if index == 0:
            reference, original = scenes, code
        elif scenes != reference:
            raise AssertionError(f"frame, audio or save-state mismatch in {label}")
        counts = [sum(p.values()) for p in profiles.values()]
        totals.append(counts)
        print(label, "executable bytes", len(code), "steady frame counts", counts, flush=True)
        if index == 1:
            print("Identical executable bytes:", code == original)
            if counts != totals[0]:
                raise AssertionError("compiler round-trip changed instruction counts")
    for depth, a, b in zip(("striped", "2 bpp", "4 bpp", "8 bpp"), totals[0], totals[2]):
        print(depth, "instruction reduction", f"{1-b/a:.2%}")
    print("PASS matching SNES frame, PCM and save-state outputs")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions before comparing")
    with TemporaryDirectory() as folder:
        measure(Path(folder))
