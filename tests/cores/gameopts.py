"""Differential INI section, last-key, value span and edit extent tests."""
from pathlib import Path
import random
import tempfile

from quick_input import ROOT, SRC, compile_test, run
from check import DST


def build(tmp, access=False):
    patch = (ROOT / "nintendont/start-menu.patch").read_text()
    patch = "\n".join(line[1:] for line in patch.splitlines())
    first = patch.index("typedef struct { const char *at; u32 len; } Part;")
    src = patch[first:patch.index("/* ----", first)]
    if access:
        definition = patch.index("#define VALUES 9", patch.index("++ b/loader/source/gameopts.c"))
        src = patch[definition:patch.index("static u32 now(", definition)] + """
static u32 now(void) { return changedAt+3; }
""" + patch[first:patch.index("/* ---", patch.index("void Options_Set(", first))]
        src = src.replace("int Options_Get(", "static int Options_Get(").replace(
            "void Options_Set(", "static void Options_Set(").replace(
            "bool Options_Known(", "static bool Options_Known(").replace(
            "bool Options_Failed(", "static bool Options_Failed(")
    c = """
#define HW_RVL
#define NULL ((void*)0)
#define true 1
#define false 0
typedef _Bool bool;
typedef unsigned int u32;
u32 strlen(const char *);
int strncasecmp(const char *, const char *, u32);
#ifndef AFTERGLOW_PORTABLE
u32 strlen(const char *s) {const char *p=s; while (*p) p++; return p-s;}
static int fold(unsigned char c) {return c>='A' && c<='Z' ? c+32 : c;}
int strncasecmp(const char *a,const char *b,u32 n) {
    while (n--) if (fold(*a++)!=fold(*b++)) return 1;
    return 0;
}
#else
static const char *memchr(const char *s,int c,u32 n) {
    while(n--) { if (*s==c) return s; ++s; } return NULL;
}
static const char *strchr(const char *s,int c) {return memchr(s,c,strlen(s)+1);}
static u32 strcspn(const char *s,const char *p) {
    u32 n=0; while(s[n] && s[n]!=*p) n++; return n;
}
#endif
"""
    if access:
        return c + """
typedef signed char s8;
#define OPTIONS 10
static int strcmp(const char *a,const char *b) {
    while (*a && *a==*b) {a++;b++;} return *a-*b;
}
static void strcpy(char *a,const char *b) {while ((*a++=*b++));}
""" + src
    c += "#define VALUES 9\n" + src + """
void entry(char *s, int n, u32 *out) {
    while(n--) {
        const char *section=s; s+=strlen(s)+1;
        const char *key=s; s+=strlen(s)+1;
        Part v = {s, 0xdead};
        const char *start=findSection(s,section);
        const char *hit=findKey(start,key,&v);
        *out++=start ? start-s : ~0u;
        *out++=hit ? hit-s : ~0u;
        *out++=v.at-s;
        *out++=v.len;
        *out++=hit ? lineOf(hit) : ~0u;
        s+=strlen(s)+1;
    }
}
"""
    return compile_test(tmp, c, "ini_scan.S")


def main():
    lines = [b"[game]", b"[GAME]extra", b"[]", b"[", b"[]=", b" [game]",
             b"[else]", b"[gAme", b"", b"foo=", b"FOO= \t", b"#foo=ignored",
             b" foo\r= a=b ", b"\vfoo\f=\t\x80", b"\t=empty", b"[foo=bar",
             b"foo", b"foo=second", b"=x", b"foo==", b"foo=\x01"]
    rng = random.Random(8433)
    cases = []
    for line in lines:
        for ending in (b"", b"\n", b"\r\n"):
            cases.append((b"game", b"foo", b"[game]\nfoo=old\n"+line+ending))
    for _ in range(1200):
        body = b"\n".join(rng.choices(lines, k=rng.randrange(28)))
        cases.append((rng.choice([b"game", b"ELSE", b""]), rng.choice([b"foo", b"", b"[foo", b"[]"]), body))
    with tempfile.TemporaryDirectory() as folder:
        state = build(Path(folder))

        def compare(batch, measure=False):
            data = b"".join(b"\0".join(row)+b"\0" for row in batch)
            args = (SRC, len(batch), DST)
            ref, before = run(state, "portable", args, data, 20*len(batch), DST, measure)
            result, after = run(state, "native", args, data, 20*len(batch), DST, measure)
            if ref != result:
                i = next(i for i in range(len(ref)) if ref[i]!=result[i])//20
                raise AssertionError((batch[i], ref[20*i:20*i+20], result[20*i:20*i+20]))
            if measure:
                print("100-section lookup including test input traversal C/PPC", before, after)
        for i in range(0,len(cases),64):
            compare(cases[i:i+64])
        ini = b"".join(b"[G%05d]\r\nvideo=auto\r\nlanguage = en\r\n"%i for i in range(100))
        compare([(b"G00099", b"language", ini)], True)
        print("PASS", len(cases), "INI lookups")


if __name__ == "__main__":
    main()
