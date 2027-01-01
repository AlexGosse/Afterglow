"""Verify folder change checks and cover identifiers against C and byte vectors."""
from pathlib import Path
import random
import struct
import tempfile

from quick_input import ROOT, SRC, compile_test, run

DST = 0x300020


def build(tmp):
    text = (ROOT / "nintendont/start-menu.patch").read_text()
    src = "\n".join(line[1:] for line in text.splitlines() if line.startswith("+"))
    hashes = src[src.index("#define FNV_START"):src.index("/* Lines that were changed")]
    cover = src[src.index("#ifdef AG_FIX_PPC\nextern u32 ag_fix_cover_hash"):src.index("typedef struct { FIL file;", src.index("static u32 coverHash("))]
    scan = src[src.index("static bool hashFolder(const char *name, u32 *h)\n{"):]
    folder = scan[scan.index("#ifdef AG_SHELF_NAV"):scan.index("\t\tsum = 0;")]
    finish = scan[scan.index("#ifdef AG_SHELF_NAV", scan.index("sum += hashName")):scan.index("return true;", scan.index("sum += hashName"))]
    code = """
typedef unsigned char u8;
typedef unsigned short WCHAR;
typedef unsigned int u32;
#ifndef AFTERGLOW_PORTABLE
#define AG_SHELF_NAV
#define AG_FIX_PPC
#endif
""" + hashes + cover + """
typedef struct { const WCHAR *name; const char *bytes; } Row;
void entry(Row *rows, u32 *out, int count, u32 hash) {
    u32 sum = 0, *const at = &hash;
    int i;
    for (int j=0; j<count; j++) {
        const char *name = rows[j].bytes;
        { u32 *const h = at;
""" + folder + """
        }
        *out++ = hash;
        *out++ = coverHash(rows[j].bytes);
        u32 *const h = at;
        u32 file = hashName(rows[j].name);
        *out++ = file;
        if (rows[j].name[0] != '.') sum += file;
""" + finish + """
        *out++ = hash;
    }
}
"""
    return compile_test(tmp, code, "shelf_hash.S")


def fnv(s, h=0x811c9dc5):
    for b in s:
        h = ((h ^ b) * 16777619) & 0xffffffff
    return h


def check(state, rows, seed, measure=False):
    data = bytearray(len(rows)*8)
    expected = bytearray()
    total, h = 0, seed
    for j, (units, raw) in enumerate(rows):
        if len(data) % 2:
            data.append(0)
        offset = SRC+len(data)
        wide = struct.pack(f">{len(units)}H", *units)
        data.extend(wide+b"\0\0")
        struct.pack_into(">II", data, j*8, offset, SRC+len(data))
        data.extend(raw+b"\0")
        encoded = wide.decode("utf-16-be", "surrogatepass").encode("utf-8", "surrogatepass")
        name = fnv(encoded.upper())
        if not encoded.startswith(b"."):
            total = (total+name) & 0xffffffff
        h = fnv(raw, h)
        expected.extend(struct.pack(">III", h, fnv(raw), name))
        h = fnv(total.to_bytes(4, "big"), h)
        expected.extend(struct.pack(">I", h))
    args = (SRC, DST, len(rows), seed)
    a, before = run(state, "portable", args, bytes(data), len(expected), DST, measure)
    b, after = run(state, "native", args, bytes(data), len(expected), DST, measure)
    assert a == expected and b == expected
    if measure:
        print("Shelf identifiers, C and PPC instructions", before, after)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        state = build(Path(tmp))
        rng = random.Random(562)
        check(state, [(list(f"Title {i:03} [Game].wbfs".encode()), f"sd:/games/Title {i}".encode())
                      for i in range(128)], 0x811c9dc5, True)
        check(state, [(units, raw) for raw in (b"", b"abC", b"ABC", b"\xff\x80a") for units in
                      ([], [46], [65, 97], [0xd800, 0xdc00], [0xdbff, 0xdfff],
                       [0xd800, 0xd800, 0xdc00], [0xdfff], [127, 128, 2047, 2048, 65535])], 0)
        for i in range(16):
            check(state, [([rng.randrange(1, 65536) for _ in range(rng.randrange(1, 256))],
                           bytes(rng.randrange(1, 256) for _ in range(rng.randrange(128))))
                          for _ in range(64)], rng.getrandbits(32), i == 0)
        print("PASS 1184 shelf names, directory sums and cover IDs")
