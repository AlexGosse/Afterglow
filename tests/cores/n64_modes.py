"""Compare real Fast3D render state, tile pointers and dirty flags on big-endian PPC."""
from pathlib import Path
import random
import re
import struct
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32
from unicorn.ppc_const import UC_PPC_REG_MSR, UC_PPC_REG_0
from nes_engine import BASE, STOP, invoke
from n64 import CORE, ZIG

GFX = CORE / "glN64_GX"


def source():
    dp, sp, gbi = [(GFX / (name+".h")).read_text() for name in ("gDP", "gSP", "GBI")]
    d, s = [(GFX / (name+".cpp")).read_text() for name in ("gDP", "gSP")]
    dp_types = dp[dp.index("#define CHANGED_RENDERMODE"):dp.index("extern gDPInfo gDP;")]
    sp_types = sp[sp.index("#define CHANGED_VIEWPORT"):sp.index('#include "gbi_abi.h"')]
    constants = re.findall(r"^#define\s+G_(?:MDSFT_|TD_|TL_).*$", gbi, re.M)
    code = """
#define _BIG_ENDIAN 1
#define __GX__ 1
typedef unsigned char u8;
typedef unsigned short u16;
typedef signed short s16;
typedef unsigned u32;
typedef int s32;
typedef unsigned long long u64;
typedef float f32;
#define _SHIFTR(v,s,w) (((u32)v >> s) & ((0x01 << w) - 1))
// GXcastu16f32 is an exact binary scaling by GQR3's 16 fractional bits.
static inline f32 GXcastu16f32(u16 x) { return x * (1.f/65536.f); }
""" + "\n".join(constants) + "\n" + dp_types + sp_types + """
gSPInfo gSP;
gDPInfo gDP;
"""
    for unit in [d, s]:
        i = unit.index("#ifdef AG_MODES_PPC")
        code += unit[unit.index("static_assert", i):unit.index("#else", i)]
    start = s.index("static u32 _gSPDetailBaseTile")
    impl = s[start:s.index("\n#endif\n\n#ifndef AG_FLOW_PPC", start)]
    impl += d[d.index("void gDPSetOtherMode("):d.index("\n#endif\n\n#if !defined(AG_MODES_PPC)")]
    impl += d[d.index("void gDPPipelineMode("):d.index("\n#endif\n\n/*void RSP_UpdateColorImage")]
    for name in ["F3D", "F3DEX2"]:
        src = (GFX / (name+".cpp")).read_text()
        i = src.index("void "+name+"_Texture(")
        j = src.index("\n}", src.index("void "+name+"_SetOtherMode_L(")) + 2
        impl += src[i:j] + "\n"
    fns = re.findall(r"^(?:bool|void) (\w+)\(", impl, re.M)
    assert len(fns) == 25
    # Both paths share globals so raw pointers in the two snapshots agree.
    code += 'extern "C" {\n'
    code += 'void gSPTexture(f32, f32, s32, s32, s32);\n'
    code += "\n".join(f"#define {fn} ref_{fn}" for fn in fns)
    code += "\nbool needReplaceTex1ByTex0();\n" + impl
    code += "\n".join(f"#undef {fn}" for fn in fns)
    for prefix in ("ref_", ""):
        code += f"""
void {prefix}direct(u32 a,u32 b,s32 level,s32 tile,s32 on) {{
    {prefix}gSPTexture(__builtin_bit_cast(f32,a),__builtin_bit_cast(f32,b),level,tile,on);
}}
"""
    return code + "}\n", ["direct" if f == "gSPTexture" else f for f in fns]


def build(tmp):
    code, handlers = source()
    (tmp/"reference.cpp").write_text(code)
    subprocess.run([ZIG, "c++", "-target", "powerpc-freestanding-eabi", "-ffreestanding",
                    "-O3", "-fno-exceptions", "-c", "reference.cpp", "-o", "ref.o"], cwd=tmp, check=True)
    subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi", "-c",
                    GFX / "modes.S", "-o", "modes.o"], cwd=tmp, check=True)
    subprocess.run([ZIG, "ld.lld", "-m", "elf32ppc", "-Ttext=0x100000", "-e", "F3D_Texture",
                    "ref.o", "modes.o", "-o", "test.elf"], cwd=tmp, check=True)
    cpu = Uc(UC_ARCH_PPC, UC_MODE_BIG_ENDIAN | UC_MODE_PPC32)
    cpu.reg_write(UC_PPC_REG_MSR, cpu.reg_read(UC_PPC_REG_MSR) | (1 << 13))
    cpu.mem_map(BASE, 0x210000)
    with (tmp / "test.elf").open("rb") as f:
        elf = ELFFile(f)
        for sec in elf.iter_sections():
            if sec["sh_flags"] & 2 and sec.data_size:
                assert sec["sh_addr"] + sec.data_size < STOP
                cpu.mem_write(sec["sh_addr"], sec.data())
        syms = list(elf.get_section_by_name(".symtab").iter_symbols())
        symbols = {s.name: s["st_value"] for s in syms}
        sizes = {s.name: s["st_size"] for s in syms}
    return (cpu, symbols), handlers, sizes


def cases(fn, rng):
    if "SetOtherMode_" in fn:
        for shift in range(32):
            for n in range(1, min(31, 32-shift)+1):
                word = (32-shift-n) << 8 | (n-1) if fn.startswith("F3DEX2") else shift << 8 | n
                yield word, rng.getrandbits(32)
    elif fn == "direct":
        for i, a in enumerate((0, 0x80000000, 0x3f800000, 0xbf800000, 0x40000000, 0x3e800000)):
            for b in (0, 0x80000000, 0x3f800000, 0x3c000000):
                yield a, b, i % 2, i, i*3
    elif fn.endswith("_Texture"):
        for i in range(256):
            yield (i % 8) << 8 | (i % 2) << 11 | i, ((1 << (i%17))-1) << 16 | i
    else:
        for _ in range(128):
            yield rng.getrandbits(32), rng.getrandbits(32)


def main():
    assert "CAST_SetGQR3(GQR_TYPE_U16, 16)" in (CORE / "n64.c").read_text()
    with tempfile.TemporaryDirectory() as tmp:
        machine, handlers, sizes = build(Path(tmp))
    cpu, sym = machine
    rng = random.Random(814)
    count = 0
    totals = [0, 0]
    for fn in handlers:
        for i, args in enumerate(cases(fn, rng)):
            dp = bytearray(rng.randbytes(sizes["gDP"]))
            sp = bytearray(rng.randbytes(sizes["gSP"]))
            dp[1] = (dp[1] & 0xf8) | (i % 8)
            struct.pack_into(">III", sp, 17052, i//8 % 2, 1, i//16 % 8)
            results = []
            for k, prefix in enumerate(("ref_", "")):
                cpu.mem_write(sym["gDP"], bytes(dp))
                cpu.mem_write(sym["gSP"], bytes(sp))
                _, steps = invoke(machine, prefix+fn, args, {}, i%32 == 0)
                totals[k] += steps
                result = cpu.reg_read(UC_PPC_REG_0+3) if fn == "needReplaceTex1ByTex0" else None
                results.append((result, cpu.mem_read(sym["gDP"], len(dp)), cpu.mem_read(sym["gSP"], len(sp))))
            for j, (a, b) in enumerate(zip(*results)):
                if a != b:
                    assert j, (fn, args, a, b)
                    off = next(x for x, (lhs, rhs) in enumerate(zip(a, b)) if lhs != rhs)
                    raise AssertionError((fn, args, j, off, a[off:off+8], b[off:off+8]))
            count += 1
    print("PASS", len(handlers), "mode and texture handlers,", count, "cases")
    print("C++/PPC instructions sampled every 32 cases per handler", totals)


if __name__ == "__main__":
    main()
