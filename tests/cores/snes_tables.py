"""Check SNES PPU reset and restore lookup tables, including all CGRAM words."""
from pathlib import Path
from struct import pack
from tempfile import TemporaryDirectory

from snes_color import build_ppu, run

WRAPPERS = """
#include "engine.c"
void *inputs[] = { P.cgram, V.pal, V.bits, V.flip, V.count,
#if SNES_COLOR_PPC
    V.pairs
#else
    NULL
#endif
};
void tables(U8 *out)
{
    V.out = NULL;
    V.sprites = V.windows = false;
    ppu_tables();
    out[0] = V.out == outRoom;
    out[1] = V.sprites;
    out[2] = V.windows;
}
"""


def main():
    with TemporaryDirectory() as tmp:
        kernels = [build_ppu(Path(tmp), portable, WRAPPERS, "tiles.S",
                             ("tables",), "ag_snes_tables") for portable in (True, False)]
    for high in range(256):
        # Vary both even and odd palette slots over all high bytes.
        palette = pack(">256H", *(high * 256 + low for low in range(256)))
        inputs = (palette, b"\xcc" * 512, b"\xa5" * 2048, b"\xde" * 2048, b"\xaa" * 240)
        ref, asm = [run(k, "tables", (), bytes(3), inputs, high == 0, (1, 2, 3)) for k in kernels]
        assert ref[0] == asm[0] and asm[0][:3] == b"\x01" * 3, high
        if high == 0:
            cpu, _, inputs_ppc = kernels[1]
            expected = bytes(((i >> k) & 1) | (((i >> (k+4)) & 1) << 1)
                             for i in range(256) for k in (3, 2, 1, 0))
            assert cpu.mem_read(inputs_ppc[5], len(expected)) == expected
            print(f"SNES PPU tables, C {ref[1]}, PPC {asm[1]} instructions")
    print("PASS all 256 bit patterns and 65536 CGRAM values")


if __name__ == "__main__":
    main()
