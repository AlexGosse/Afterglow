"""Time launch preparation on a host using synthetic files, not complete Wii boot times."""
from pathlib import Path
import argparse
import shutil
import subprocess
import tempfile
import os

root = Path(__file__).resolve().parents[1]
patch = 'nintendont/start-menu.patch'
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--cc', help='Path to zig, gcc or clang')
parser.add_argument('--base', default='7ce0841e90e3832734bc3bd3e4acfd938f4ce152')
args = parser.parse_args()
cc = args.cc or shutil.which('cc') or shutil.which('clang') or shutil.which('gcc') or shutil.which('zig')
if not cc:
    parser.error('Pass --cc with the full path to a compiler')
compiler = [cc, 'cc'] if Path(cc).stem.lower() == 'zig' else [cc]

# Extract the actual DOL loading / menu selection code. Keep the console-specific
# I/O, cache ops, title lookup and GC metadata probe out of the measurements.
def source(raw):
    def part(name, start, end):
        body = raw.split('+++ b/loader/source/'+name+'.c\n')[1].split('diff --git')[0]
        c = '\n'.join(line[1:] for line in body.splitlines() if line.startswith('+'))
        return c[c.index(start):c.index(end, c.index(start))]
    code = r"""
#ifdef NDEBUG
#undef NDEBUG
#endif
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <time.h>
#ifdef _WIN32
#define strcasecmp _stricmp
#else
#include <strings.h>
#endif
typedef uint32_t u32, UINT;
typedef unsigned char u8;
typedef FILE *FIL;
#define FR_OK 0
#define FA_OPEN_EXISTING 0
#define FA_READ 0
#define DOL_MAX 0x1000000
#define SECOND_MAX 0x600000
static u8 DOL_ADDR[DOL_MAX], SECOND_ADDR[SECOND_MAX];
static u32 loaded, bytes, reads, probes;
void Launch_AheadDrop(void);
static int f_open_char(FIL *f,const char *path,int unused) {
    return (*f=fopen(path,"rb")) == NULL;
}
static u32 f_size(FIL *f) {
    fseek(*f,0,SEEK_END);long n=ftell(*f);rewind(*f);return n;
}
static int f_read(FIL *f,u8 *dst,u32 n,UINT *got) {
    *got=fread(dst,1,n,*f);bytes+=*got;reads++;return ferror(*f);
}
#define f_close(f) fclose(*(f))
#define DCFlushRange(p,n) ((void)0)
#define GAMES_APP "wii.dol"
#define GC_CFG_SIZE 544
#define ATTRIBUTE_ALIGN(n)
#define NOTHING 0
typedef struct {char sys[8],program[128],args[64],path[64],title[32];} Favorite;
static Favorite fav,next;
static int listed, picked;
static bool meleeReady;
static const char *status;
static void Read_Clear(void){}
static bool Read_StartGameCube(const char *path){probes++;return true;}
static bool Favorite_Parse(char *line, Favorite *f){*f=next;return true;}
#define Shelf_Line(i) "line"
#define Quick_IsFavorite(a,b) false
#define Favorite_IsMelee(f) false
#define Favorite_GameCubeConfig(f,b,c) true
#define OldStart_Apply(f) ((void)0)
#define isMissing() false
#define isProgram() false
#define Play_Knows(s) false
#define Page_FileExists(s) 0
#define findMelee() false
"""
    code += part('launch','static bool dolFits','bool Launch_CameBack')
    prep = part('quickmenu','static bool melee = false, gamecube', '/* Another game for the home screen')
    if 'static bool gamesListChanged' not in prep:
        code += 'static bool programChanged;\n'
    code += prep + part('quickmenu','static bool useListed(void)', '/* What was picked with OLD_WAY')
    return code + r"""
static double millis(void) {
    struct timespec ts;
    timespec_get(&ts, TIME_UTC);
    return ts.tv_sec*1000.0 + ts.tv_nsec/1000000.;
}
static void fixture(const char *path,u32 length,int tag) {
    u32 head[64]={0};
    head[56]=0x80004000;head[0]=256;head[18]=head[56];head[36]=length-256;
    memset(DOL_ADDR,tag,length);memcpy(DOL_ADDR,head,256);
    FILE *f=fopen(path,"wb");assert(f);assert(fwrite(DOL_ADDR,1,length,f)==length);fclose(f);
}
static int by_time(const void *a,const void *b) {
    const double x=*(const double *)a,y=*(const double *)b;
    return (x>y)-(x<y);
}
static void run(const char *sys,const char *path,int tag,int mode,const char *label) {
    enum { N=51 };
    memset(&next,0,sizeof next);
    strcpy(next.sys,sys);strcpy(next.program,path);strcpy(next.title,"another game");
    double samples[N];
    for(int i=0;i<N+2;i++) {
        Launch_AheadDrop();
        programChanged=false; engines=true;picked=NOTHING;
        fav=next;strcpy(fav.title,"favorite");
        if(mode) prepare();
        if(mode==2) {
            programChanged=true;
            DOL_ADDR[500]=0;
        }
        if(mode==3) {
            program=false;
            Launch_AheadStart(path);
            assert(Launch_AheadStep());
            memset(DOL_ADDR,0,loaded);
        }
        bytes=reads=probes=0;
        double before=millis();
        if(mode) {
            picked=1; engines=false;assert(useListed());
        } else prepare();
        if(i>=2)samples[i-2]=millis()-before;
        if(mode==3) assert(DOL_ADDR[0x1ffff]==tag && DOL_ADDR[0x20000]==tag);
        assert(program && DOL_ADDR[500]==tag && DOL_ADDR[loaded-1]==tag);
        assert(strcmp(fav.title,mode?"another game":"favorite")==0);
        if(mode==2)assert(bytes==loaded);
        if(mode==3)assert(bytes+0x20000==loaded);
    }
    qsort(samples,N,sizeof(*samples),by_time);
    printf("%-25s %7.3f ms   %7u B   %2u reads   %u GC probes\n",label,samples[N/2],bytes,reads,probes);
}
int main(void) {
    puts("Median of 51 warm host filesystem trials. GC metadata opens stubbed.");
    fixture(GAMES_APP,5060576,1);fixture("gc.dol",2097152,2);
    run("WII",GAMES_APP,1,0,"Wii cold loader");
    run("WII",GAMES_APP,1,1,"Wii same loader");
    run("GC","gc.dol",2,1,"GC same loader");
    run("GC","gc.dol",2,2,"GC changed loader");
    run("WII",GAMES_APP,1,3,"Wii partial preload");
    Launch_AheadDrop();
    Launch_AheadStart(GAMES_APP);
    assert(Launch_AheadStep());
    secondSize+=1; /* simulate a short tail */
    assert(!Launch_AheadUse(GAMES_APP) && !secondOpen);
    assert(!Launch_Load("absent.dol"));
    return 0;
}
"""

with tempfile.TemporaryDirectory(prefix='afterglow-launch-') as folder:
    src = Path(folder) / 'test.c'
    exe = Path(folder) / ('test.exe' if os.name == 'nt' else 'test')
    for label, data in [('Base '+args.base, subprocess.check_output(['git','show',args.base+':'+patch],cwd=root)),
                        ('Working tree',(root/patch).read_bytes())]:
        print(label, flush=True)
        src.write_text(source(data.decode()), encoding='utf8')
        subprocess.run([*compiler,'-std=c11','-O1','-o',exe,src], check=True)
        subprocess.run([exe], check=True,cwd=folder)
