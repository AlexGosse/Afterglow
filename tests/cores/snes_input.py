"""Test SNES controller packing, adapter selection and serial bit reads."""
from pathlib import Path
from random import Random
from struct import pack
from tempfile import TemporaryDirectory

from snes_color import SNES, build_ppu, run

WRAPPERS = """
#include "engine.c"
typedef U32 u32;
typedef U16 u16;
BUTTONS
SETPADS
static U32 raw[4];
void *inputs[] = { raw, cart.pad, S.joy, S.joyAt };
void mapping(U32 *out, U32 four)
{
    cart.four = four;
    setPads(raw);
    out[0] = cart.four;
}
void serial(U32 *out, U32 flags, U32 n, U32 count)
{
    cart.four = flags & 1;
    S.wrio = flags >> 1;
    S.joyLatch = flags >> 9;
    S.joyAt[0] = S.joyAt[1] = n;
    for (U32 i = 0; i < count; ++i) {
        *out++ = padBit(0);
        *out++ = padBit(1);
    }
    out[0] = S.joyAt[0];
    out[1] = S.joyAt[1];
}
void automatic(U32 *out, U32 flags)
{
    cart.four = flags & 1;
    S.wrio = flags >> 1;
    readPads();
}
"""


def main():
    core = (SNES.parent / "include/core.h").read_text()
    src = (SNES / "snes.c").read_text()
    buttons = core[core.index("enum { CORE_A"):core.index("};") + 2]
    code = WRAPPERS.replace("BUTTONS", buttons).replace(
        "SETPADS", src[src.index("static void setPads"):src.index("static void frame")])
    with TemporaryDirectory() as tmp:
        kernels = [build_ppu(Path(tmp), portable, code, "dma.S",
                             ("mapping", "serial", "automatic"), "ag_snes_pads")
                   for portable in (True, False)]
    rng = Random(816)

    def check(name, args, size, inputs, label=""):
        mutable = {"mapping": (1,), "automatic": (2, 3)}.get(name, ())
        ref, asm = [run(k, name, args, b"\xcc" * size, inputs, label, mutable)
                    for k in kernels]
        assert ref[0] == asm[0], (name, args, inputs)
        if label:
            print(f"SNES {label}, C {ref[1]}, PPC {asm[1]} instructions")

    for i in range(0, 4096, 4):
        data = pack(">4I", *(i+j for j in range(4)))
        check("mapping", (0,), 4, (data, rng.randbytes(20)), "four pads" if i == 256 else "")
    for four in (0, 1):
        for p3 in (0, 0x10000):
            check("mapping", (four,), 4, (pack(">4I", 0, 0xffffffff, p3, 0), rng.randbytes(20)))
    for flags in range(1024):
        pads = (bytes(16), rng.randbytes(20))
        n = (0, 1, 15, 16, 17, 0xffffffff)[(flags // 2) % 6]
        check("serial", (flags, n, 18), 152, pads,
              {0: "two serial pads", 1: "serial multitap"}.get(flags, ""))
        if flags < 512:
            check("automatic", (flags,), 4, pads + (rng.randbytes(8), rng.randbytes(8)),
                  {0: "two auto pads", 1: "auto multitap"}.get(flags, ""))
    print("PASS 4096 pad masks, adapter activation, serial and automatic reads")


if __name__ == "__main__":
    main()
