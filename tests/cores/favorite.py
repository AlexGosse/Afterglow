"""Compare launch metadata and all input edits, including rejected records."""
from pathlib import Path
import random
import tempfile

from shelf_parse import build
from quick_input import SRC, run
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_CR


def main():
    rng = random.Random(7847)
    base = [b"WII", b"RSBE01", b"Caf\xc3\xa9", b"usb1:/wbfs/Brawl", b"thumb", b"games.dol", b"--game", b"1"]
    def row(i, value):
        return b"\t".join(base[:i] + [value] + base[i+1:])

    good = b"\t".join(base)
    cases = [b"", b"\n", b"# comment\tfoo\r\n"+good, b"invalid\n"+good, b"\t"*32,
             b"\r\t\n"+good, b"bad\rignored\t\r\n"+good, good+b"\n"+good]
    cases += [b"\t".join(base[:n]) for n in range(len(base)+1)]
    cases += [row(0, sys) for sys in (b"GC", b"WII", b"NES", b"SNES", b"N64", b"GBA", b"APP", b"Wii", b"WIIx", b"")]
    for i, bound in enumerate((8, 8, 64, 256, 128, 128, 1024)):
        for n in (0, 1, bound-2, bound-1, bound, bound+1):
            cases += [row(i, b"X"*n), row(i, b"X"*n)+b"\r\n"+good]
    cases += [row(2, b"a"*n+b"\xc3\xa9\x80\x01") for n in range(65)]
    cases += [row(3, p) for p in (b"usb1:/", b"usb1:", b"usb10:/", b"usb1:/"+b"a"*249)]
    cases += [good+b"\targ"*i+b"\rignored\t\r\n"+good for i in range(32)]
    cases += [b"\t".join(base[:6]+[b"a"*n]) for n in (1022, 1023, 1024)]
    for _ in range(600):
        fields = base[:]
        for _ in range(rng.randrange(1, 5)):
            fields[rng.randrange(1, 8)] = bytes(rng.choices(range(1, 256), k=rng.randrange(280)))
        cases.append(b"\t".join(fields)+rng.choice([b"", b"\n"+good, b"\r\n", b"\t"*30]))

    with tempfile.TemporaryDirectory() as tmp:
        state = build(Path(tmp), launch=True)
        cpu = state[0]
        def compare(rows, measure=False):
            raw = b"".join(r+b"\0" for r in rows)
            raw += bytes(-len(raw) % 4)
            data = raw + b"\xcb" * (1624*len(rows))
            args = (SRC, len(rows), SRC+len(raw))
            ref, before = run(state, "portable", args, data, len(data), SRC, measure)
            cpu.reg_write(UC_PPC_REG_CR, 0x00a5c000)
            for reg in (2, *range(13, 32)):
                cpu.reg_write(UC_PPC_REG_0+reg, 0xab000000+reg)
            result, after = run(state, "native", args, data, len(data), SRC, measure)
            assert cpu.reg_read(UC_PPC_REG_CR) & 0x00fff000 == 0x00a5c000
            for reg in (2, *range(13, 32)):
                assert cpu.reg_read(UC_PPC_REG_0+reg) == 0xab000000+reg
            if ref != result:
                i = next(j for j in range(len(data)) if ref[j] != result[j])
                idx, offset = divmod(i-len(raw), 1624)
                raise AssertionError((i, idx, offset, rows[idx] if idx>=0 else raw[max(i-40,0):i+40],
                                      ref[i:i+12], result[i:i+12]))
            if measure:
                print("Launch record instructions, freestanding libc", before, after)
                assert after < before
        for at in range(0, len(cases), 48):
            compare(cases[at:at+48])
        compare([good]*16, True)
        print("PASS", len(cases), "launch records, arguments, fallback and ABI")


if __name__ == "__main__":
    main()
