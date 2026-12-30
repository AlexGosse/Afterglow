"""Execute synthetic nested Fast3D lists and individual state callbacks on PPC."""
from pathlib import Path
import random
import re
import struct
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32
from unicorn.ppc_const import UC_PPC_REG_MSR
from nes_engine import BASE, STOP, SRC, invoke
from n64 import CORE, ZIG

GFX = CORE / "glN64_GX"


def source():
    sp, rsp, gbi = [(GFX / (name+".h")).read_text() for name in ("gSP", "RSP", "GBI")]
    s, rs, dk, ex = [(GFX / (name+".cpp")).read_text()
                     for name in ("gSP", "RSP", "F3DDKR", "F3DEX2")]
    layouts = (sp[sp.index("#define CHANGED_VIEWPORT"):sp.index('#include "gbi_abi.h"')] +
               rsp[rsp.index("typedef struct"):rsp.index("extern RSPInfo")] +
               gbi[gbi.index("struct GBIInfo"):gbi.index("extern GBIInfo")])
    seg = re.search(r"^#define RSP_SegmentToPhysical.*", rsp, re.M).group()
    loop = rs[rs.index("ag_rsp_dispatch(&RSP,"):rs.index("/*\tif (OGL.frameBufferTextures")]
    impl = (s[s.index("#ifdef AG_FLOW_PPC"):s.index("void gSPCopyVertex(")] +
            s[s.index("#ifndef AG_FLOW_PPC\nvoid gSPSegment"):s.index("void gSPInsertMatrix(")] +
            s[s.index("#ifndef AG_FLOW_PPC\nvoid gSPEndDisplayList"):s.index("void gSPLine3D(")] +
            dk[dk.index("#ifdef AG_FLOW_PPC"):dk.index("void F3DDKR_Init(")] +
            ex[ex.index("#ifndef AG_FLOW_PPC"):ex.index("void F3DEX2_Special_1(")])
    # gSP.cpp and the GBI command wrappers are separate translation
    # units in production, so do not inline state setters into wrappers.
    names = re.findall(r"^void (\w+)\(", impl, re.M)
    impl = impl.replace("\nvoid gSP", "\n__attribute__((noinline)) void gSP")
    return names, """
#define TRUE 1
#define _SHIFTR(w,s,n) (((w)>>(s))&((1u<<(n))-1))
typedef unsigned char u8;
typedef unsigned u32;
typedef short s16;
typedef int s32;
typedef float f32;
struct MicrocodeInfo;
struct gDPTile;
typedef void (*GBIFunc)(u32,u32);
#include "gbi_abi.h"
""" + layouts + seg + """
extern "C" {
gSPInfo gSP;
RSPInfo RSP;
GBIInfo GBI;
u32 RDRAMSize = 4096;
u8 *RDRAM = (u8*)0x200020;
void F3D_MoveWord(u32 w0, u32 w1) {gSP.status[0] = w0; gSP.status[1] = w1;}
void gSPBranchLessZ(u32, u32, f32);
void gSPBranchLessW(u32, u32, f32);
void gSPDisplayList(u32);
void gSPBranchList(u32);
void gSPEndDisplayList();
void gSPSetGeometryMode(u32);
void gSPClearGeometryMode(u32);
void ag_rsp_dispatch(RSPInfo*,u8*,u32,GBIFunc*);
""" + impl + """
void depth(u32 addr, u32 vertex, u32 bits, u32 useW) {
    float threshold = __builtin_bit_cast(float,bits);
    if(useW) gSPBranchLessW(addr,vertex,threshold);
    else gSPBranchLessZ(addr,vertex,threshold);
}
void display(u32 w0, u32 w1) {
    if ((w0>>16)&1) gSPBranchList(w1);
    else gSPDisplayList(w1);
}
void end(u32, u32) {gSPEndDisplayList();}
void set(u32, u32 w1) {gSPSetGeometryMode(w1);}
void clear(u32, u32 w1) {gSPClearGeometryMode(w1);}
void run() {
#ifndef AFTERGLOW_PORTABLE
""" + loop + """
}
}
"""


def build(tmp, portable):
    names, code = source()
    (tmp/"wrapper.cpp").write_text(code)
    objs = []
    for src in (tmp/"wrapper.cpp", GFX/"flow.S", GFX/"display_list.S"):
        objs.append(src.name+".o")
        subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi", "-ffreestanding",
                        "-O3", "-fno-exceptions", "-I", GFX,
                        *(["-DAFTERGLOW_PORTABLE"] if portable else []),
                        "-c", src, "-o", objs[-1]], cwd=tmp, check=True)
    subprocess.run([ZIG, "ld.lld", "-m", "elf32ppc", "-Ttext=0x100000", "-e", "run",
                    *objs, "-o", "test.elf"], cwd=tmp, check=True)
    cpu = Uc(UC_ARCH_PPC, UC_MODE_BIG_ENDIAN | UC_MODE_PPC32)
    cpu.reg_write(UC_PPC_REG_MSR, cpu.reg_read(UC_PPC_REG_MSR) | (1 << 13))
    cpu.mem_map(BASE, 0x210000)
    with (tmp/"test.elf").open("rb") as f:
        elf = ELFFile(f)
        for sec in elf.iter_sections():
            if sec["sh_flags"] & 2 and sec.data_size:
                assert sec["sh_addr"] + sec.data_size < STOP
                cpu.mem_write(sec["sh_addr"], sec.data())
        symbols = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
    assert all(name in symbols for name in names)
    for op, name in {6: "display", 7: "F3DDKR_DMA_DList", 0xbc: "F3DDKR_MoveWord",
                     0xbf: "F3DDKR_DMA_Offsets", 0xb6: "clear", 0xb7: "set", 0xb8: "end"}.items():
        cpu.mem_write(symbols["GBI"]+op*4, struct.pack(">I", symbols[name]))
    return names, (cpu, symbols)


def put(dram, offset, *pairs):
    for i, pair in enumerate(pairs):
        struct.pack_into(">II", dram, offset+i*8, *pair)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        names, ref = build(Path(tmp), True)
        _, native = build(Path(tmp), False)
    rng = random.Random(6629)
    totals = [0, 0]
    cases = 0

    def check(name, args, stack=0, limit=18, measure=False, idle=False, boundary=False):
        nonlocal cases
        rsp = bytearray(212)
        sp = bytearray(rng.randbytes(17228))
        dram = bytearray(rng.randbytes(4096))
        struct.pack_into(">I", rsp, stack*4, 0x40)
        struct.pack_into(">I", rsp, 72, stack)
        struct.pack_into(">I", rsp, 112, 0xffffffff)
        struct.pack_into(">16I", sp, 0, 0, 0x100, 0x200, *[rng.randrange(512)*8 for _ in range(13)])
        if name == "depth":
            struct.pack_into(">II", sp, 2284+56*args[1]+8, *([args[2]]*2 if cases%2 else
                             [rng.getrandbits(32), rng.getrandbits(32)]))
        # DKR calls a segmented child, which executes a counted sub-list
        # and then branches without pushing before returning to its parent.
        stop = (0xb8000000, 0)
        put(dram, 0x40, (0x06000000, 0x01000000), (0xb6000000, 0xf0), stop)
        put(dram, 0x100, (0xbc000002, 1), (0x07030000, 0x02000000),
            (0x06010000, 0x01000080), stop)
        put(dram, 0x180, (0xbf123456, 0x78abcdef), stop)
        put(dram, 0x200, (0xb7000000, 0xfff), (0xbc00000a, 0x80), (0xb6000000, 2))
        if idle:
            put(dram, 0x40, (0x06010000, 0x40))
        if boundary:
            put(dram, 4088, (0xb7000000, 0x20000))
        outputs = []
        for machine in ([native] if boundary else [ref, native]):
            cpu, syms = machine
            cpu.mem_write(syms["RSP"], bytes(rsp))
            cpu.mem_write(syms["gSP"], bytes(sp))
            cpu.mem_write(syms["GBI"]+1024, struct.pack(">I", limit))
            _, steps = invoke(machine, name, args, {SRC: bytes(dram)}, measure)
            totals[len(outputs)] += steps
            outputs.append((cpu.mem_read(syms["RSP"], len(rsp)), cpu.mem_read(syms["gSP"], len(sp))))
        if boundary:
            assert struct.unpack_from(">I", outputs[0][0], 108)[0] == 0
        elif outputs[0] != outputs[1]:
            for lhs, rhs in zip(*outputs):
                if lhs != rhs:
                    off = next(i for i in range(len(lhs)) if lhs[i] != rhs[i])
                    raise AssertionError((name, args, stack, off, lhs[off:off+8], rhs[off:off+8]))
        if name == "run":
            result = outputs[0][0]
            assert struct.unpack_from(">II", result, 80) == (1, int(idle))
            if not idle:
                assert struct.unpack_from(">II", outputs[0][1], 17220) == (0xabcdef, 0x123456)
        cases += 1

    for name in names:
        if name == "gSPDMADisplayList":
            check(name, (0x200, 3), measure=True)
            check(name, (0x180, 1))
            check(name, (0x01000000, 5))
            check(name, (4088, 1), boundary=True)
            continue
        for i in range(64):
            addr = [0, 8, 0x38, 4088, 4092, 0x01000010, 0xf1000000, rng.getrandbits(32)][i % 8]
            args = (addr, rng.getrandbits(32))
            call = name
            if name == "gSPDlistCount":
                args = (rng.getrandbits(32), addr)
            elif name == "gSPSegment":
                args = (i%20, addr)
            elif name.startswith("gSPBranchLess"):
                call = "depth"
                args = (addr, rng.randrange(256), rng.getrandbits(32), int(name.endswith("W")))
            elif name == "F3DDKR_MoveWord":
                args = ((2, 10, 6)[i%3], addr)
            check(call, args, (i//8)%4, (1, 2, 18, 18)[i//16], measure=i == 32)
    check("gSPDisplayList", (0x100,), stack=17)
    check("gSPDlistCount", (3, 0x200), stack=17)
    check("run", (), measure=True)
    check("run", (), idle=True, measure=True)
    print("PASS", len(names), "handlers,", cases, "flow cases including nested lists and DMA bounds")
    print("C++/PPC instructions including dispatcher and DMA", totals)


if __name__ == "__main__":
    main()
