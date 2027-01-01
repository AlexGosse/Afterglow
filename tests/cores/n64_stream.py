"""Run an N64 game's pieces through the real menu code and cartridge on PPC.

The menu reads ahead between and during the engine's requests. Each byte that
the engine sees is checked, and how often the drive was asked for a piece.
"""
from pathlib import Path
import subprocess
import tempfile

from n64 import CORE, ROOT, STOP, ZIG, Cartridge

ROOM = 0x90a00000
PAGE = 65536


def build(tmp):
    patch = (ROOT/"nintendont/start-menu.patch").read_text().split("+++ b/loader/source/play.c\n")[1]
    code = "\n".join(line[1:] for line in patch.split("diff --git")[0].splitlines())
    menu = code[code.index("static FIL romFile;"):code.index("#ifdef AG_ROM_PPC\n/* A GBA game's engine")]
    defines = "\n".join(x for x in (ROOT/"nintendont/cores/include/core.h").read_text().splitlines()
                        if x.startswith("#define CORE_N64_"))
    (tmp/"stream.c").write_text(defines + r"""
typedef unsigned u32,UINT,size_t;
typedef unsigned char u8;
typedef _Bool bool;
#define false 0
#define true 1
#define NULL ((void*)0)
#define AG_ROM_PPC
#define ENGINE_ROOM ((u8*)0x90a00000)
#define LWP_SEM_NULL 0
typedef struct { u32 pos; } FIL;
typedef int sem_t;
enum { FR_OK };
static int mainThread=1, self=2;
#define LWP_GetSelf() self
static u32 seed, size, failing, reads, closes, magic;
int rom_length;
static u32 rnd(void){ seed=seed*1664525+1013904223; return seed>>12; }
static u32 pattern(u32 at){ return at ? (at*2654435761u)^(at>>7) : magic; }
static void post(void){}
#define LWP_SemPost(s) post()
static void mainRuns(void);
static void LWP_SemWait(int s);
#define f_tell(f) ((f)->pos)
static int f_lseek(FIL *f,u32 at){ f->pos=at; return 0; }
static int f_close(FIL *f){ closes++; return 0; }
static int f_read(FIL *f,void *to,u32 n,UINT *got){
    u32 *w=to, at=f->pos;
    if(self!=mainThread || (at&3) || at+n>size || (u8*)to+n>ENGINE_ROOM+CORE_N64_KEEP) __builtin_trap();
    reads++;
    *got=0;
    if(failing && at==failing){ for(u32 i=0;i<n/8;i++) w[i]=0xBADBAD00; return 1; }
    for(u32 i=0;i<(n+3)/4;i++) w[i]=pattern(at+i*4);
    f->pos+=n; *got=n;
    return 0;
}
void *memset(void *p,int c,size_t n){ for(u8 *q=p;n--;) *q++=c; return p; }
void *memcpy(void *p,const void *o,size_t n){ u8 *q=p; const u8 *r=o; while(n--) *q++=*r++; return p; }
""" + menu + r"""
static void mainRuns(void){
    self=1;
    answer();
    for(u32 n=rnd()%3; n-- && romOpen;) nextPieces();
    self=2;
}
static void LWP_SemWait(int s){ while(ask.wanted) mainRuns(); }
int ag_cart_init(u8*,u32);
void ROMCache_read(u8*,u32,u32);
void *ROMCache_pointer(u32);
static u32 word(u32 at,u32 order){
    u32 w=pattern(at);
    return order==0 ? w : order==2 ? __builtin_bswap32(w) : (w&0xFF00FF)<<8|(w>>8&0xFF00FF);
}
static const u32 heads[]={0x80371240,0x37804012,0x40123780};
/* returns the operation that went wrong + 1. out: reads, closes */
u32 play(u32 s,u32 bytes,u32 order,u32 bad,u32 ahead,u32 ops,u32 *out){
    seed=s; size=rom_length=bytes; failing=bad; magic=heads[order]; reads=closes=0;
    romFile.pos=0; romOpen=true; self=1;
    if(!readRom(0,ENGINE_ROOM,CORE_N64_PRELOAD)) return 90001;
    startPieces(size,CORE_N64_PRELOAD);
    if(!ag_cart_init(ENGINE_ROOM,size)) return 90002;
    self=2;
    for(u32 i=0;i<ops;i++){
        static u32 got[8];
        u32 piece=rnd()%((size+0xFFFF)>>16);
        u32 at=(piece<<16)+(rnd()%3 ? (rnd()&0xFFFC) : 0xFFF0), n=32;
        if(at>=size) at=(size-4)&~3;
        if(n>size-at) n=(size-at)&~3;
        if(rnd()%8<ahead) mainRuns();
        if(rnd()&1){ n=4; got[0]=*(u32*)ROMCache_pointer(at); }
        else ROMCache_read((u8*)got,at,n);
        for(u32 k=0;k<n/4;k++){
            u32 want=word(at+k*4,order);
            if(bad && at+k*4-bad<0x10000) want=0;
            if(got[k]!=want) return i+1;
        }
    }
    for(u32 i=0;i<300 && ahead;i++) mainRuns();
    out[0]=reads; out[1]=closes; out[2]=romOpen; out[3]=size;
    return 0;
}
""")
    paths = (tmp/"stream.c", CORE/"cartridge.S", CORE/"rom_order.S")
    for i, path in enumerate(paths):
        subprocess.run([ZIG, "cc", "-target", "powerpc-freestanding-eabi", "-ffreestanding",
                        "-fno-builtin", "-O2", "-w", "-c", path, "-o", f"{i}.o"], cwd=tmp, check=True)
    subprocess.run([ZIG, "ld.lld", "-m", "elf32ppc", "-Ttext=0x100000", "-e", "play",
                    "0.o", "1.o", "2.o", "-o", "test.elf"], cwd=tmp, check=True)


class Player(Cartridge):
    limits = {}

    def __init__(self, tmp):
        super().__init__(tmp, False, b"")
        self.symbols = ("play",)
        self.cpu.mem_map(ROOM, 256*PAGE)

    def service(self, *args):
        pass


def main():
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        build(tmp)
        player = Player(tmp)
        out = 0x300020
        runs = 0

        def play(size, order=0, bad=0, ahead=4, ops=120, seed=1):
            nonlocal runs
            wrong = player.call(0, seed, size, order, bad, ahead, ops, out)
            assert not wrong, (size, order, bad, ahead, seed, wrong)
            runs += 1
            return [int.from_bytes(player.cpu.mem_read(out+4*i, 4), "big") for i in range(3)]

        for seed, size in enumerate((18*PAGE, 17*PAGE+4, 40*PAGE+516, 64*PAGE)):
            pieces = (size+PAGE-1)//PAGE - 17
            for order in range(3):
                for ahead in (1, 8):
                    # Every piece comes from the drive once, then the file is closed.
                    reads, closes, still = play(size, order, 0, ahead, 120, seed*7+order)
                    assert (reads, closes, still) == (pieces+1, 1, 0), (size, reads, closes, still)
        # Without reading ahead nothing is read twice either.
        assert play(40*PAGE, ahead=0, ops=300)[0] <= 24
        # A piece that can't be read is empty, the others are right, and the file stays open.
        assert play(40*PAGE, bad=30*PAGE)[1:] == [0, 1]
        # More pieces than places: read ahead and eviction at the same time.
        for seed in (3, 4):
            assert play(280*PAGE+12, seed%3, 0, 2, 450, seed)[1:] == [0, 1]
        print("PASS", runs, "streamed games")


if __name__ == "__main__":
    main()
