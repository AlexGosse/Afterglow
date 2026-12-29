"""Compare the Games shelf against update 30 on a host CPU, without a Wii SDK.

python local-testing/bench-menu.py --cc zig
Only trusted source trees should be benchmarked. No user library, Dolphin,
network, or SD card is used. Graphics calls are stubbed, and idle cover checks
must not read files. Times measure CPU work, not FPS or game launch time.
"""
import argparse
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PATCH = 'nintendont/start-menu.patch'
BASE = '7ce0841e90e3832734bc3bd3e4acfd938f4ce152'


def extract(ref):
    raw = ((ROOT / PATCH).read_bytes() if ref == 'worktree'
           else subprocess.check_output(['git', 'show', f'{ref}:{PATCH}'], cwd=ROOT))
    body = raw.decode().split('+++ b/loader/source/shelf.c\n')[1].split('diff --git')[0]
    source = '\n'.join(line[1:] for line in body.splitlines() if line.startswith('+'))

    def block(start, end):
        pos = source.index(start)
        return source[pos:source.index(end, pos)]

    return (STUBS + block('#define SHELF\t', '/* -----') +
            block('/* ------------------------------------------------------------ the main thread: the covers',
                  'void Shelf_OneCover') +
            block('static bool inPanel', 'static void moveSystem') +
            DRAW + block('static void draw(const PageInput', 'int Shelf_Own') + RUN)


STUBS = r"""
#include <math.h>
#include <stdio.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
typedef unsigned char u8;
typedef uint32_t u32;
typedef struct { float dt; bool remote; } PageInput;
#define Big_RoomTaken() false
#define COVER_SIZE 32
#define memalign(a,n) (abort(), (void*)0)
#define Big_Loose(n) (abort(), (void*)0)
#define Draw_ReadCover(...) (abort(),false)
#define Draw_Wait() abort()
#define Draw_Clip(...) ((void)0)
#define Draw_Tile(...) ((void)0)
#define Draw_Box(...) ((void)0)
#define Draw_Nine(...) ((void)0)
#define Draw_Fit(font,s,w) (s)
#define Draw_Width(font,s) ((float)strlen(s)*10)
#define Draw_Text(font,s,x,y,...) label(s,x,y)
#define Covers_State(...) 0
enum { COVERS_CONNECT=1, COVERS_LOAD };
static inline float Draw_Ease(float dt, float speed){
    return dt * speed / (1 + dt * speed);
}
"""

DRAW = r"""
static volatile unsigned sink;
static bool verify;
static uint64_t digest = 1;
static void mix(unsigned x){ digest = digest * 1099511628211ULL ^ x; }
__attribute__((noinline))
static void drawCover(const Item *t,float x,float y,float w,float h,bool on){
    sink += (unsigned)(t-items);
    if(verify){
        mix(t-items); mix(on);
        mix((int)roundf(x*10)); mix((int)roundf(y*10));
        mix((int)roundf(w*10)); mix((int)roundf(h*10));
    }
}
__attribute__((noinline))
static void label(const char *s,float x,float y){
    sink += (unsigned char)*s;
    if(verify){
        for(;*s;s++) mix((unsigned char)*s);
        mix((int)roundf(x*10)); mix((int)roundf(y*10));
    }
}
"""

RUN = r"""
static const PageInput input = {1.f/60.f, false};
static Item library[GAMES_MAX];
static void setup(int n, int compact, int systems){
    memset(library,0,sizeof library);
    count=n; items=library; small=compact; state=VALID; sel=0;
    for(int i=0;i<count;i++){
        items[i].state=NO_PICTURE;
        items[i].sys=i*systems/count;
        items[i].line="SYS\tGAME\tID\tFILE\tCOVER";
    }
    layout();
}
static void verify_cases(void){
    int sizes[]={1,6,9,40,200,1500};
    verify=true;
    for(unsigned k=0;k<sizeof sizes/sizeof sizes[0];k++)
    for(int systems=1;systems<=SYSTEMS;systems+=SYSTEMS-1)
    for(int compact=0;compact<2;compact++){
        setup(sizes[k],compact,systems);
        for(int i=0;i<count;i++){
            for(int d=-1;d<=1;d+=2){sel=i;moveRow(d);mix(sel);}
        }
        for(int i=0;i<=100;i++){
            sel=(count-1)*i/100;
            scroll=limit((contentH-VIEW)*i/100.f);
            // Compare independent frames, excluding selection animation history.
            for(int j=0;j<count;j++)items[j].pop=0;
            draw(&input);
            if(Shelf_Covers() || Shelf_Covers())abort();
        }
    }
    printf("digest %llx\n",(unsigned long long)digest);
    verify=false;
}
#ifdef _WIN32
__declspec(dllimport) int __stdcall QueryPerformanceFrequency(long long*);
__declspec(dllimport) int __stdcall QueryPerformanceCounter(long long*);
static double timer(void){
    long long t,f; QueryPerformanceFrequency(&f); QueryPerformanceCounter(&t);
    return (double)t/f;
}
#else
static double timer(void){
    struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);
    return t.tv_sec+t.tv_nsec/1e9;
}
#endif
static void run(int test, int loops){
    for(int j=0;j<loops;j++){
        if(test==0){sel=j%count;moveRow((j&1)?1:-1);}
        if(test==1){draw(&input);}
        if(test==2){if(Shelf_Covers())abort();}
        if(test==3){sel=j%count;aim();scroll=scrollTo;draw(&input);}
    }
}
int main(void){
    verify_cases();
    for(int size=100;size<=1500;size+=1400)
    for(int compact=0;compact<2;compact++)
    for(int test=0;test<4;test++){
        if(test==2 && compact) continue;
        setup(size,compact,SYSTEMS); sel=count/2; aim(); scroll=scrollTo;
        const char *names[]={"row","draw","idle","scroll"};
        int loops=128;
        for(;;){
            double begin=timer();run(test,loops);
            double elapsed=timer()-begin;
            if(elapsed>=0.012 || loops>=16777216){
                printf("%d %s %s %.4f\n",count,compact?"small":"large",names[test],1e9*elapsed/loops);
                break;
            }
            loops*=2;
        }
    }
    return 0;
}
"""


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cc', default=shutil.which('cc') or shutil.which('clang') or 'zig')
    p.add_argument('--baseline', default=BASE)
    p.add_argument('--candidate', default='worktree')
    p.add_argument('--runs', type=int, default=7)
    args = p.parse_args()
    if args.runs < 1:
        p.error('Choose at least one run')
    cc = [args.cc] + (['cc'] if Path(args.cc).stem.lower() == 'zig' else [])
    results = [{}, {}]
    checks = set()
    with tempfile.TemporaryDirectory(prefix='afterglow-menu-') as folder:
        bins = []
        for i, ref in enumerate((args.baseline, args.candidate)):
            path = Path(folder) / f'test{i}.c'
            path.write_text(extract(ref), encoding='utf8')
            exe = path.with_suffix('.exe' if os.name == 'nt' else '.out')
            subprocess.run([*cc, '-std=gnu11', '-O2', str(path), '-o', str(exe), '-lm'], check=True)
            bins.append(exe)
        for rep in range(args.runs):
            for i in ((0, 1) if rep % 2 == 0 else (1, 0)):
                lines = subprocess.check_output([str(bins[i])], text=True).splitlines()
                checks.add(lines[0])
                if len(checks) != 1:
                    raise SystemExit(f'Mismatched row selections or draw calls: {checks}')
                for line in lines[1:]:
                    key, value = line.rsplit(' ', 1)
                    results[i].setdefault(key, []).append(float(value))
    print(f'PASS {checks.pop()} (1/6/9/40/200/1500 items, both layouts, one/multiple systems)')
    print(f'Host CPU median, {args.runs} runs. No GPU, SD, emulator or launch time.')
    print('draw = stationary, scroll = next item every frame (may trigger denormals on x86).')
    print('Items/layout/test     before ns   after ns    change')
    for key in results[0]:
        a, b = (statistics.median(r[key]) for r in results)
        print(f'{key:20s} {a:10.1f} {b:10.1f} {100*(b/a-1):8.2f}%')


if __name__ == '__main__':
    main()
