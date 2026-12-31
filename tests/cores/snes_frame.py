"""Run a synthetic LoROM across frames, state restore and reset on big-endian PPC."""
from bisect import bisect_right
from collections import Counter
from pathlib import Path
from random import Random
from struct import unpack
from tempfile import TemporaryDirectory

from elftools.elf.elffile import ELFFile
from unicorn import UC_HOOK_BLOCK, UC_HOOK_CODE
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_LR, UC_PPC_REG_PC, UC_PPC_REG_MSR
from snes_color import SNES, STACK, STOP, build_ppu

WRAPPER = """
#include "engine.c"
/* Standalone test binary, no platform libraries. */
void *memcpy(void *d, const void *s, size_t n) {
    for (size_t i = 0; i < n; ++i) ((U8 *)d)[i] = ((const U8 *)s)[i];
    return d;
}
void *memset(void *d, int v, size_t n) {
    for (size_t i = 0; i < n; ++i) ((U8 *)d)[i] = v;
    return d;
}
int memcmp(const void *a, const void *b, size_t n) {
    for (size_t i = 0; i < n; ++i) {
        int v = ((const U8 *)a)[i] - ((const U8 *)b)[i];
        if (v) return v;
    }
    return 0;
}
static U8 rom[32768], ram[1];
static int info[4];
void *inputs[] = {rom, S.wram, info, outRoom, made};
NOINLINE int snapshot(U8 *state) {
    info[3] = ag_state(state, 0x80000);
    return info[3] != 0;
}
int step(U8 *state, int action) {
    if (action == 0 && !ag_load(rom, sizeof rom, ram, sizeof ram)) return 0;
    if (action == 2 && !ag_setState(state, ag_state(NULL, 0))) return 0;
    if (action == 3) ag_reset();
    if ((action == 0 || action == 3) && rom[0x1ffc]) {
        /* Wait on a timer, publish the tick count, and repeat. */
        U32 timer = rom[0x1ffc] - 1;
        const U8 poll[] = {0xe4, 0xfd + timer, 0xf0, 0xfc, 0xc4, 0xf4, 0x2f, 0xf8};
        memcpy(A.ram + 0x200, poll, sizeof poll);
        A.pc = 0x200;
        A.control |= 1u << timer;
        A.timerTarget[timer] = timer == 2 ? 1 : 5;
    }
    if ((action == 0 || action == 3) && rom[0x1fff]) {
        /* Synthetic active noise voices loop a BRR block. Include both
           pitched voices that refill and stationary ones. */
        A.dsp[0x6c] = 0x3f;
        A.dsp[0x3d] = (1u << rom[0x1fff]) - 1;
        A.dsp[0x0c] = A.dsp[0x1c] = 100;
        A.dsp[0x5d] = 0x20;
        A.ram[0x2003] = 0x40;
        A.ram[0x4000] = 3;
        if (rom[0x1ffe]) {
            /* The first noise voice drives the Gaussian voices. The
               mixed case alternates noise and BRR down the chain. */
            A.dsp[0x2d] = 0xfe;
            A.dsp[0x3d] = rom[0x1ffe];
            A.ram[0x4000] = 0xb3;
            for (int i=1; i<9; ++i) A.ram[0x4000+i] = 31*i;
        }
        for (int n=rom[0x1fff]; n<8; ++n) A.v[n].state = RELEASE;
        for (int n=0; n<rom[0x1fff]; ++n) {
            A.v[n].state = SUSTAIN;
            A.v[n].pitch = rom[0x1ffe] ? 1536+n*160 : (n & 1 ? 2048 : 0);
            A.v[n].env = 1536;
            A.v[n].block = 0x4000;
            A.v[n].at = 1;
            A.dsp[n*16] = 24;
            A.dsp[n*16 + 1] = 32;
            A.dsp[n*16 + 7] = 96;
            if (rom[0x1ffd] == 1) {
                /* Alternate ADSR attacks, decay and sustain. */
                A.v[n].state = n % 3;
                A.v[n].env = n % 3 == 0 ? 64 : 1960;
                A.dsp[n*16 + 5] = 0x82 + n * 16;
                A.dsp[n*16 + 6] = 0x72;
            } else if (rom[0x1ffd] == 2) {
                /* All four rate-controlled gain modes, including bent increase. */
                A.v[n].env = (n & 2) ? 896 : 1800;
                A.dsp[n*16 + 7] = 0x8e + (n & 3)*32;
            }
        }
    }
    ag_frame(true);
    ppu_finish(info, info + 1);
    info[2] = madeN;
    return snapshot(state);
}
"""


WORKLOADS = {
    "bytes": "49 a5",                   # EOR 8-bit immediate
    "copy": "",                         # copy input to output
    "blend": "18 7d 00 24",            # CLC / ADC $2400,X
    "palette": "29 1f 7c 49 1f 00",    # AND / EOR 16-bit colour
    "unmasked": "",                     # copy while drawing the entire BG
    "split": "",                        # unmasked, half-transparent tiles
    "layers": "",                       # enable every supported BG plus unused bits
    "sparse": "",                       # BG1 and BG3, with independent mosaic
    "timer0": "",                       # SPC700 timer reads at 8 kHz
    "timer2": "",                       # SPC700 timer reads at 64 kHz
    "irq": "",                          # interrupt once per scanline
}


def cartridge(depth=0, workload=None):
    rom = bytearray(32768)
    rom[0x7fd5] = 0x20
    rom[0x7ffd] = 0x80
    code = bytearray.fromhex("78 18 fb")  # SEI, CLC, XCE
    def write(reg, value, page=0x21):
        code.extend((0xa9, value, 0x8d, reg, page))

    # DMA a striped tile to VRAM under forced blank, shared by BG1 and OBJ.
    write(0, 0x80)
    write(0x15, 0x80)
    write(0x16, 0)
    write(0x17, 0)
    if depth:
        rng = Random(0x65816 + depth)
        write(5, {2: 0, 4: 1, 8: 3}[depth])
        # 2 KiB of varied tile graphics and a full 32x32 screen with
        # mixed palettes, flip bits and priorities. DMA both in one pass.
        rom[0x2000:0x2800] = rng.randbytes(2048)
        for i in range(1024):
            entry = rng.randrange(256 // depth) | rng.randrange(64) << 10
            start = 0x2800 + i*2
            rom[start:start+2] = entry.to_bytes(2, "little")
        rom[0x3000:0x3200] = rng.randbytes(512)
        write(0x21, 0)
        for reg, value in enumerate((0, 0x22, 0, 0xb0, 0, 0, 2)):
            write(reg, value, 0x43)
        write(0x0b, 1, 0x42)
    source = (0xa0, 0, 0, 16) if depth else (0x94, 0, 32, 0)
    for reg, value in enumerate((1, 0x18, 0, *source)):
        write(reg, value, 0x43)
    write(0x0b, 1, 0x42)
    write(0x07, 4)  # BG1 map at word 0x400
    write(0x21, 1)
    write(0x22, 0xe0)
    write(0x22, 3)
    write(0x21, 129)
    write(0x22, 31)
    write(0x22, 0)
    write(0x23, 10)  # Two overlapping BG1 windows, XOR
    for reg, value in enumerate((24, 119, 80, 207), 0x26):
        write(reg, value)
    write(0x2a, 2)
    write(0x2e, 0 if workload in ("unmasked", "split") else 1)
    if workload in ("layers", "sparse"):
        for bg in range(1, 4):
            write(0x07 + bg, 4)
            write(0x0d + bg*2, bg*11)
            write(0x0d + bg*2, 0)
        if workload == "sparse":
            write(6, 0x34)
        write(0x2c, 0xff if workload == "layers" else 0x15)
    else:
        write(0x2c, 17)
    write(0, 15)
    if workload == "irq":
        write(7, 84, 0x42)
        write(8, 0, 0x42)
        write(0, 0x10, 0x42)
        # Native IRQ vector. Save A, acknowledge $4211 in bank zero,
        # count interrupts in WRAM, restore A and return.
        rom[0x7fee:0x7ff0] = b"\x00\x88"
        rom[0x800:0x80a] = bytes.fromhex("48 af 11 42 00 ee 02 26 68 40")
    # REP, LDX, LDY, LDA, MVN $00:9000 -> $7e:2000.
    code.extend(bytes.fromhex("c2 30 a2 00 90 a0 00 20 a9 ff 01 54 7e 00"))
    if workload == "irq":
        code.append(0x58)  # CLI after MVN selected data bank $7e
    if workload:
        # Keep DB at $7e. Scan 256 words repeatedly, incrementing a
        # pass counter at $2600 to verify progress across frame boundaries.
        if workload == "bytes":
            code.extend((0xe2, 0x20))  # SEP, 8-bit A and 16-bit X/Y
        restart = len(code)
        code.extend(bytes.fromhex("a2 00 00"))
        loop = len(code)
        code.extend(bytes.fromhex("bd 00 20 " + WORKLOADS[workload]))
        code.extend(bytes.fromhex("9d 00 24 e8"))
        if workload != "bytes":
            code.append(0xe8)
        code.extend(bytes.fromhex("e0 00 02"))
        code.extend((0xd0, (loop-len(code)-2) & 255))
        code.extend(bytes.fromhex("ee 00 26"))
        code.extend((0x80, (restart-len(code)-2) & 255))
    else:
        code.append(0xdb)
    rom[:len(code)] = code
    rom[4096:4608] = bytes(range(256)) * 2
    rom[0x1400:0x1410] = (b"\x0f\x00" if workload == "split" else b"\xaa\x00") * 8
    return bytes(rom)


def replay(tmp, portable, profiles, *, roundtrip=False):
    # Only the opcodes in this cartridge need dispatch targets. Keeping the
    # full indirect branch graph takes minutes per build in LLVM.
    ops = (SNES / "cpuops.h").read_text()
    opcodes = "78 18 FB A9 8D C2 A2 A0 54 DB BD 9D E8 E0 D0 EE 80 7D 29 49 E2"
    if (0, "irq") in profiles:
        opcodes += " 58 48 AF 68 40"
    targets = ", ".join(f"[0x{op}] = &&L{op}" for op in opcodes.split())
    start = ops.index("{ A16(0)")
    (tmp / "cpuops.h").write_text(ops[:start] + "{ " + targets + " }" + ops[ops.index(";", start):])
    for file in ("engine.c", "cpu.c"):
        (tmp / file).write_bytes((SNES / file).read_bytes())
    sources = (SNES / "engine.mk").read_text().split("snes_SRC :=", 1)[1].splitlines()[0]
    asm = " ".join(s for s in sources.split() if s.endswith(".S"))
    kernel = build_ppu(tmp, portable, WRAPPER, asm, ("step",), "ag_snes_sprites", roundtrip=roundtrip)
    cpu, names, _ = kernel
    cpu.reg_write(UC_PPC_REG_MSR, cpu.reg_read(UC_PPC_REG_MSR) | 0x2000)
    for symbol in ("ag_snes_move", "ag_snes_brr"):
        assert (symbol in names) != portable
    expected = ("ag_snes_move", "ag_snes_sprites", "ag_snes_bg", "ag_dma_vram", "ag_snes_dual_window")
    seen = set()
    if not portable:
        for symbol in expected:
            cpu.hook_add(UC_HOOK_CODE, lambda u, pc, size, name: seen.add(name),
                         symbol, names[symbol], names[symbol])
    scenes = []
    for depth, profile in profiles.items():
        seen.clear()
        scenes.append(play(tmp, kernel, depth, profile))
        if not portable:
            assert seen == set(expected), set(expected) - seen
    return scenes


def play(tmp, kernel, scene, profile):
    cpu, names, (rom, wram, info, pixels, audio) = kernel
    depth, workload = scene[:2] if isinstance(scene, tuple) else (scene, None)
    voices = scene[2] if isinstance(scene, tuple) and len(scene) >= 3 else 0
    modulated = scene[3] if isinstance(scene, tuple) and len(scene) >= 4 else 0
    envelope = scene[4] if isinstance(scene, tuple) and len(scene) == 5 else 0
    data = bytearray(cartridge(depth, workload))
    if workload in ("timer0", "timer2"):
        data[0x1ffc] = int(workload[-1]) + 1
    data[0x1fff] = voices
    data[0x1ffe] = modulated
    data[0x1ffd] = envelope
    data = bytes(data)
    cpu.mem_write(rom, data)
    state = 0x380000
    frames = []
    passes = []
    interrupts = []
    for action in (0, 1, 2, 3):
        if action == 1 and profile is not None:
            # Count a steady frame after setup. Serialization belongs to the
            # test harness and isn't performed every frame on the console.
            blocks = Counter()
            stopped = []

            def count(u, pc, size, _):
                if pc == names["snapshot"]:
                    stopped.append(pc)
                    u.hook_del(hook)
                else:
                    blocks[pc] += size // 4

            cpu.ctl_flush_tb()
            hook = cpu.hook_add(UC_HOOK_BLOCK, count)
        if action == 2:
            cpu.mem_write(state, frames[0][2])
        cpu.reg_write(UC_PPC_REG_0 + 1, STACK)
        cpu.reg_write(UC_PPC_REG_0 + 3, state)
        cpu.reg_write(UC_PPC_REG_0 + 4, action)
        cpu.reg_write(UC_PPC_REG_LR, STOP)
        cpu.emu_start(names["step"], STOP, timeout=10000000)
        if action == 1 and profile is not None:
            assert stopped and blocks
            with (tmp / "test.elf").open("rb") as f:
                symbols = ELFFile(f).get_section_by_name(".symtab")
                functions = sorted((s["st_value"], s.name) for s in symbols.iter_symbols()
                                   if s["st_info"]["type"] == "STT_FUNC" or s.name.startswith("ag_snes_"))
            starts = [a for a, _ in functions]
            for pc, instructions in blocks.items():
                profile[functions[bisect_right(starts, pc) - 1][1]] += instructions
        assert cpu.reg_read(UC_PPC_REG_PC) == STOP and cpu.reg_read(UC_PPC_REG_0 + 3)
        assert cpu.mem_read(wram + 0x2000, 512) == data[4096:4608]
        if workload:
            counter_bytes = 1 if workload == "bytes" else 2
            passes.append(int.from_bytes(cpu.mem_read(wram + 0x2600, counter_bytes), "little"))
            if workload == "irq":
                interrupts.append(int.from_bytes(cpu.mem_read(wram + 0x2602, 2), "little"))
            if workload in ("copy", "unmasked", "layers", "sparse"):
                assert cpu.mem_read(wram + 0x2400, 512) == data[4096:4608]
            if workload == "bytes":
                assert cpu.mem_read(wram + 0x2400, 512) == bytes(v ^ 0xa5 for v in data[4096:4608])
        w, h, n, size = unpack(">4I", cpu.mem_read(info, 16))
        assert (w, h) == (256, 224) and 0 < n < 1024 and 0 < size <= 0x80000
        frames.append((bytes(cpu.mem_read(pixels, h * 1024)), bytes(cpu.mem_read(audio, n * 4)),
                       bytes(cpu.mem_read(state, size))))
    assert any(frames[1][0])
    if voices:
        assert len(set(frames[1][1])) > 8
    if depth:
        assert len(set(frames[1][0])) > 8
    assert frames[1] == frames[2]
    if interrupts:
        assert (interrupts[1] - interrupts[0]) % 65536 == 262, interrupts
        assert interrupts[1] == interrupts[2]
    if workload:
        delta = (passes[1] - passes[0]) % (1 << (8*counter_bytes))
        assert 0 < delta < 100 and passes[1] == passes[2], passes
    return frames


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        scenes = (0, 2, 4, 8, (0, "bytes"), (2, "copy"), (4, "blend"), (8, "palette"),
                  (0, None, 1), (0, None, 8), (0, None, 8, 1), (0, None, 8, 0x55),
                  (0, None, 8, 1, 1), (0, None, 8, 0x55, 2), (8, "unmasked"),
                  (2, "layers"), (4, "layers"), (8, "layers"), (4, "sparse"),
                  (0, "timer0"), (0, "timer2"), (0, "split"), (0, "irq"))
        counts = [{d: Counter() for d in scenes} for _ in range(2)]
        assert replay(Path(folder), True, counts[0]) == replay(Path(folder), False, counts[1])
        for depth in counts[0]:
            scene = depth[1] if isinstance(depth, tuple) else f"varied {depth} bpp" if depth else "striped"
            if scene == "layers":
                scene += f" {depth[0]} bpp"
            if scene is None:
                scene = f"modulation mask {depth[3]:02x}" if len(depth) == 4 else f"noise voices {depth[2]}"
                if len(depth) == 5:
                    scene = "ADSR" if depth[4] == 1 else "gain"
            for label, profiles in zip(("C", "PPC"), counts):
                profile = profiles[depth]
                print(f"{scene} {label} steady frame {sum(profile.values()):,} instructions",
                      profile.most_common(5))
            assert sum(counts[1][depth].values()) < sum(counts[0][depth].values())
    print("PASS SNES LoROM video, PCM, WRAM and serialized states across restore and reset")
