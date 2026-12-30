"""Exercise Mupen64Plus RSP predictor arithmetic with synthetic data."""
from pathlib import Path
import random
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32
from unicorn.ppc_const import UC_PPC_REG_0
from nes_engine import BASE, STOP, SRC, DST, COEF, DELTA, invoke
from n64 import CORE, ZIG


def build(tmp):
    (tmp / "assert.h").write_text("#define assert(x) ((void)0)\n")
    for src, name, flags in [
        (CORE / "rsp_hle/audio.c", "ref", ["-DAFTERGLOW_PORTABLE", "-Drdot=ref_dot",
                                          "-Dadpcm_compute_residuals=ref_decode"]),
        (CORE / "rsp_hle/audio.c", "native", ["-DRESAMPLE_LUT=target_lut"]),
        (CORE / "residuals.S", "asm", [])]:
        subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi", "-ffreestanding",
                        "-O3", "-fwrapv", "-I.", *flags, "-c", src, "-o", name+".o"],
                       cwd=tmp, check=True)
    subprocess.run([ZIG, "ld.lld", "-m", "elf32ppc", "-Ttext=0x100000", "-e", "rdot",
                    "ref.o", "native.o", "asm.o", "-o", "test.elf"], cwd=tmp, check=True)
    cpu = Uc(UC_ARCH_PPC, UC_MODE_BIG_ENDIAN | UC_MODE_PPC32)
    cpu.mem_map(BASE, 0x210000)
    with (tmp / "test.elf").open("rb") as f:
        elf = ELFFile(f)
        for sec in elf.iter_sections():
            if sec["sh_flags"] & 2 and sec.data_size:
                assert sec["sh_addr"] + sec.data_size < STOP
                cpu.mem_write(sec["sh_addr"], sec.data())
        symbols = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
    return cpu, symbols


def main():
    with tempfile.TemporaryDirectory() as tmp:
        state = build(Path(tmp))
    rng = random.Random(35)
    for n in range(33):
        buffers = {SRC: rng.randbytes(64), COEF: rng.randbytes(64)}
        values = []
        for name in ("ref_dot", "rdot"):
            invoke(state, name, (n, COEF, SRC), buffers, False)
            values.append(state[0].reg_read(UC_PPC_REG_0 + 3))
        assert values[0] == values[1]
    for case in range(64):
        buffers = {p: rng.randbytes(size) if case > 2 else
                   (b"\x80\x00", b"\x7f\xff", b"\0\0")[case] * (size//2)
                   for p, size in [(SRC, 16), (COEF, 32), (DELTA, 4), (DST, 16)]}
        for n in range(9):
            for src, history in [(SRC, DELTA), (DST, DELTA), (SRC, DST)]:
                measure = case == 10 and n == 8 and (src, history) == (SRC, DELTA)
                a, b = [invoke(state, func, (DST, src, COEF, history, n), buffers, measure)
                        for func in ("ref_decode", "adpcm_compute_residuals")]
                assert a[0] == b[0], (case, n, src, history)
                if measure:
                    print("Eight residuals, instructions C / PPC", a[1], b[1])
    print("PASS N64 reverse dot product and 1728 RSP residual cases, aliases and ABI")


if __name__ == "__main__":
    main()
