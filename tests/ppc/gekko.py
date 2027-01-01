"""Runs big-endian PowerPC code with paired singles on a PC, see gekko.c. Needs a C compiler (ZIG or CC)."""
import bisect, ctypes as C, hashlib, os, pathlib, re, shlex, struct, subprocess, tempfile
from elftools.elf.elffile import ELFFile

HERE = pathlib.Path(__file__).resolve().parent
u32 = C.c_uint32


# three-operand forms take (d, a, c), (d, a, b) or (d, a, c, b); see the numbers in gekko.c
ACB = {"sum0": 10, "sum1": 11, "madds0": 14, "madds1": 15, "sel": 23, "msub": 28, "madd": 29, "nmsub": 30, "nmadd": 31}
AC, AB = {"muls0": 12, "muls1": 13, "mul": 25}, {"div": 18, "sub": 20, "add": 21, "merge00": 528, "merge01": 560, "merge10": 592, "merge11": 624}
ONE = {"neg": 40, "mr": 72, "nabs": 136, "abs": 264}


def encode(source):
    """Zig's assembler knows no paired singles: they become .long. Registers as numbers, %f1 or macro-free names only."""
    names = dict(re.findall(r"(?m)^#define\s+(\w+)\s+(\d+)\s*$", source))

    def one(m):
        op, args = m[2], [x.strip() for x in m[3].split(",")]
        v = [x if "(" in x else int(names.get(x, x.lstrip("%rf"))) for x in args]
        if op.startswith("psq_"):
            kind = op[4:]
            base = {"l": 56, "lu": 57, "st": 60, "stu": 61, "lx": 6, "stx": 7, "lux": 38, "stux": 39}[kind]
            if kind.endswith("x"):
                w = 4 << 26 | v[0] << 21 | v[1] << 16 | v[2] << 11 | v[3] << 10 | v[4] << 7 | base << 1
            else:
                disp, reg = re.fullmatch(r"(-?\d+)\(%?r?(\d+)\)", args[1]).groups()
                w = base << 26 | v[0] << 21 | int(reg) << 16 | v[2] << 15 | v[3] << 12 | int(disp) & 4095
        else:
            k, w = op[3:], 4 << 26 | v[0] << 21
            if k in ACB:
                w |= v[1] << 16 | v[2] << 6 | v[3] << 11 | ACB[k] << 1
            elif k in AC:
                w |= v[1] << 16 | v[2] << 6 | AC[k] << 1
            elif k in AB:
                w |= v[1] << 16 | v[2] << 11 | AB[k] << 1
            else:
                w |= v[1] << 11 | ONE[k] << 1
        return f"{m[1]}.long 0x{w:08x}"
    source = re.sub(r"/\*.*?\*/", lambda m: "\n" * m[0].count("\n"), source, flags=re.S)
    return re.sub(r"(?m)^((?:\w+:)?\s*)(ps\w+)\s+(.+?)\s*$", one, source)


class Cpu(C.Structure):
    _fields_ = [("r", u32 * 32), ("f", C.c_double * 32), ("p", C.c_double * 32), ("cr", u32), ("lr", u32), ("ctr", u32), ("xer", u32),
                ("pc", u32), ("gqr", u32 * 8), ("ran", C.c_uint64), ("clock", C.c_uint64), ("bad", u32), ("low", u32), ("size", u32),
                ("mem", C.c_void_p), ("hits", C.POINTER(u32)), ("hitLow", u32), ("hitWords", u32), ("fpscr", C.c_double)]


def library():
    source = HERE / "gekko.c"
    at = pathlib.Path(tempfile.gettempdir()) / f"gekko-{hashlib.sha256(source.read_bytes()).hexdigest()[:16]}.so"
    if not at.exists():
        cc = [os.environ["ZIG"], "cc"] if os.environ.get("ZIG") else shlex.split(os.environ.get("CC", "cc"))
        new = at.with_suffix(f".{os.getpid()}")
        subprocess.run(cc + ["-O2", "-w", "-fno-strict-aliasing", "-ffp-contract=off", "-shared", "-fPIC", "-o", str(new), str(source), "-lm"], check=True)
        new.replace(at)
    lib = C.CDLL(str(at))
    lib.gekko_run.argtypes, lib.gekko_run.restype = [C.POINTER(Cpu), u32, C.c_uint64], u32
    return lib


class Gekko:
    """One program with its memory: 0x80000000, size bytes. Arguments are whole numbers, or floats for the float registers."""
    STOP = 0x80000100

    def __init__(self, elf, size=0x2000000):
        self.lib, self.cpu = library(), Cpu()
        self.mem = C.create_string_buffer(size + 64)
        self.cpu.mem, self.cpu.low, self.cpu.size = C.addressof(self.mem), 0x80000000, size
        with open(elf, "rb") as f:
            e = ELFFile(f)
            for s in e.iter_segments():
                if s["p_type"] == "PT_LOAD" and s["p_filesz"]:
                    self.write(s["p_vaddr"], s.data())
            symbols = [(s.name, s["st_value"], s["st_info"]["type"]) for s in e.get_section_by_name(".symtab").iter_symbols() if s.name]
        self.at = {n: v for n, v, _ in symbols}
        self.functions = sorted((v, n) for n, v, t in symbols if v >= 0x80000000 and not n.startswith((".", "$")))
        self.cpu.r[13], self.cpu.r[2] = self.at.get("_SDA_BASE_", 0), self.at.get("_SDA2_BASE_", 0)
        self.top = 0x80000000 + size - 0x100

    def write(self, at, data):
        assert 0 <= at - 0x80000000 <= self.cpu.size - len(data)
        C.memmove(self.cpu.mem + at - 0x80000000, bytes(data), len(data))

    def read(self, at, n):
        return C.string_at(self.cpu.mem + at - 0x80000000, n)

    def call(self, name, *args, most=10**10):
        c = self.cpu
        c.r[1], c.lr, c.pc = self.top, self.STOP, self.at[name] if isinstance(name, str) else name
        r = f = 0
        for a in args:
            if isinstance(a, float):
                c.f[1 + f] = c.p[1 + f] = a
                f += 1
            else:
                c.r[3 + r] = a & 0xFFFFFFFF
                r += 1
        keep = [(i, c.r[i]) for i in range(14, 32)], [(i, c.f[i]) for i in range(14, 32)], c.cr & 0x00FFF000
        ran, clock = c.ran, c.clock
        end = self.lib.gekko_run(C.byref(c), self.STOP, most)
        if end or c.bad:
            word = struct.unpack(">I", self.read(end, 4))[0] if 0x80000000 <= end < 0x80000000 + c.size else 0
            raise RuntimeError(f"{name} stopped at {end:08x} (word {word:08x}), reason {c.bad:08x}")
        assert c.r[1] == self.top, "stack"
        assert all(c.r[i] == v for i, v in keep[0]), "saved registers"
        assert all(c.f[i] == v or v != v for i, v in keep[1]), "saved float registers"
        assert c.cr & 0x00FFF000 == keep[2], "saved condition fields"
        self.ran, self.clock = c.ran - ran, c.clock - clock
        return c.r[3]

    def profile(self, run):
        """Instructions in each function while run() runs, most first."""
        words = (self.functions[-1][0] - 0x80000000 >> 2) + 4096
        hits = (u32 * words)()
        self.cpu.hits, self.cpu.hitLow, self.cpu.hitWords = hits, 0x80000000, words
        run()
        self.cpu.hits = None
        starts, sums = [v for v, _ in self.functions], {}
        for i, n in enumerate(hits):
            if n:
                k = self.functions[bisect.bisect_right(starts, 0x80000000 + i * 4) - 1][1]
                sums[k] = sums.get(k, 0) + n
        self.hits = hits
        return sorted(sums.items(), key=lambda x: -x[1])
