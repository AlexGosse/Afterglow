"""FCEUX background shift registers and palette expansion on big-endian PPC."""
from pathlib import Path
import random
import tempfile

from unicorn import UC_HOOK_MEM_READ
from nes_engine import NES, DST, SRC, COEF, DELTA, build, invoke, words


def source():
    ppu = (NES / "fceultra/ppu.cpp").read_text()
    lookup = ppu[ppu.index("static void makeppulut(void) {"):].split("\n}")[0] + "\n}\n"
    decl = ppu[ppu.index("#if NES_BROADWAY\n// State shared"):ppu.index("// lasttile is really")]
    loop = ppu.split("#undef PPU_VRC5FETCH")[1].split("} else {", 1)[1].split("\n\t\t}")[0]
    mapped = ppu.split("#define PPUT_HOOK")[1].split("} else {", 1)[1]
    mapped = mapped.split("#undef PPUT_HOOK")[0].rsplit("}", 1)[0]
    sprite = ppu[ppu.index('#if NES_BROADWAY\nextern "C" void nes_expand_sprites'):
                 ppu.index("static void CopySprites(uint8 *target) {")]
    attrs = ppu[ppu.index("#define V_FLIP"):ppu.index("void FCEUI_DisableSpriteLimitation")]
    fetch = ppu[ppu.index('#if NES_BROADWAY\nextern "C" unsigned nes_fetch_sprites'):
                ppu.index('#if NES_BROADWAY\nextern "C" void nes_expand_sprites')]
    flags = "\n".join(line for line in ppu.splitlines()
                      if line.startswith(("#define GRAYSCALE", "#define PPU_status", "#define READPAL(",
                                          "#define Sprite16", "#define SpriteON", "#define MMC5SPRVRAMADR")))
    fill = next(line for line in (NES / "fceultra/utils/memory.h").read_text().splitlines()
                if line.startswith("#define FCEU_dwmemset"))
    return """
#include "kernels.h"
#define INLINE inline
typedef uint8_t uint8;
typedef uint32_t uint32;
#define FCEU_MAYBE_UNUSED
#define VRAMADR(V) &VPage[(V) >> 10][(V)]
#define RENDER_LOGP(p) ((void)0)
static uint32 ppulut1[256], ppulut2[256], ppulut3[128];
""" + lookup + decl + """
extern "C" void init() { makeppulut(); }
extern "C" void background(uint8 *P, uint32 *state, uint8 *data, uint8 *chr,
                           int firsttile, int numtiles, uint32 XOffset, uint32 vofs) {
    uint8 *start = P, *PALRAM = data + 4096;
    uint8 *vnapage[4], *VPage[8];
    for (int i=0; i<4; i++) vnapage[i] = data + 1024*i;
    for (int i=0; i<8; i++) VPage[i] = chr + (((7-i)-i)*1024);
    uint32 pshift[] = {state[0], state[1]}, atlatch = state[2], RefreshAddr = state[3];
    int X1, lasttile = firsttile + numtiles;
    const bool debug_loggingCD = false, PEC586Hack = false, ScreenON = true;
""" + loop.replace('"pputile.inc"', '"fceultra/pputile.inc"') + """
    state[0] = pshift[0]; state[1] = pshift[1]; state[2] = atlatch;
    state[3] = RefreshAddr; state[4] = P-start;
}
""" + attrs + flags + "\n" + fill + """
static uint8 *sprlinebuf, *SPRBUF, *PALRAM, PPU[4], numsprites, SpriteBlurp, sphitdata;
static int spork, sphitx;
""" + sprite + """
extern "C" void sprites(uint8 *dst, uint8 *sprites, uint8 *pal, int count, int flags) {
    sprlinebuf = dst; SPRBUF = sprites; PALRAM = pal;
    PPU[1] = flags & 1; PPU[2] = flags & 64;
    numsprites = count; SpriteBlurp = (flags >> 1) & 1;
    sphitx = 256; sphitdata = 0; spork = 1;
    RefreshSprites();
    dst[264] = numsprites; dst[265] = SpriteBlurp; dst[266] = spork;
    dst[267] = sphitdata; dst[268] = sphitx; dst[269] = sphitx >> 8;
}
static uint8 *SPRAM, *VPage[8], *MMC5SPRVPage[8];
static int scanline, maxsprites, MMC5Hack, geniestage;
static const bool debug_loggingCD = false;
void (*PPU_hook)(uint32);
static uint32 *events, mutations;
static unsigned pairs;
static __attribute__((noinline)) void hook(uint32 addr) {
    *events++ = addr;
    if (mutations && addr != 0x2000) {
        // Switch banks between the two plane reads and change the last
        // sprite's match status. The current pattern pointer must survive.
        MMC5Hack ^= 1;
        SPRAM[252] = scanline;
        SPRAM[255] ^= 0x83;
        SPRAM[3] ^= 0x4f;
        if (mutations & 1024 && ++pairs == 8) {
            maxsprites = 72 - maxsprites;
            PPU[0] ^= 32;
            scanline++;
        }
    }
}
""" + fetch + """
extern "C" void fetch_rows(uint8 *dst, uint8 *oam, uint8 *chr, int line, int flags, int limit) {
    SPRAM = oam; SPRBUF = dst;
    PPU_hook = flags & 256 ? hook : nullptr;
    mutations = flags & (512 | 1024);
    pairs = 0;
    events = (uint32 *)(dst+260);
    if (mutations) {
        SPRAM = dst+384;
        for (int i=0; i<256; ++i) SPRAM[i] = oam[i];
    }
    for (int i=0; i<8; i++) {
        VPage[i] = chr;
        MMC5SPRVPage[i] = chr + ((i ^ 4)-i)*1024;
    }
    PPU[0] = flags; PPU[1] = 16; PPU[2] = flags & 1 ? 0x60 : 0x40;
    MMC5Hack = flags & 2; geniestage = (flags >> 2) & 1;
    scanline = line; maxsprites = limit;
    FetchSpriteData();
    dst[256] = numsprites; dst[257] = SpriteBlurp; dst[258] = PPU[2];
}
static uint8 XOffset, *vnapage[4], *name_base, *pattern_base;
static __attribute__((noinline)) void mapped_hook(uint32 addr) {
    *events++ = addr;
    if (!mutations) return;
    XOffset = (XOffset + 1) & 7;
    PALRAM[addr & 15] ^= 63;
    uint32 page = (addr >> 10) & 3;
    vnapage[page] = name_base + (page ^ XOffset >> 1) * 1024;
    VPage[page] = pattern_base + ((int)XOffset - (int)page) * 1024;
    VPage[page+4] = VPage[page] - 4096;
}
extern "C" void mapped(uint8 *P, uint32 *state, uint8 *data, uint8 *chr,
                       int firsttile, int numtiles, uint32 offset, uint32 vofs) {
    uint8 *start = P;
    XOffset = offset; name_base = data; pattern_base = chr;
    PALRAM = (uint8 *)(state + 6 + numtiles * 3);
    for (int i=0; i<4; ++i) vnapage[i] = data + i*1024;
    for (int i=0; i<8; ++i) VPage[i] = chr;
    uint32 pshift[] = {state[0], state[1]}, atlatch = state[2], RefreshAddr = state[3];
    mutations = state[4]; events = state + 6; PPU_hook = mapped_hook;
    int X1, lasttile = firsttile + numtiles;
    const bool ScreenON = true;
    #define PPUT_HOOK
""" + mapped.replace('"pputile.inc"', '"fceultra/pputile.inc"') + """
    #undef PPUT_HOOK
    state[0] = pshift[0]; state[1] = pshift[1]; state[2] = atlatch;
    state[3] = RefreshAddr; state[4] = P-start; state[5] = XOffset;
}
"""


def mmc5_source():
    ppu = (NES / "fceultra/ppu.cpp").read_text()
    mmc5 = (NES / "fceultra/boards/mmc5.cpp").read_text()
    mapper = mmc5[mmc5.index("uint8* MMC5BGVRAMADR"):mmc5.index("static void mmc5_PPUWrite")]
    banks = "\n".join(line for line in mmc5.splitlines()
                      if line.startswith(("#define ABANKS", "#define BBANKS")))
    loop = ppu.split("#define PPUT_MMC5\n")[1].split("#undef PPUT_MMC5\n")[0]
    return source() + """
uint8 mmc5ABMode;
static uint8 *MMC5BGVPage[8];
static const bool newppu = false;
enum { PPUON=1, ppuphase=0, PPUPHASE_OBJ=1, PPUPHASE_BG=2 };
""" + banks + "\n" + mapper + """
extern "C" void mmc5(uint8 *P, uint32 *state, uint8 *data, uint8 *chr,
                     int firsttile, int numtiles, uint32 XOffset, uint32 vofs) {
    uint8 *start = P, *vnapage[4];
    PALRAM = data + 4096;
    const uint32 flags = state[4];
    mmc5ABMode = flags & 1;
    PPU[0] = flags & 32;
    const int MMC5Hack = 1, geniestage = 0, MMC5HackCHRMode = (flags >> 1) & 1;
    const int MMC5HackSPMode = (flags & 0xc0) | state[5], MMC5HackSPScroll = state[6], MMC5HackSPPage = state[7];
    scanline = state[8];
    uint8 *MMC5HackExNTARAMPtr = data + 4128, *MMC5HackVROMPTR = chr;
    uint32 MMC5HackVROMMask = flags >> 8, MMC50x5130 = (flags >> 2) & 3;
    for (int i=0; i<4; i++) vnapage[i] = data + 1024*i;
    for (int i=0; i<8; i++) {
        MMC5SPRVPage[i] = chr + i*1024;
        MMC5BGVPage[i] = chr + 16384 + i*1024;
    }
    uint32 pshift[] = {state[0], state[1]}, atlatch = state[2], RefreshAddr = state[3];
    int X1, lasttile = firsttile + numtiles;
    const bool ScreenON = true;
#define PPUT_MMC5
""" + loop.replace('"pputile.inc"', '"fceultra/pputile.inc"') + """
    state[0] = pshift[0]; state[1] = pshift[1]; state[2] = atlatch;
    state[3] = RefreshAddr; state[4] = P-start;
}
"""


def test_exram_boundary(builds, base):
    # mmc5.cpp allocates 1024 bytes and maps addresses modulo that size.
    # Compute the last two tile attributes independently of both implementations.
    # The old unmasked address is valid except on prefetch columns 32/33
    # when the row is 28/29. No real byte exists at index 1024.
    exram = bytes((i * 179 + 1) & 255 for i in range(1024))
    bad_reads = []
    handles = [b[0].hook_add(UC_HOOK_MEM_READ, lambda _, __, addr, *args: bad_reads.append(addr),
                            begin=SRC+5152, end=SRC+5183) for b in builds]
    wrapped = set()
    for scroll in range(32):
        row = scroll % 30
        for count in range(2, 35):
            expected = 0
            for col in (count - 2, count - 1):
                raw = 960 + 8 * (row // 4) + col // 4
                if raw >= len(exram):
                    wrapped.add((row, col))
                quadrant = (row // 2 % 2) * 2 + col // 2 % 2
                attr = exram[raw % len(exram)] >> (2 * quadrant) & 3
                expected = (expected >> 2) | (attr << 2)
            state = words([0, 0, 0, 0, 0xc0, 0, scroll, 0, 0])
            buffers = {DST: bytes(256), DELTA: state, SRC: bytes(4128) + exram}
            for b in builds:
                result, _ = invoke(b, "mmc5", [DST, DELTA, SRC, base, 0, count, 0, 0], buffers, False)
                assert int.from_bytes(result[DELTA][8:12], "big") == expected, (scroll, count)
    assert wrapped == {(28,32), (28,33), (29,32), (29,33)}
    assert not bad_reads, bad_reads[:4]
    for b, handle in zip(builds, handles):
        b[0].hook_del(handle)
    print("PASS MMC5 1056 ExRAM boundary cases, all attribute reads within 1 KiB")


def test_mmc5(tmp):
    rng = random.Random(5130)
    builds = [build(Path(tmp), portable, mmc5_source, "mmc5", "video.S", "nes_mmc5_extended")
              for portable in (True, False)]
    base = 0x400000
    patterns = rng.randbytes(1024*1024)
    for b in builds:
        invoke(b, "init", [], {}, False)
        b[0].mem_map(base, len(patterns))
        b[0].mem_write(base, patterns)
    test_exram_boundary(builds, base)

    def check(first, count, addr, flags, label="", boundary=12, row=3):
        line = rng.randrange(240)
        scroll = (row - (line >> 3)) & 31
        state = words([rng.getrandbits(32), rng.getrandbits(32), rng.randrange(16), addr,
                       flags, boundary, scroll, rng.randrange(64), line])
        buffers = {DST: rng.randbytes(256), DELTA: state, SRC: rng.randbytes(5152)}
        args = [DST, DELTA, SRC, base, first, count, rng.randrange(8), rng.choice([0,4096])+rng.randrange(8)]
        (ref, c), (asm, ppc) = [invoke(b, "mmc5", args, buffers, bool(label)) for b in builds]
        assert ref == asm, (args, flags, ref[DELTA].hex(), asm[DELTA].hex())
        if count >= 16:
            # Repeat the same palette so all MMC5 modes exercise paired expansion.
            assert invoke(builds[1], "mmc5", args, buffers, False)[0] == ref, args
        if label:
            print(f"NES MMC5 {label}: C++ {c}, PPC {ppc}")

    for mode in (0, 2):
        for x in range(32):
            for bank in range(4):
                first = rng.randrange(19)
                mask = rng.choice([0, 1, 7, 15, 31, 63, 127])
                flags = mode | (bank << 2) | (mask << 8) | rng.choice([0, 1, 32, 33])
                check(first, rng.randrange(16, 35-first), (rng.randrange(1024) << 5) | x, flags)
        check(0, 34, 0x756, mode | 0x3f04, "extended" if mode else "normal")
        check(1, 16, 0x113, mode | 0x3f04, "extended 16" if mode else "normal 16")
        check(0, 15, 0x71f, mode | 0x3f04)
        for split in (0x80, 0xc0):
            label = ("extended" if mode else "normal") + (" right" if split & 64 else " left")
            check(0, 34, 0x71f, mode | split | 0x3f04, "split " + label)
            check(0, 16, 0x71f, mode | split | 0x3f04, "split 16 " + label)
            for boundary in range(32):
                for row in range(32):
                    first = rng.randrange(19)
                    flags = mode | split | (rng.choice([0, 3, 7, 15, 31, 63]) << 8) | rng.choice([0,1,32,33])
                    check(first, rng.randrange(16, 35-first), rng.randrange(32768), flags,
                          boundary=boundary, row=row)
            # Last two prefetches reach the wrap of the 1 KiB ExRAM.
            for row in (28, 29, 30, 31):
                check(0, 34, 0x7fff, mode | split | 0x3f04, boundary=31, row=row)
            check(0, 15, 0x71f, mode | split | 0x3f04)
    for b in builds:
        assert b[0].mem_read(base, len(patterns)) == patterns


def main():
    rng = random.Random(168)
    with tempfile.TemporaryDirectory() as tmp:
        test_mmc5(tmp)
        builds = [build(Path(tmp), portable, source, "background", "video.S", "nes_background")
                  for portable in (True, False)]
        for b in builds:
            invoke(b, "init", [], {}, False)
        data, patterns = rng.randbytes(4128), rng.randbytes(8192)

        def mapped(first, count, offset, addr, row, mutate, blank=False, measure=False):
            state = words([rng.getrandbits(32), rng.getrandbits(32), rng.randrange(16), addr, mutate, 0])
            buffers = {DST: rng.randbytes(256), DELTA: state + bytes(count * 12) + data[4096:],
                       SRC: data, COEF: bytes(8192) if blank else patterns}
            args = [DST, DELTA, SRC, COEF, first, count, offset, row]
            (ref, c), (asm, ppc) = [invoke(b, "mapped", args, buffers, measure) for b in builds]
            assert ref == asm, (args, mutate, blank, ref[DELTA].hex(), asm[DELTA].hex())
            return c, ppc

        saved_rng = rng.getstate()
        for mutate in (0, 1):
            for x in range(32):
                for offset in range(8):
                    first = rng.randrange(28)
                    mapped(first, rng.randrange(1, 35-first), offset, (rng.randrange(1024) << 5) | x,
                           rng.choice([0, 4096]) + rng.randrange(8), mutate)
            for count, blank in ((8, False), (16, False), (34, False), (34, True)):
                pairs = [mapped(0, count, x & 7, 0x7fe0 + x, x % 8 | (x & 1) << 12, mutate, blank, True)
                         for x in range(32)]
                c, ppc = map(sum, zip(*pairs))
                print(f"NES mapped {count} tiles blank={blank} mutation={mutate}: C++ {c}, PPC {ppc}")
                if count >= 16:
                    assert ppc < c
        rng.setstate(saved_rng)

        def check(first, count, offset, addr, row, blank=False, label=""):
            state = words([rng.getrandbits(32), rng.getrandbits(32), rng.randrange(16), addr, 0])
            buffers = {DST: rng.randbytes(256), DELTA: state,
                       SRC: bytes(4128) if blank else data, COEF: bytes(8192) if blank else patterns}
            args = [DST, DELTA, SRC, COEF, first, count, offset, row]
            (ref, c), (asm, ppc) = [invoke(b, "background", args, buffers, bool(label)) for b in builds]
            assert ref == asm, (args, ref[DELTA].hex(), asm[DELTA].hex())
            if label:
                print(f"NES tiles {label}: C++ {c}, PPC {ppc}")

        for offset in range(8):
            for x in range(32):
                first = rng.randrange(27)
                count = rng.randrange(8, 35-first)
                check(first, count, offset, (rng.randrange(1024) << 5) | x,
                      rng.randrange(8) | (rng.randrange(2) << 12))
        saved_rng = rng.getstate()
        for offset in range(8):
            for first in (0, 1, 2):
                for count in range(1, 16):
                    addr = 0x7fff - (count // 2)
                    check(first, count, offset, addr, 0x1007)
                    mapped(first, count, offset, addr, 0x1007, 1)
        rng.setstate(saved_rng)
        check(0, 34, 3, 0x313, 0x1006, label="full line")
        check(0, 34, 0, 0, 0, True, "blank")
        check(6, 16, 5, 16, 7, label="16 tiles")
        check(6, 16, 5, 16, 7, True)
        for offset in range(8):
            for x in range(32):
                first = rng.randrange(19)
                check(first, rng.randrange(16, 35-first), offset,
                      (rng.randrange(1024) << 5) | x, rng.randrange(8) | (rng.randrange(2) << 12))

        def sprites(records, flags, label=""):
            buffers = {DST: rng.randbytes(270), SRC: records, COEF: rng.randbytes(32)}
            args = [DST, SRC, COEF, len(records) // 4, flags]
            (ref, c), (asm, ppc) = [invoke(b, "sprites", args, buffers, bool(label)) for b in builds]
            assert ref == asm, (args, label, records.hex())
            if label:
                print(f"NES sprite expansion {label}: C++ {c}, PPC {ppc}")

        for n in (0, 1, 2, 3, 8, 32, 64):
            for flags in (0, 1, 2, 3, 66, 67):
                sprites(rng.randbytes(n*4), flags)
        for bits in range(256):
            sprites(bytes([0x84, 1, bits, 255, bits, 0, bits, 255]) + bytes(8), bits)
        for n in (1, 4, 8, 64):
            sprites(bytes([255, 255, 0, 10]) * n, 2, f"{n} opaque")
            sprites(bytes([0, 0, 0, 10]) * n, 2, f"{n} blank")
            sprites(rng.randbytes(n * 4), 2, f"{n} mixed")

        def fetch(oam, line, flags, limit, label="", measure=False):
            buffers = {DST: rng.randbytes(640 if flags & 256 else 259), SRC: bytes(oam), COEF: patterns}
            args = [DST, SRC, COEF, line, flags, limit]
            (ref, c), (asm, ppc) = [invoke(b, "fetch_rows", args, buffers, measure or bool(label))
                                   for b in builds]
            assert ref == asm, (args, ref[DST].hex(), asm[DST].hex())
            if label:
                print(f"NES OAM {label}: C++ {c}, PPC {ppc}")
            return c, ppc

        for limit in (8, 64):
            for line in (0, 7, 8, 15, 16, 127, 239, 240):
                for flags in range(16):
                    fetch(rng.randbytes(256), line, flags, limit)
                    fetch(rng.randbytes(256), line, flags | 32, limit)
            for n in (0, 1, 7, 8, 9, 64):
                oam = bytearray(rng.randbytes(256))
                for i in range(64):
                    oam[4*i] = 200-(i%16) if i<n else 255
                fetch(oam, 200, 32, limit, f"{n} matches, limit {limit}")
        for limit in (8, 64):
            for height in (8, 16):
                flags = 256 | (32 if height == 16 else 8)
                for n in (0, 1, 4, 7, 8, 9, 32, 64):
                    oam = bytearray(rng.randbytes(256))
                    for i in range(64):
                        oam[4*i] = 180-(i % height) if i < n else 255
                        oam[4*i+2] = 128*(i & 1)
                    c, ppc = fetch(oam, 180, flags, limit, f"hook {height}px {n} matches limit {limit}")
                    if n == 9 and limit == 8:
                        assert ppc < c, (height, c, ppc)
                for index in range(64):
                    oam = bytearray([255]*256)
                    oam[index*4:index*4+4] = bytes((0, index, 128, index))
                    fetch(oam, index % height, flags, limit)
                for line in (0, 7, 8, 15, 16, 127, 239, 240):
                    for mode in range(16):
                        fetch(rng.randbytes(256), line, flags | mode, limit)
                        fetch(rng.randbytes(256), line, flags | mode | 512, limit)
        # Vary where the eighth callback lands, including an empty tail and
        # a lone match on the last OAM entry. Exercise a bank switch there.
        for tail in range(57):
            for height in (8, 16):
                flags = 256 | (32 if height == 16 else 8)
                oam = bytearray(rng.randbytes(256))
                for i in range(64):
                    oam[4*i] = 90 if i < 7 or i in (63-tail, 63) else 255
                fetch(oam, 90, flags, 64)
                fetch(oam, 90, flags | 512, 64)
                # A callback changing the limit and mode can invalidate
                # the ordinary tail. Compare the new scanline and both
                # directions of the limit change, including empty tails.
                for limit in (8, 64):
                    fetch(oam, 90, flags | 1024, limit)
        for limit in (8, 64):
            for grouping in (1, 4, 16):
                oam = bytearray(rng.randbytes(256))
                for i in range(64):
                    oam[4*i] = (i//grouping)*224//(64//grouping)
                for height in (8, 16):
                    flags = 256 | (32 if height == 16 else 8)
                    pairs = [fetch(oam, line, flags, limit, measure=True) for line in range(240)]
                    c, ppc = map(sum, zip(*pairs))
                    print(f"NES 240 lines {height}px limit {limit} groups {grouping}: C++ {c}, PPC {ppc}")
                    assert ppc < c


if __name__ == "__main__":
    main()
