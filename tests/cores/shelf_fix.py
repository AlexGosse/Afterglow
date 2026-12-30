"""Compare shelf repair and stable insertion with portable C."""
from pathlib import Path
import random
import struct
import tempfile
from quick_input import ROOT, SRC, compile_test, run


def build(tmp):
    patch = (ROOT / "nintendont/start-menu.patch").read_text()
    part = patch.split("+++ b/loader/source/shelffix.c\n")[1].split("diff --git")[0]
    src = "\n".join(s[1:] for s in part.splitlines() if s.startswith("+"))
    table = src[src.index("static const char *const order"):src.index("static const char *const *had")]
    fields = src[src.index("#if defined(__powerpc__)"):src.index("/* usb1:")]
    sooner = src[src.index("#ifndef AG_FIX_PPC"):src.index("int ShelfFix(")]
    insert = src[src.index("#ifdef AG_FIX_PPC", src.index("int ShelfFix(")):].split("\t\tn++;")[0]
    c = """
#define HW_RVL
typedef unsigned int u32;
typedef _Bool bool;
#ifdef AFTERGLOW_PORTABLE
static int strcmp(const char *a, const char *b) {
    while (*a && *a == *b) { ++a; ++b; }
    return *a - *b;
}
static unsigned strcspn(const char *s, const char *unused) {
    unsigned n = 0;
    while (s[n] && s[n] != 9 && s[n] != 10) n++;
    return n;
}
static void memcpy(char *d, const char *s, unsigned n) {
    while (n--) *d++ = *s++;
}
extern int strcasecmp(const char *, const char *);
#else
static int fold(unsigned char ch) { return ch >= 'A' && ch <= 'Z' ? ch + 32 : ch; }
int strcasecmp(const char *a, const char *b) {
    while (*a && fold(*a) == fold(*b)) { ++a; ++b; }
    return fold(*a) - fold(*b);
}
#endif
""" + table + fields + sooner + """
void entry(const char **all, int n, int count, int which, unsigned cap) {
    const char **added = all + n;
    int i, k;
    if (which >= 0) {
        char *out = (char *)(all + n + count);
        *out = systemOf(all[0]);
        field(all[0], which, out+1, cap);
        return;
    }
    for (i = 0; i < count; i++) {
        const char *current = added[i];
""" + insert.replace("added[i]", "current") + """
        ++n;
    }
}
"""
    return compile_test(tmp, c, "shelf_fix.S")


def main():
    rng = random.Random(733)
    with tempfile.TemporaryDirectory() as tmp:
        state = build(Path(tmp))

        def compare(records, n=0, which=-1, cap=0, measure=False):
            data = bytearray(len(records)*4 + cap + 1)
            data[len(records)*4:] = b"\xcc" * (cap + 1)
            for i, record in enumerate(records):
                struct.pack_into(">I", data, 4*i, SRC+len(data))
                data.extend(record + b"\0")
            args = (SRC, n, len(records)-n, which & 0xffffffff, cap)
            ref, before = run(state, "portable", args, bytes(data), len(data), SRC, measure)
            out, after = run(state, "native", args, bytes(data), len(data), SRC, measure)
            assert ref == out, (records[:3], n, which, cap)
            if measure:
                print(f"Shelf insertion PPC instructions C {before}, assembly {after}")
                assert after < before

        systems = [b"GC", b"WII", b"SNES", b"NES", b"N64", b"GBA", b"APP", b"", b"WIIx", b"wii"]
        titles = [b"", b"Game", b"GAME", b"game", b"\xff", b"\xc3\xa9", b"1"*127, b"2"*128, b"3"*300]
        lines = [s+b"\tid\t"+t+b"\tpath\n" for s in systems for t in titles]
        lines += systems + [b"GC\n", b"\t\t\t", b"N64\nbad\ta", b"NES\t\tfoo\nbar"]
        for record in lines:
            for i in range(5):
                compare([record], which=i, cap=rng.choice([1, 3, 4, 5, 8, 128, 300]))
        for i in range(64):
            records = rng.choices(lines, k=rng.randrange(1, 45))
            compare(records, rng.randrange(len(records)+1))
        compare([b"WII\tid\tZ"+str(i).encode() for i in range(512)] + [b"WII\tid\tA"], 512, measure=True)
        print("PASS shelf repair systems, fields, capacity limits and stable custom ordering")


if __name__ == "__main__":
    main()
