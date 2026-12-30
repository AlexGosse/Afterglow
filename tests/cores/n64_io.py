"""Compare N64 input and audio callbacks with the portable implementation."""
from pathlib import Path
import random
import struct
import subprocess
import tempfile

from n64 import Cartridge, CORE, ZIG, ROM, DST, GUARD


def build(tmp, portable):
    s = (CORE / "n64.c").read_text()
    plugin = (CORE / "main/plugin.h").read_text()
    h = (CORE.parent / "include/core.h").read_text()
    c = """
typedef unsigned char u8, BYTE;
typedef signed char s8;
typedef signed short s16;
typedef unsigned int u32, BOOL;
typedef unsigned long DWORD;
typedef int HWND, HINSTANCE;
typedef _Bool bool;
#define PLUGIN_MEMPAK 2
#define ATTRIBUTE_ALIGN(n) __attribute__((aligned(n)))
extern void *memcpy(void *, const void *, u32);
u32 ram_mask, ram_size;
u8 *rdram;
"""
    c += plugin[plugin.rindex("typedef struct", 0, plugin.index("} AUDIO_INFO;")):
                plugin.index("} BUTTONS;") + len("} BUTTONS;")]
    c += h[h.index("enum { CORE_A"):h.index("} CorePad;") + len("} CorePad;")]
    c += "\nCONTROL Controls[4];\n"
    c += s[s.index("#if defined(__powerpc__)"):s.index("/* ------------------------------------------------------------ memory")]
    start = s.index("#ifdef N64_NATIVE_IO\nbool pal")
    c += s[start:s.index("#endif", start)+6] + "\n"
    c += s[s.index("#define HEARD"):s.index("#endif /* portable audio")+6]
    c += """
void aiLenChanged(void);
void aiDacrateChanged(int);
void pads_in(const CorePad *p) { setPads(p); }
DWORD regs[3];
int rate(int region, DWORD value) {
    pal = region;
    audio.AI_DACRATE_REG = &regs[2];
    regs[2] = value;
    aiDacrateChanged(0);
    return rateNow;
}
int capture(u8 *src, DWORD offset, DWORD length, int used) {
    ram_size = 65536;
    ram_mask = ram_size - 1;
    rdram = src;
    audio.AI_DRAM_ADDR_REG = &regs[0];
    audio.AI_LEN_REG = &regs[1];
    regs[0] = offset;
    regs[1] = length;
    heardNow = used;
    aiLenChanged();
    return heardNow;
}
void *samples(void) { return heard; }
"""
    (tmp / "test.c").write_text(c)
    (tmp / "services.S").write_text(
        ".text\n.globl Core_Read,memset,memcpy\nCore_Read: blr\nmemset: blr\nmemcpy: blr\n")
    objects = []
    for path in (tmp / "test.c", tmp / "services.S", CORE / "io.S"):
        objects.append(path.stem + ".o")
        subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi", "-ffreestanding",
                        "-O3", *(["-DAFTERGLOW_PORTABLE"] if portable else []),
                        "-c", path, "-o", objects[-1]], cwd=tmp, check=True)
    subprocess.run([ZIG, "ld.lld", "-m", "elf32ppc", "-Ttext=0x100000", "-e", "pads_in",
                    *objects, "-o", "test.elf"], cwd=tmp, check=True)
    machine = Cartridge(tmp, portable, b"")
    # Short leaf callbacks use an instruction cap to avoid creating a
    # host timeout thread for every input poll. PC must still reach STOP.
    machine.limits = {"count": 100_000}
    machine.symbols = {name: name for name in machine.sym}
    return machine


def main():
    with tempfile.TemporaryDirectory() as tmp:
        ref, asm = (build(Path(tmp), p) for p in (True, False))
    rng = random.Random(64)
    for n in range(128):
        masks = [1 << n if n < 32 else rng.getrandbits(32) for _ in range(4)]
        data = b"".join(struct.pack(">IBBBB", b, rng.randrange(256), rng.randrange(256),
                                    rng.randrange(2), 255) for b in masks)
        results = []
        for m in (ref, asm):
            m.cpu.mem_write(DST, data)
            m.call("pads_in", DST)
            m.cpu.mem_write(DST, GUARD)
            for i in range(4):
                m.call("getKeys", i, DST + i*4)
            results.append((m.cpu.mem_read(m.sym["Controls"], 48), m.cpu.mem_read(DST, 32)))
        assert results[0] == results[1], (n, results)
    for region in (0, 1):
        for dac in (0, 508, 510, 1000, 12169, 12413, 65535, 0xfffffffe):
            assert ref.call("rate", region, dac) == asm.call("rate", region, dac)
    data = rng.randbytes(65536)
    for m in (ref, asm):
        m.cpu.mem_write(ROM, data)
        assert m.call("aiReadLength") == 0
    for offset, length, used in [(0, 0, 0), (65535, 64, 0), (7, 0xffffffff, 0),
                                 (13, 63, 8191), (32, 4096, 8192)] + [
            (rng.getrandbits(32), rng.getrandbits(32), rng.randrange(8193)) for _ in range(64)]:
        results = []
        for m in (ref, asm):
            buf = m.call("samples")
            m.cpu.mem_write(buf, b"\xcd" * 32768)
            count = m.call("capture", ROM, offset, length, used)
            results.append((count, m.cpu.mem_read(buf, 32768)))
        assert results[0] == results[1], (offset, length, used)
    print("PASS N64 controller bitfields, axes, presence, DAC and bounded audio DMA")


if __name__ == "__main__":
    main()
