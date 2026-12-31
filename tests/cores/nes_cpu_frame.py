"""Count CPU-only NES frames, retaining real 6502 dispatch and IRQ timing."""
from pathlib import Path
from tempfile import TemporaryDirectory

from nes_cpu import build, source
from nes_engine import SRC, DST, DELTA, invoke


def frame_source():
    # Accumulate timing events, rather than writing an unbounded trace.
    cpp = source().replace("static void FCEU_SoundCPUHook(int cycles) {event(0x50000000, _PC, cycles);}",
                           """static uint32 soundTrace;
static __attribute__((noinline)) void FCEU_SoundCPUHook(int cycles) {
    soundTrace = soundTrace*31 + (_PC << 8) + cycles;
}""")
    assert "static uint32 soundTrace;" in cpp
    return cpp + """
static uint32 mapTrace, switches;
static uint8 *romData;
static uint8 mappedByte(uint32 pc) {
    mapTrace = mapTrace*11 + (pc << 8) + _DB;
    return romData[pc];
}
static void mapper(int cycles) {
    mapTrace = mapTrace*17 + (_PC << 8) + _DB + cycles;
    if (switches && !(timestamp & 15)) {
        // The mapper runs after charging the opcode but before the
        // sound hook and operand reads. Exercise both live decisions.
        overclocking = timestamp & 32;
        ARead[0x8001] = (timestamp & 64) ? mappedByte : CartBR;
        Page[18] = romData + ((timestamp & 128) ? 2048 : 0);
    }
}
extern "C" void branchCases(uint32 *out, uint8 *rom, unsigned pc, unsigned op, unsigned mode) {
    for (unsigned i=0; i<32; i++) Page[i] = rom;
    readMemHook = mode & 1 ? &readHook : nullptr;
    writeMemHook = execMemHook = nullptr;
    overclocking = mode & 4;
    MapIRQHook = irqLog;
    const uint16 operand = pc + (readMemHook ? 3 : 1);
    const unsigned mask = op < 0x40 ? N_FLAG : op < 0x80 ? V_FLAG : op < 0xc0 ? C_FLAG : Z_FLAG;
    if (mode & 2) ARead[operand] = redirect;
    RAM = rom;
    for (unsigned i=0; i<256; i++) {
        memset(&X, 0, sizeof(X));
        timestamp = soundtimestamp = 0;
        trace = out;
        _PC = pc;
        _P = ((op & 32) != 0) ^ ((mode & 8) != 0) ? mask : 0;
        rom[pc] = op ^ (readMemHook ? 0xa5 : 0);
        rom[operand] = i ^ (readMemHook ? 0xa5 : 0);
        X6502_Run(1);
        *trace++ = timestamp;
        *trace++ = soundtimestamp;
        __builtin_memcpy(trace, &X, sizeof(X));
        out += 32;
    }
    ARead[operand] = operand < 2048 ? nesReadLowRAM : CartBR;
}
extern "C" void stackCases(uint32 *out, uint8 *rom, int mode, uint8 opcode) {
    for (unsigned i=0; i<32; i++) Page[i] = rom;
    readMemHook = (mode & 1) ? &readHook : nullptr;
    writeMemHook = (mode & 2) ? &writeHook : nullptr;
    MapIRQHook = mapper;
    for (int i=0; i<256; i++) {
        memset(&X, 0, sizeof(X));
        trace = out;
        _PC = mode & 32 ? 0xfffe : 0x8000;
        _P = i; _S = i;
        rom[_PC] = opcode ^ (readMemHook ? 0xa5 : 0);
        const unsigned lo = 256 + (uint8)(i + 1 + (opcode == 0x40));
        const unsigned hi = 256 + (uint8)(lo + 1);
        const unsigned arg = _PC + 1;
        if (mode & 4) ARead[lo] = redirect;
        if (mode & 8) ARead[hi] = redirect;
        if (mode & 16) ARead[arg] = redirect;
        RAM = rom;
        X6502_Run(1);
        __builtin_memcpy(trace, &X, sizeof(X));
        ARead[lo] = ARead[hi] = nesReadLowRAM;
        ARead[arg] = CartBR;
        out += 32;
    }
}
static void remapWrite(uint32 addr, uint8 value) {
    event(0x70000000, addr, value);
    BWrite[addr] = writeByte;
}
extern "C" void modify(uint32 *out, uint8 *rom, unsigned opcode, unsigned mode) {
    for (unsigned i=0; i<32; i++) Page[i] = rom;
    readMemHook = mode & 1 ? &readHook : nullptr;
    writeMemHook = mode & 2 ? &writeHook : nullptr;
    execMemHook = nullptr;
    MapIRQHook = irqLog;
    RAM = rom;
    const unsigned addr = mode & 4 ? 0x1aff : 0x2ff;
    const unsigned step = readMemHook ? 3 : 1;
    const unsigned xorMask = readMemHook ? 0xa5 : 0;
    rom[0x8000] = opcode ^ xorMask;
    rom[0x8000+step] = (addr & 255) ^ xorMask;
    rom[0x8000+step*2] = (addr >> 8) ^ xorMask;
    for (unsigned i=0; i<256; i++) {
        trace = out;
        memset(&X, 0, sizeof(X));
        _PC = 0x8000;
        _P = i;
        _A = i ^ 0x88;
        _S = 0xff;
        rom[addr & 2047] = i;
        ARead[addr] = mode & 8 ? mappedRead : mode & 4 ? nesReadMirrorRAM : nesReadLowRAM;
        BWrite[addr] = mode & 16 ? remapWrite : mode & 4 ? nesWriteMirrorRAM : nesWriteLowRAM;
        X6502_Run(1);
        *trace++ = rom[addr & 2047];
        __builtin_memcpy(trace, &X, sizeof(X));
        out += 64;
    }
}
extern "C" void start(uint8 *rom, int flags) {
    X6502_Init();
    switches = flags & 4;
    overclocking = false;
    romData = rom;
    ARead[0x8001] = CartBR;
    for (unsigned i=0; i<32; i++) Page[i] = rom;
    for (unsigned i=0; i<2048; i++) BWrite[i] = nesWriteLowRAM;
    for (unsigned i=2048; i<8192; i++) {
        ARead[i] = nesReadMirrorRAM;
        BWrite[i] = nesWriteMirrorRAM;
    }
    readMemHook = writeMemHook = execMemHook = nullptr;
    MapIRQHook = (flags & 1) ? mapper : nullptr;
    PAL = flags & 2;
    timestamp = soundtimestamp = soundTrace = mapTrace = 0;
    _PC = 0x8000; _S = 0xff;
}
extern "C" void frame(uint8 *dst) {
    RAM = dst;
    uint32 *out = (uint32 *)(dst+2048);
    for (int line=0; line<(PAL ? 312 : 262); ++line) {
        if (line == 128) _IRQlow |= FCEU_IQTEMP;
        if (line == 241) _IRQlow |= FCEU_IQNMI;
        X6502_Run(341);
        *out++ = timestamp; *out++ = soundtimestamp;
        *out++ = soundTrace; *out++ = mapTrace;
        __builtin_memcpy(out, &X, sizeof(X));
        out += sizeof(X)/4;
    }
}
"""


def rom_for(code):
    rom = bytearray(65536)
    code = bytes.fromhex(code) + bytes.fromhex("4c 00 80")
    rom[0x8000:0x8000+len(code)] = code
    rom[0x8100:0x8108] = bytes.fromhex("48 8a 49 33 85 12 68 60")
    rom[0x8200:0x8203] = bytes.fromhex("e6 10 40")  # INC $10 / RTI
    rom[0x8300:0x8303] = bytes.fromhex("e6 11 40")  # INC $11 / RTI
    rom[0x84ff:0x8501] = bytes.fromhex("90 fe")  # BCC across page
    rom[0x9000:0x9100] = bytes(range(256))
    rom[0x9800:0x9900] = bytes(reversed(range(256)))
    rom[0xfffa:] = bytes.fromhex("00 82 00 80 00 83")
    return bytes(rom)


def main():
    with TemporaryDirectory() as tmp:
        kernels = [build(Path(tmp), portable, frame_source) for portable in (True, False)]
    data = bytes(range(256))*256
    for k in kernels:
        invoke(k, "mapPages", [SRC], {SRC: data}, False)
    for opcode in (0x00, 0x20, 0x40, 0x60, 0x4c):
        for mode in (0, 1, 2, 3, 4, 8, 12, 16, 32, 48, 63):
            args = [DST, DELTA, mode, opcode]
            ref, fast = [invoke(k, "stackCases", args, {DST: bytes(32768), DELTA: data}, False)
                         for k in kernels]
            assert ref[0] == fast[0], (mode, opcode)
    print("PASS 14080 control transfers, stack wrap, redirected reads, write and read hooks")
    for opcode in range(0x10, 0x100, 0x20):
        for pc in (0x8000, 0x807f, 0x80fe, 0xfffe, 0xffff):
            for mode in (0, 1, 2, 3, 4, 7, 8, 11):
                args = [DST, DELTA, pc, opcode, mode]
                ref, fast = [invoke(k, "branchCases", args, {DST: bytes(32768), DELTA: data}, False)
                             for k in kernels]
                assert ref[0] == fast[0], (pc, mode, opcode)
    print("PASS 81920 relative branches with PC wrap, page crossings and callback changes")
    for opcode in (0x0e, 0x1e, 0x2e, 0x3e, 0x4e, 0x5e, 0x6e, 0x7e, 0xce, 0xde, 0xee, 0xfe,
                   0x0f, 0x3f, 0x5b, 0x6f, 0xbb, 0xdf, 0xfb):
        for mode in range(32):
            args = [DST, DELTA, opcode, mode]
            ref, fast = [invoke(k, "modify", args, {DST: bytes(65536), DELTA: data}, False)
                         for k in kernels]
            assert ref[0] == fast[0], (opcode, mode)
    print("PASS 155648 read-modify-write instructions, mirrors, hooks and mid-instruction remaps")
    for label, code in (
        ("calls", "20 00 81 e8 d0 fa"),
        ("copy", "bd 00 90 9d 00 02 e8 d0 f7"),
        ("registers", "8a a8 c8 98 aa d0 f9"),
        ("accumulate", "18 a5 20 65 21 85 20 e6 21"),
        ("stack", "08 48 8a 68 28 e8 d0 f8"),
        ("branch", "18 90 fd"),
        ("cross", "4c ff 84"),
        ("ram", "bd 00 02 5d 00 03 9d 00 04 e8 d0 f4"),
        ("mirror", "bd 00 90 9d 00 1a 5d 00 0a 9d 00 03 e8 d0 f1"),
        ("rmw", "fe 00 02 de 00 1b 7e 00 0c e8 d0 f4"),
    ):
        rom = rom_for(code)
        for k in kernels:
            invoke(k, "mapPages", [SRC], {SRC: rom}, False)
        for flags in (0, 1, 2, 3, 5, 7):
            for k in kernels:
                invoke(k, "start", [SRC, flags], {SRC: rom}, False)
            state = bytes(2048 + 312*64)
            for frame in range(2):
                ref, fast = [invoke(k, "frame", [DST], {DST: state, SRC: rom}, flags < 2 and frame == 1)
                             for k in kernels]
                assert ref[0] == fast[0], (label, flags, frame)
                state = bytes(ref[0][DST])
                assert state[16:18] == bytes([frame+1])*2, (label, flags, frame)
                if flags < 2 and frame:
                    print(f"NES {label} mapper {flags} frame CPU only C++ {ref[1]}, PPC {fast[1]}")
                    assert fast[1] < ref[1]
    print("PASS 120 NES CPU frames, PAL/NTSC, IRQ/NMI, RAM, registers, bank switches and callback timing")


if __name__ == "__main__":
    main()
