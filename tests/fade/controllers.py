"""Exercise Afterglow's production input gate, remote disconnects and sizing on PPC."""
from gamecube import PATCH, END, build
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_LR, UC_PPC_REG_PC, UC_PPC_REG_MSR


def section(file):
    body = PATCH.read_text().split("+++ b/loader/" + file + "\n")[1].split("\ndiff --git")[0]
    return "\n".join(line[1:] for line in body.splitlines() if line.startswith("+"))


def between(s, first, last):
    a = s.index(first)
    return s[a:s.index(last, a)]


STUB = """
typedef unsigned int u32;
typedef signed char s8;
typedef _Bool bool;
#define true 1
#define false 0
#define NULL ((void*)0)
#define WPAD_MAX_DEVICES 4
#define WPAD_STATE_ENABLED 1
#define WPAD_GetStatus() enabled
#define WPAD_Disconnect(i) (disconnected |= 1u << (i))
static int enabled,disconnected;
#define WPAD_ERR_NONE 0
typedef struct {int err;} WPADData;
static WPADData w[4];
static u32 held[8],padsThere;
#define WPAD_Data(i) (&w[i])
#define WPAD_ButtonsHeld(i) held[(i)+4]
#define PAD_ButtonsHeld(i) held[i]
static struct {int consoleSize,inset[6],gameSize,gameSmooth;} settings;
#define NARROW .75f
static int wideTV,row,own,rumble;
enum { ROW_SCALE, ROW_PICTURE, ROW_EDGES };
#define Settings_Changed() ((void)0)
#define Page_Sound(x) ((void)0)
"""
RUN = """
int run(int wide,int full,int inset,int direction,float *out) {
    wideTV=wide;
    row=ROW_SCALE;
    settings.consoleSize=wide+2*full;
    settings.inset[settings.consoleSize]=inset;
    change(direction);
    Draw_Shape(4/3.f,1,full,out,out+1);
    disconnected=enabled=0;
    Remotes_Off();
    if(disconnected) return 1;
    enabled=1;
    Remotes_Off();
    if(disconnected!=15) return 2;
    ordered=true;
    for(int i=0;i<8;i++) chosen[i]=-1;
    chosen[4]=0;
    w[0].err=-1;
    padsThere=1;
    if(playerOf(0)!=0) return 3;
    firstSample=true;
    held[0]=1;
    held[4]=8;
    if(gameHeld(0)||gameHeld(4)) return 4;
    firstSample=false;
    held[0]=3;
    if(gameHeld(0)!=2||gameHeld(4)) return 5;
    held[0]=0;
    if(gameHeld(0)) return 6;
    held[0]=1;
    if(gameHeld(0)!=1) return 7;
    w[0].err=0;
    if(playerOf(0)!=-1 || playerOf(4)!=0 || gameHeld(4)!=8) return 8;
    return 0;
}
"""


def main():
    import struct
    play = section("source/play.c")
    menu = section("source/quickmenu.c")
    assert "Remotes_Off();" in between(play, "if (!load())", "state = RUNS;")
    assert "if (!isProgram() && strcmp(fav.sys, \"WII\") != 0)\n\t\t\tRemotes_Off();" in menu
    assert "resting" not in between(play, "static void runOwn(", "static void goOn(")
    assert "+void HandleWiiMoteEvent(s32 chan) { (void)chan; }" in PATCH.read_text()
    c = STUB + "\n#define GAME_INSET_MAX " + section("include/settings.h").split("#define GAME_INSET_MAX ")[1].splitlines()[0] + "\n"
    c += between(section("source/remotes.c"), "void Remotes_Off(", "/* libogc")
    c += between(play, "#define DEVICES", "#ifdef DOLPHIN_TEST")
    c += between(play, "static void change(int by)", "/* False:")
    c += between(menu, "void Draw_Shape(", "void Draw_Again(")
    cpu, names = build(c + RUN)
    cpu.reg_write(UC_PPC_REG_MSR, cpu.reg_read(UC_PPC_REG_MSR) | 0x2000)
    dst = END-64
    for wide in (0,1):
        for full in (0,1):
            for inset in range(0,51,2):
                for direction in (-1,0,1):
                    cpu.reg_write(UC_PPC_REG_LR, END)
                    cpu.reg_write(UC_PPC_REG_0+1, END-256)
                    for i,arg in enumerate((wide,full,inset,direction,dst),3):
                        cpu.reg_write(UC_PPC_REG_0+i,arg & 0xffffffff)
                    cpu.emu_start(names["run"], END, count=10000)
                    assert cpu.reg_read(UC_PPC_REG_PC)==END and cpu.reg_read(UC_PPC_REG_0+3)==0
                    x,y=struct.unpack(">ff",cpu.mem_read(dst,8))
                    scale=1-min(50,max(0,inset-direction*2))/100 if direction else 1
                    assert abs(x-(480 if wide and not full else 640)*scale)<.001 and abs(y-480*scale)<.001
    print("PASS remote power, held input, reconnect and 312 size changes")


if __name__ == "__main__":
    main()
