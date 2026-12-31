"""Exercise the main screen controller menu and the power source gate on PPC."""
from controllers import section, between, STUB, build, END
from unicorn.ppc_const import UC_PPC_REG_LR, UC_PPC_REG_0, UC_PPC_REG_PC

play = section("source/play.c")
home = section("source/quickmenu.c")
power = section("source/tap.c")
assert "int tile = GAMES, wait = 0;" in home
assert "alpha[TILES] = { [GAMES] = 1 }" in home
assert "if (p & (WHO | IN_LEAVE))" in home
assert "SYS_SetPowerCallback(consolePower)" in power
source = STUB + """
#define PIN_IN (&pin)
#define ALL_IN (&other)
#define NO_PINS 0xff000000
#define POWER 1
static u32 pin, other, taps;
static void tap(void) { ++taps; }
typedef struct {u32 down; int pointer, moved, px, py;} PageInput;
enum { IN_UP=1,IN_DOWN=2,IN_A=16,IN_B=32,IN_LEAVE=512,PAGE_HOME=2,PAGE_STAY=3 };
#define Draw_Text(...) ((void)0)
#define Draw_Tile(...) ((void)0)
#define snprintf(...) ((void)0)
#define WPAD_BUTTON_A 8
#define WPAD_BUTTON_B 4
#define WPAD_BUTTON_HOME 128
#define WPAD_CLASSIC_BUTTON_A 256
#define WPAD_CLASSIC_BUTTON_B 512
#define WPAD_CLASSIC_BUTTON_HOME 1024
#define PAD_BUTTON_B 2
#define PAD_BUTTON_A 1
#define memcpy(a,b,n) __builtin_memcpy(a,b,n)
"""
source += between(power, "static void consolePower(", "void Tap_Start(")
source += between(play, "#define DEVICES", "#ifdef DOLPHIN_TEST")
source += between(play, "static s8 joined[", "static void drawPlayers(")
source += between(play, "static float setFor =", "static int framePlayers(")
source += """
int run(void) {
    PageInput in = {IN_A,1,1,320,0};
    consolePower();
    pin = ~0u; consolePower();
    if (taps) return 1;
    pin=0; other=1; consolePower();
    if (taps!=1) return 2;
    enterPlayers();
    for(int i=0;i<4;i++){
        disconnected=0;
        in.py=176+54*i;
        controllers(&in);
        if(disconnected!=(1<<i)) return 3;
        disconnected=0;
        w[i].err=-1;
        controllers(&in);
        if(disconnected) return 4;
        w[i].err=0;
    }
    in.py=125;
    controllers(&in);
    if(!assigning) return 5;
    thinkPlayers();
    held[6]=8; thinkPlayers();
    held[1]=1; thinkPlayers();
    held[1]=0; thinkPlayers();
    held[1]=1;
    if(thinkPlayers()!=JOIN_SET || chosen[6]!=0 || chosen[1]!=1) return 6;
    in.down=IN_LEAVE;
    if(controllers(&in)!=PAGE_HOME) return 7;
    return 0;
}
"""
cpu, names = build(source)
cpu.reg_write(UC_PPC_REG_LR, END)
cpu.reg_write(UC_PPC_REG_0+1, END-256)
cpu.emu_start(names["run"], END, count=100000)
assert cpu.reg_read(UC_PPC_REG_PC)==END
assert cpu.reg_read(UC_PPC_REG_0+3)==0, cpu.reg_read(UC_PPC_REG_0+3)
print("PASS controller selection, disconnect, mixed player order and console power gate")

# The indicator is drawn from a snapshot. Reading it must never start Wi-Fi.
wifi = between(home, "static int wifi = NET_OFF;", "\n\t}\n\ttextLine(line")
c = """
typedef unsigned int u32;
#define CREAM 0xfff4e2ff
enum {NET_OFF, NET_WORKING, NET_OK, NET_FAILED};
#define Host_Online() (stateNow != NET_OFF)
#define Page_NetState(ip,gw) stateNow
#define gettime() tick
#define Draw_Text(...) ((void)0)
#define Draw_Icon(icon,x,y,w,color) colors[i] = (color)
static u32 colors[3], tick;
static int stateNow;
static void draw(void) {
    int i;
    colors[2]=0;
""" + wifi + "\n}\n" + between(home, "static const char *const tips[]", "static int playListed") + """
int run(void) {
    draw(); if (colors[2]) return 1;
    stateNow=NET_WORKING; draw(); u32 dim=colors[2];
    tick=1<<24; draw(); if(!dim || colors[2]==dim) return 2;
    stateNow=NET_OK; tick=0; draw(); if(colors[2]!=CREAM) return 3;
    stateNow=NET_FAILED; draw(); if(colors[2]!=dim || colors[0]!=CREAM) return 4;
    stateNow=NET_WORKING; draw(); stateNow=NET_OFF; draw(); if(colors[2]) return 5;
    for(tick=0;tick<256;tick++){
        unsigned prev=tipIndex;
        nextTip();
        if (tipIndex==prev || tipIndex>=sizeof(tips)/sizeof(tips[0])) return 6;
    }
    return 0;
}
"""
cpu, names = build(c)
cpu.reg_write(UC_PPC_REG_LR, END)
cpu.reg_write(UC_PPC_REG_0+1, END-256)
cpu.emu_start(names["run"], END, count=100000)
assert cpu.reg_read(UC_PPC_REG_PC)==END
assert cpu.reg_read(UC_PPC_REG_0+3)==0
print("PASS Wi-Fi pending, success, failure, stop and 256 tip choices")
