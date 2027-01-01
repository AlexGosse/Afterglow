"""Compare the texture hash and the vertex stream to the graphics chip with C++.

The stream goes to one address, as on the Wii. Hooks record what arrives there
in order, so a piece that is missing, doubled or out of place shows up.
"""
from pathlib import Path
import random
import struct
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import (Uc, UC_ARCH_PPC, UC_HOOK_CODE, UC_HOOK_MEM_WRITE,
                     UC_MODE_BIG_ENDIAN, UC_MODE_PPC32)
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_FPR0, UC_PPC_REG_MSR
from nes_engine import BASE, STOP, SRC, DST, DELTA, invoke
from n64_modes import GFX, ZIG

CORE = GFX.parent

PIPE = 0x2e0020


def build(tmp):
    crc = (GFX/"CRC.cpp").read_text()
    ogl = (GFX/"OpenGL.cpp").read_text()
    start = ogl.index("	for (int i = 0; i < OGL.numVertices; i++) {")
    loop = ogl[start:ogl.index("#endif\n	GX_End();", start)]
    h = (GFX/"OpenGL.h").read_text()
    code = r"""
typedef unsigned char u8, BYTE;
typedef unsigned u32, DWORD;
typedef float f32;
"""+crc[crc.index("static inline DWORD HashTurn"):crc.rindex("#endif")]+(
        h[h.index("struct GLVertex"):h.index("struct GLInfo")])+r"""
extern "C" DWORD c_hash(DWORD hash, void *p, DWORD n) { return Hash_Calculate(hash,p,n); }
extern "C" void hash_cpp(const u32 *in, u32 n, u32 *out) { out[0]=c_hash(in[0],(u8*)in+in[1],n); }
extern "C" DWORD ag_hash(DWORD, const void *, DWORD);
extern "C" void hash_ppc(const u32 *in, u32 n, u32 *out) { out[0]=ag_hash(in[0],(u8*)in+in[1],n); }
extern "C" DWORD ag_hash_palette(DWORD, const void *, DWORD);
extern "C" void palette_cpp(const u32 *in, u32 n, u32 *out) { out[0]=Hash_Palette(in[0],in+1,n); }
extern "C" void palette_ppc(const u32 *in, u32 n, u32 *out) { out[0]=ag_hash_palette(in[0],in+1,n); }
extern "C" DWORD ag_hash_rows(DWORD, const void *, DWORD, DWORD, DWORD, DWORD);
extern "C" void rows_cpp(const u32 *in, const void *tmem, u32 *out) { out[0]=Hash_Rows(in[0],tmem,in[1],in[2],in[3],in[4]); }
extern "C" void rows_ppc(const u32 *in, const void *tmem, u32 *out) { out[0]=ag_hash_rows(in[0],tmem,in[1],in[2],in[3],in[4]); }
extern "C" void ag_send_vertices(const GLVertex *, u32, volatile void *, u32);
extern "C" void send_ppc(const GLVertex *v, u32 n, u32 parts) {
    ag_send_vertices(v,n,(void*)PIPE,parts);
}
static inline void word(u32 x) { *(volatile u32*)PIPE=x; }
static inline void GX_Position3f32(f32 x,f32 y,f32 z) {
    word(__builtin_bit_cast(u32,x)); word(__builtin_bit_cast(u32,y)); word(__builtin_bit_cast(u32,z));
}
static inline void GX_TexCoord2f32(f32 x,f32 y) {
    word(__builtin_bit_cast(u32,x)); word(__builtin_bit_cast(u32,y));
}
static inline void GX_Color4u8(u8 r,u8 g,u8 b,u8 a) { word(r<<24|g<<16|b<<8|a); }
// GQR2: bytes with eight fraction bits, clamped.
static inline u8 GXcastf32u8(f32 x) { x*=256.f; return x<=0.f ? 0 : x>=255.f ? 255 : (u8)x; }
struct { u8 r,g,b,a; } GXcol;
extern "C" void send_cpp(const GLVertex *vertices, u32 n, u32 parts) {
    struct { bool GXuseCombW; int numVertices; const GLVertex *vertices; } OGL={!!(parts&1),(int)n,vertices};
    struct { bool usesT0, usesT1; } combiner={!!(parts&2),!!(parts&4)};
    float invW;
"""+loop+"}\n"
    (tmp/"draw.cpp").write_text(code.replace("PIPE", hex(PIPE)))
    for name in (tmp/"draw.cpp", GFX/"triangle.S", GFX/"hash.S"):
        subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi", "-ffreestanding",
                        "-O3", "-fno-exceptions", "-fno-strict-aliasing", "-ffp-contract=off",
                        "-c", name, "-o", name.name+".o"], cwd=tmp, check=True)
    subprocess.run([ZIG, "ld.lld", "-m", "elf32ppc", "-Ttext=0x100000", "-e", "send_cpp",
                    "draw.cpp.o", "triangle.S.o", "hash.S.o", *[f"--defsym={n}=0" for n in (      # only ag_add_triangle() needs these
                        "OGL", "gSP", "gDP", "GBI", "combiner", "cache", "ag_triangle_slow", "_Z17OGL_DrawTrianglesv")],
                    "-o", "draw.elf"], cwd=tmp, check=True)
    cpu = Uc(UC_ARCH_PPC, UC_MODE_BIG_ENDIAN | UC_MODE_PPC32)
    cpu.reg_write(UC_PPC_REG_MSR, cpu.reg_read(UC_PPC_REG_MSR) | 0x2000)
    cpu.mem_map(BASE, 0x210000)
    with (tmp/"draw.elf").open("rb") as f:
        elf = ELFFile(f)
        for sec in elf.iter_sections():
            if sec["sh_flags"] & 2 and sec.data_size:
                assert sec["sh_addr"]+sec.data_size < STOP
                cpu.mem_write(sec["sh_addr"], sec.data())
        symbols = {s.name: s for s in elf.get_section_by_name(".symtab").iter_symbols()}
    entry = symbols["ag_send_vertices"]
    return cpu, {k: s["st_value"] for k, s in symbols.items()}, entry["st_size"]


def pipe(cpu, begin, size):
    """Record the stream, and model the paired loads and byte stores."""
    sent = bytearray()
    ops, lane = {}, {}
    for pc in range(begin, begin+size, 4):
        insn = int.from_bytes(cpu.mem_read(pc, 4), "big")
        if insn >> 26 in (56, 60):
            ops[pc] = insn
            cpu.mem_write(pc, bytes.fromhex("60000000"))
    assert len(ops) == 8

    def paired(cpu, pc, _size, _user):
        if pc not in ops:
            return
        insn = ops[pc]
        reg = UC_PPC_REG_FPR0 + ((insn >> 21) & 31)
        addr = cpu.reg_read(UC_PPC_REG_0 + ((insn >> 16) & 31)) + (insn & 4095)
        assert not insn & 0x8000
        if insn >> 26 == 56:
            assert (insn >> 12) & 7 == 0
            first, lane[reg] = struct.unpack(">ff", cpu.mem_read(addr, 8))
            cpu.reg_write(reg, int.from_bytes(struct.pack(">d", first), "big"))
        else:
            assert (insn >> 12) & 7 == 2 and addr == PIPE
            first, = struct.unpack(">d", cpu.reg_read(reg).to_bytes(8, "big"))
            sent.extend(int(min(max(x*256, 0), 255)) for x in (first, lane[reg]))

    def write(_cpu, _access, _addr, size, value, _user):
        sent.extend((value & ((1 << size*8)-1)).to_bytes(size, "big"))

    cpu.hook_add(UC_HOOK_CODE, paired, begin=min(ops), end=max(ops))
    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=PIPE, end=PIPE+7)
    return sent


def check_layout():
    """Batches keep their vertex layout, so nothing may change it unnoticed."""
    users = 0
    for file in sorted(CORE.rglob("*.c*"))+sorted(CORE.rglob("*.h")):
        text = file.read_text(errors="replace")
        layouts = text.count("GX_ClearVtxDesc();")
        users += text.count("OGL_ClearVtxDesc();")
        allowed = {"OpenGL.cpp": 1, "OpenGL.h": 1}.get(file.name, 0)
        assert layouts == allowed, file
    assert users >= 8
    assert "OGL_triangleLayout = false;" in (GFX/"glN64.cpp").read_text()


def main():
    check_layout()
    with tempfile.TemporaryDirectory() as folder:
        cpu, symbols, size = build(Path(folder))
    state = cpu, symbols
    rng = random.Random(1999)

    lengths = [*range(0, 68), 128, 2048, 4095]
    for n in lengths:
        for align in range(4):
            # The word before the data is the hash so far. What surrounds
            # the data must not matter, so both runs see other bytes there.
            data = rng.randbytes(n)
            seed = rng.choice((0, 0xffffffff, rng.getrandbits(32)))
            results = []
            for name in ("hash_cpp", "hash_ppc"):
                source = struct.pack(">II", seed, 8+align)+rng.randbytes(align)+data+rng.randbytes(8)
                out, count = invoke(state, name, (SRC, n, DST), {SRC: source, DST: bytes(4)}, True)
                results.append((bytes(out[DST]), count))
            assert results[0][0] == results[1][0], ("hash", n, align)
        if n in (8, 32, 64, 2048):
            print("hash", n, "bytes C++ / PPC instructions", results[0][1], results[1][1])

    for trial in range(40):
        n = (16, 256)[trial & 1]
        seed, used = rng.getrandbits(32), [rng.randbytes(4) for _ in range(n)]
        results = [invoke(state, name, (SRC, n, DST), {SRC: struct.pack(">I", seed)+b"".join(x+rng.randbytes(4) for x in used), DST: bytes(4)}, True)
                   for name in ("palette_cpp", "palette_ppc")]
        assert bytes(results[0][0][DST]) == bytes(results[1][0][DST]), ("palette", n)
        if trial < 2:
            print("palette of", n, "C++ / PPC instructions", results[0][1], results[1][1])
    for trial in range(400):
        tmem = rng.randbytes(4096)
        line = rng.randrange(0, 20)
        row = rng.choice((8*line, rng.randrange(0, 200), 4*rng.randrange(0, 40)))
        shape = rng.getrandbits(32), rng.choice((0, rng.randrange(512))), line, row, rng.randrange(0, 70)
        if not trial:
            shape = 0xffffffff, 0, 8, 64, 32
        results = [invoke(state, name, (SRC, DELTA, DST), {SRC: struct.pack(">5I", *shape), DELTA: tmem, DST: bytes(4)},
                          not trial) for name in ("rows_cpp", "rows_ppc")]
        assert bytes(results[0][0][DST]) == bytes(results[1][0][DST]), shape
        if not trial:
            print("32 rows of 64 bytes, C++ / PPC instructions", results[0][1], results[1][1])

    sent = pipe(cpu, symbols["ag_send_vertices"], size)
    special = [0., -0., 1., -1., 1e-42, -1e-42, 3e38, -3e38, float("inf"), float("-inf")]
    vertices = 0
    for trial in range(400):
        n = (1, 3, 255)[trial % 3] if trial < 48 else rng.randrange(1, 40)
        data = b""
        for _ in range(n):
            fields = [rng.uniform(-200, 200) for _ in range(17)]
            fields[3] = rng.uniform(0.01, 300)
            fields[4:8] = [rng.uniform(-0.2, 1.2) for _ in range(4)]
            if trial >= 16:
                for at in (0, 1, 2, 3, 12, 13, 14, 15):
                    if not rng.randrange(6):
                        fields[at] = rng.choice(special)
                if not rng.randrange(4):
                    fields[2] = rng.choice((1, -1))*fields[3]
                fields[4+rng.randrange(4)] = rng.choice((0., 1., 255/256, 1/256))
            data += struct.pack(">17f", *fields)
        streams = []
        for name in ("send_cpp", "send_ppc"):
            del sent[:]
            _, count = invoke(state, name, (SRC, n, trial % 8), {SRC: data+rng.randbytes(68)}
                              if name == "send_ppc" else {SRC: data}, trial < 48)
            streams.append((bytes(sent), count))
        a, b = streams[0][0], streams[1][0]
        assert len(a) == 40*n
        if a != b:
            # An undefined product, such as 0 times infinity, may carry
            # either sign in software emulation.
            words = [struct.unpack(f">{10*n}I", x) for x in (a, b)] if len(a) == len(b) else [(1,), (0,)]
            for i, (x, y) in enumerate(zip(*words)):
                nan = all(w & 0x7fffffff > 0x7f800000 for w in (x, y))
                assert x == y or nan, (trial, n, i//10, i % 10, hex(x), hex(y))
        if trial < 24 and n == 255:
            print("255 vertices, parts", trial % 8, "C++ / PPC instructions", streams[0][1], streams[1][1])
        vertices += n
    print("PASS", len(lengths)*4, "hashes, 400 textures and", vertices, "vertices")


if __name__ == "__main__":
    main()
