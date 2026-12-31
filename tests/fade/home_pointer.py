"""Test the Wii HOME overlay with synthetic KPADStatus samples on PowerPC."""
from pathlib import Path
import subprocess
import tempfile
from controllers import between, build, END, UC_PPC_REG_0, UC_PPC_REG_LR, UC_PPC_REG_PC

root = Path(__file__).resolve().parents[2]
menu = (root / "menu/afterglow-menu.patch").read_text()
part = menu.split("+++ b/resources/wiiflow_game_booter/homemenu/payload.c\n")[1].split("\ndiff --git")[0]
base = "".join(line[1:] + "\n" for line in part.splitlines()[1:] if line.startswith("+"))
with tempfile.TemporaryDirectory() as temp:
    file = Path(temp) / "homemenu/payload.c"
    file.parent.mkdir()
    file.write_bytes(base.encode())
    patch = (root / "nintendont/launch-video.patch").read_text()
    subprocess.run(["git", "apply", "--include=homemenu/payload.c", "-"], cwd=temp,
                   input=patch.encode(), check=True)
    overlay = file.read_text()
assert "*mark = MARK" not in overlay
c = """
typedef unsigned int u32;
typedef unsigned char u8;
typedef signed char s8;
static struct { unsigned stride; } head;
static u8 fresh[4], heard[4], keysRemote[4];
enum { UP=1,DOWN=2,PICK=4,BACK=8,padSeen=0,keysPad=0 };
#define lookPads(x) ((void)0)
#define callPad 0
static int channel;
static u32 x,y,valid;
static int readSample(int i, u32 *sample) {
    if(channel!=i) return 0;
    sample[0]=0x800;
    sample[8]=x;
    sample[9]=y;
    sample[23]=valid<<8;
    return 1;
}
#define KPAD(i,s,n,a,b) readSample(i,s)
"""
c += between(overlay, "static int hover;", "/* what it holds counts")
c += """
int run(int port,int pos) {
    channel=port;
    head.stride=0x84;
    x=pos&1 ? 0x3f000000 : 0xbf000000;
    y=pos&2 ? 0x3f000000 : 0xbf000000;
    hover=-1;
    valid=0;
    keys();
    if (hover!=-1) return 1;
    valid=1;
    fresh[port]=0;
    if (!(keys() & PICK) || hover!=pos) return 2;
    return 0;
}
"""
cpu, names = build(c)
for port in range(4):
    for pos in range(4):
        cpu.reg_write(UC_PPC_REG_LR, END)
        cpu.reg_write(UC_PPC_REG_0+1, END-256)
        cpu.reg_write(UC_PPC_REG_0+3, port)
        cpu.reg_write(UC_PPC_REG_0+4, pos)
        cpu.emu_start(names["run"], END, count=100000)
        assert cpu.reg_read(UC_PPC_REG_PC)==END
        assert cpu.reg_read(UC_PPC_REG_0+3)==0
print("PASS Wii HOME invalid pointer, four channels and four tile positions")

c = """
typedef unsigned int u32;
typedef unsigned char u8;
typedef signed char s8;
static volatile u8 keysPad;
enum { UP=1,DOWN=2,PICK=4,BACK=8 };
""" + between(overlay, "static void lookPads(", "static void clear(") + """
int run(u8 *pads) { keysPad=16; lookPads(pads); return keysPad; }
"""
cpu, names = build(c)
import random
rng = random.Random(41)
for case in range(2048):
    data = bytearray(rng.randbytes(48))
    expected = 16
    for i in range(0,48,12):
        data[i+10] = rng.randrange(2)
        if data[i+10]:
            continue
        expected &= 15
        b = int.from_bytes(data[i:i+2], "big")
        if b & 12 or 50 < data[i+3] < 206: expected |= 1
        if b & 3 or 50 < data[i+2] < 206: expected |= 2
        if b & 0x100: expected |= 4
        if b & 0x1200: expected |= 8
    cpu.mem_write(END-64, bytes(data))
    cpu.reg_write(UC_PPC_REG_LR, END)
    cpu.reg_write(UC_PPC_REG_0+1, END-256)
    cpu.reg_write(UC_PPC_REG_0+3, END-64)
    cpu.emu_start(names["run"], END, count=10000)
    assert cpu.reg_read(UC_PPC_REG_PC)==END
    assert cpu.reg_read(UC_PPC_REG_0+3)==expected
print("PASS 2048 four-pad Wii HOME combinations")
