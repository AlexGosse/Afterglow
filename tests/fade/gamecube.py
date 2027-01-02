"""Exercise actual quickmenu shutdown paths with traced PPC hardware stubs."""
import os
from pathlib import Path
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_LR, UC_PPC_REG_PC


PATCH = Path(__file__).resolve().parents[2] / "nintendont/start-menu.patch"
BASE, END = 0x100000, 0x1ff000

STUBS = r"""
typedef unsigned int u32;
typedef short s16;
typedef int GRRLIB_texImg;
#define NULL 0
#define TRUE 1
#define true 1
#define false 0
#define bool int
#define SELF "self"
#define GAMES_APP "wii"
enum {HOST_PLAY=1, MUSIC_PLAYS=2, MUSIC_NONE=3, TILES=6, DOTS_PLACE=5};
static GRRLIB_texImg *bg,*font,*glow,*shadow,*pill,*saver,*word,*symbols,*hand[4],*on[TILES];
static int running,quit,thread,musicState,page,started,pickedAt,layoutW,layoutH;
static void *picture,*old;
static struct {int dx,dy,dark;} calm;
static int cubePose=1;
static s16 cubeRise[3];
#define Launch_KernelImage(...) logEvent('K')
#define Launch_SkyWait(start) logEvent((start) ? '>' : '<')
static int holdOK, height, canDraw;
volatile char trace[64];
static u32 pos;
static void logEvent(char x) {trace[pos++]=x;}
#define free(x) ((void)0)
#define GRRLIB_FreeTexture(x) ((void)0)
#define GX_SetCurrentGXThread() logEvent('G')
#define AgSound_Stop() logEvent('A')
#define dropMusic() logEvent(musicState == MUSIC_PLAYS ? '!' : 'D')
#define VIDEO_SetBlack(x) logEvent(x ? 'B' : '!')
#define VIDEO_Flush() logEvent('F')
#define VIDEO_WaitVSync() logEvent('V')
#define GRRLIB_ExitLight() logEvent('L')
#define GRRLIB_Exit() logEvent('X')
#define LWP_JoinThread(t,x) logEvent(quit ? 'J' : '!')
#define Host_Stop() logEvent('H')
#define Tap_Seen() 0
#define turnOff() logEvent('!')
#define AgSound_MusicLevel(n,ms) logEvent((n)==0 && (ms)>0 ? 'M' : '!')
#define saveAll() logEvent('S')
#define Back_Leaving(x) logEvent('R')
#define Launch_AheadDrop() logEvent('P')
#define screenY(y) (y)
static int rmode, wantSky, skyOn;
#define WaitSky_New() logEvent('N')
#define WaitSky_There() (height != 0 && started >= 1)
#define WaitSky_Begin(mode) (logEvent('W'), skyOn = canDraw)
#define WaitSky_On() skyOn
#define sprintf(...) (logEvent('T'),1)
#define Launch_SetReturn() logEvent('U')
#define Launch_Run(...) logEvent('Z')
#define addToWii(...) holdOK
#define strcmp(a,b) (*(a)-*(b))
#define strncmp(a,b,n) (*(a)-*(b))
"""
RUN = r"""
void run(int scenario) {
    pos=quit=0;
    running=1;
    wantSky=skyOn=0;
    canDraw=scenario!=8;
    musicState=MUSIC_PLAYS;
    started=scenario!=6;
    holdOK=scenario!=3;
    height=scenario==4 ? 0 : 480;
    page=scenario==5 ? HOST_PLAY : 0;
    if(scenario==7) {
        Quick_Stop();
        Quick_Stop();
    } else {
        start(scenario==0 ? "cube" : scenario==1 ? "other" : GAMES_APP, "play=game",10,scenario==0);
    }
    trace[pos]=0;
}
"""


def source():
    patch = PATCH.read_text()
    block = patch.split("+++ b/loader/source/quickmenu.c\n")[1].split("\ndiff --git")[0]
    quick = "\n".join(line[1:] for line in block.splitlines() if line.startswith("+"))
    assert "if (startDots || (cube && started >= 1))" in quick
    main = patch.split("+++ b/loader/source/main.c\n")[1].split("\ndiff --git")[0]
    assert "if(BlackBoot)\n+\t\t{\n+\t\t\tLaunch_KernelFrame();" in main
    assert "usleep(1000);\n+\t\t\tcontinue;" in main
    assert "if (BlackBoot)\n+\t\tQuick_BlackExit();" in main
    shutdown = quick[quick.index("static void stopMusic(void)"):quick.index("/* ---", quick.index("void Quick_BlackExit(void)"))]
    launch = quick[quick.index("static void start(const char *program"):quick.index("/* DRAWING THREAD, see play.h.")]
    handoff = patch.split("+++ b/loader/source/launch.c\n")[1].split("\ndiff --git")[0]
    handoff = handoff[handoff.index("void Launch_Run("):]
    assert handoff.index("Launch_SkyWait(true)") < handoff.index("closeAll();") < handoff.index("Launch_SkyWait(false)") < handoff.index("Quick_BlackExit();")
    assert "if (!WaitSky_On() && !sameIOS)" in handoff
    assert handoff.index("closeAll();") < handoff.index("WaitSky_End();") < handoff.index("SYS_ResetSystem(SYS_SHUTDOWN")
    return STUBS + shutdown + launch + RUN


def build(code):
    zig = os.environ.get("ZIG", "zig")
    cpu = Uc(UC_ARCH_PPC, UC_MODE_BIG_ENDIAN | UC_MODE_PPC32)
    cpu.mem_map(BASE, 0x100000)
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp, "launch.c").write_text(code)
        subprocess.run([zig, "cc", "-target", "powerpc-freestanding-eabi", "-ffreestanding",
                        "-O2", "-c", "launch.c", "-o", "launch.o"], cwd=tmp, check=True)
        subprocess.run([zig, "ld.lld", "-m", "elf32ppc", "-Ttext=0x100000", "-e", "run",
                        "launch.o", "-o", "launch.elf"], cwd=tmp, check=True)
        with Path(tmp, "launch.elf").open("rb") as f:
            elf = ELFFile(f)
            for sec in elf.iter_sections():
                if sec["sh_flags"] & 2 and sec.data_size:
                    cpu.mem_write(sec["sh_addr"], sec.data())
            symbols = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}

    return cpu, symbols


def main():
    cpu, symbols = build(source())
    # J/H/G join the draw thread, stop pages and reclaim GX. B/F/V blank
    # VI before light exit (L). N forgets an older picture, W starts to draw
    # the moving one and T tells the next program about it.
    # U installs the return stub, A/D stop DMA and release the music, and
    # Z hands control to Launch_Run. A/D must occur exactly once before Z.
    for i, (route, expected) in enumerate((
        ("GC", "SRPMNJK>H<GUADZ"),
        ("ordinary program", "SRPNJHADGXUZ"),
        ("moving Wii", "SRPMNJWHTUADZ"),
        ("Wii without hold", "SRPMNJK>H<GXUADZ"),
        ("nothing captured", "SRPMNJK>H<GXUADZ"),
        ("emulator fallback", "SRPMNJHADGXUZ"),
        ("Wii before expansion", "SRPMNJH<GXUADZ"),
        ("repeated shutdown", "JHADG"),
        ("no thread for it", "SRPMNJWK>H<GXUADZ"),
    )):
        cpu.reg_write(UC_PPC_REG_LR, END)
        cpu.reg_write(UC_PPC_REG_0 + 1, END - 256)
        cpu.reg_write(UC_PPC_REG_0 + 3, i)
        cpu.emu_start(symbols["run"], END, count=10000)
        assert cpu.reg_read(UC_PPC_REG_PC) == END
        trace = bytes(cpu.mem_read(symbols["trace"], 64)).split(b"\0")[0].decode()
        assert trace == expected, (route, trace, expected)
        print(route, trace)


if __name__ == "__main__":
    main()
