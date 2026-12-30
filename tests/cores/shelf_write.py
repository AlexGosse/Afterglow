"""Byte and ABI checks for both representations of a Wii shelf."""
from pathlib import Path
import random
import struct
import tempfile

from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_CR
from quick_input import ROOT, SRC, compile_test, run

DST = 0x300020


def build(tmp):
    patch = (ROOT / "nintendont/start-menu.patch").read_text()
    proto = next(s[1:] for s in patch.splitlines() if s.startswith("+extern u32 ag_shelf_write("))
    code = """
typedef unsigned int u32;
#ifndef AFTERGLOW_PORTABLE
unsigned strlen(const char *s) { unsigned n=0; while (s[n]) ++n; return n; }
#endif
""" + proto + """
void entry(char *out, const void *folders, int nf, const void *lines, int n, u32 hash, u32 stride, int own) {
    ((u32*)out)[0] = ag_shelf_write(0, folders, nf, lines, n, hash, stride, own);
    ((u32*)out)[1] = ag_shelf_write(out+32, folders, nf, lines, n, hash, stride, own);
}
"""
    return compile_test(tmp, code, "shelf_write.S")


def main():
    rng = random.Random(744)
    with tempfile.TemporaryDirectory() as tmp:
        state = build(Path(tmp))
        cpu = state[0]
        cases = 0
        for n in (0, 1, 2, 9, 10, 99, 100, 999, 1000, 1500):
            for stride, own in [(4, -1), (88, -1), *((88, i) for i in sorted({0, n//2, n-1}) if 0 <= i < n)]:
                cases += 1
                signature = rng.choice([0, 0xffffffff, 0x01234567, 0x89abcdef, rng.getrandbits(32)])
                folders = [b"sd:/games", b"usb1:/wbfs", "sd:/猫".encode()][:cases % 4]
                records = [rng.choice([b"", b"App", b"Name\r\nextra", b"x"*50, b"GC\tID\tName\t/foo",
                                       bytes([255, 128, 32, 1])]) for _ in range(n)]
                raw = list(records)
                if own >= 0:
                    raw.append(raw.pop(own))
                first = len(folders)*4
                data = bytearray(b"\xbd"*(first+n*stride))
                for i, s in enumerate(folders+raw):
                    offset = i*4 if i < len(folders) else first+(i-len(folders))*stride
                    struct.pack_into(">I", data, offset, SRC+len(data))
                    data.extend(s+b"\0")
                expected = f"#shelf 1\t{n}\t{signature:08X}\n".encode()
                expected += b"".join(b"#folder\t"+s+b"\n" for s in folders)
                expected += b"".join((s.split(b"\n")[0] if stride == 4 else s)+b"\n" for s in records)
                size = 64 + sum(len(s)+10 for s in folders) + sum(len(s)+1+(stride == 4) for s in records)
                args = (DST, SRC, len(folders), SRC+first, n, signature, stride, own & 0xffffffff)
                for r in (2, *range(13, 32)):
                    cpu.reg_write(UC_PPC_REG_0+r, 0xa5000000+r)
                cpu.reg_write(UC_PPC_REG_CR, 0x00a5c000)
                out, _ = run(state, "native", args, bytes(data), size+32, DST)
                assert struct.unpack_from(">II", out) == (size, len(expected)), (n, stride, own)
                assert out[8:32] == b"Z"*24
                assert out[32:] == (expected+b"\0").ljust(size, b"Z"), (n, stride, own)
                assert cpu.reg_read(UC_PPC_REG_CR) & 0x00fff000 == 0x00a5c000
                for r in (2, *range(13, 32)):
                    assert cpu.reg_read(UC_PPC_REG_0+r) == 0xa5000000+r
        print("PASS", cases, "shelf allocations, serialization, file order, guards and ABI")


if __name__ == "__main__":
    main()
