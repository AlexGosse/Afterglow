"""Loops that wait for a line of the picture skip time, but never a line or an interrupt."""
from pathlib import Path
import re
import subprocess
import tempfile

from n64_dynacache import CORE, ZIG

CODE = """
#include <stdio.h>
#include <stdlib.h>
typedef unsigned int word;
struct { word vi_current, vi_delay, count_per_scanline, vi_v_sync; } vi_register;
struct { word pc, next_interrupt, vi_field; } r4300;
static word Count, next_vi, polls;
static word *get_event(int type) { return &next_vi; }
static void update_count(void) { }
#define VI_INT 1
#define long int
FUNCTION
int main(void) {
    unsigned state = 1;
    for (int i = 0; i < 20000; i++) {
#define RANDOM(n) ((state = state*1103515245+12345) >> 8) % (n)
        vi_register.count_per_scanline = 700+RANDOM(2000);
        vi_register.vi_v_sync = 525+RANDOM(2)*100;
        vi_register.vi_delay = vi_register.count_per_scanline*vi_register.vi_v_sync;
        word start = (word)RANDOM(1 << 24) << 8, step = 8+RANDOM(40), used = RANDOM(vi_register.vi_delay-2);
        next_vi = start+vi_register.vi_delay;
        Count = start+used;
        r4300.next_interrupt = RANDOM(3) ? next_vi : Count+RANDOM(next_vi-Count);
        r4300.pc = 0x80000000+4*i;
        word last = used/vi_register.count_per_scanline & ~1u;
        for (int n = 0; (int)(Count-r4300.next_interrupt) < 0; n++) {
            word before = Count, line = (Count-start)/vi_register.count_per_scanline;
            update_vi_current();
            polls++;
            if (vi_register.vi_current != (line & ~1u) || line > last+2) return printf("line %u %u %u\\n", vi_register.vi_current, line, last), 1;
            if (Count != before && (Count-start > (line+1)*vi_register.count_per_scanline || (int)(Count-r4300.next_interrupt) > 0))
                return printf("too far\\n"), 1;
            if (!n && Count != before) return printf("first\\n"), 1;
            last = vi_register.vi_current;
            Count += step;
        }
    }
    printf("PASS 20000 waits with %u reads\\n", polls);
    return polls > 20000000;
}
"""


def main():
    source = (CORE/"gc_memory/memory.c").read_text()
    function = re.search(r"inline (void update_vi_current\(\) \{.*?\n\})\n", source, re.S)[1]
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        (tmp/"wait.c").write_text(CODE.replace("FUNCTION", function))
        subprocess.run([ZIG, "cc", "-O2", "-fwrapv", "-w", "wait.c", "-o", "wait"], cwd=tmp, check=True)
        subprocess.run([tmp/"wait"], check=True)


if __name__ == "__main__":
    main()
