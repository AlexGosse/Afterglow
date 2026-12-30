"""Native CPU microbenchmarks using synthetic bytes, not ROMs or Wii launch times.
Run from the repository with Python 3 and a C compiler (or --cc path/to/zig).
"""
from pathlib import Path
import argparse
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BASE = '7ce0841e90e3832734bc3bd3e4acfd938f4ce152'

def source(path, before=False):
    rel = 'nintendont/cores/' + path
    if before:
        return subprocess.check_output(['git', 'show', BASE + ':' + rel], cwd=ROOT).decode()
    return (ROOT / rel).read_text(encoding='utf-8')

def between(src, start, end):
    a = src.index(start)
    return src[a:src.index(end, a)]

def scan(before):
    body = between(source('gba/gba.cpp', before), 'static void lookAtRom', 'static bool mirrored')
    return body.replace('lookAtRom', 'oldScan' if before else 'newScan')

n64 = source('n64/n64.c')
code = r"""
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#undef NDEBUG
#include <assert.h>
#include <time.h>
typedef uint8_t u8, uint8;
typedef uint32_t u32;
typedef int16_t s16;
#define ATTRIBUTE_ALIGN(n) __attribute__((aligned(n)))
#define MiB (1024*1024)
static int rom_length, romSize, reads;
static u8 *file, *expected;
static bool Core_Read(u32 at, void *to, u32 size) {
    assert(at + size <= rom_length);
    memcpy(to, file + at, size);
    reads++;
    return true;
}
""" + between(source('include/core.h'), '#define CORE_N64_KEEP', '/* Big pieces') + between(n64, '#define PIECE', 'static bool has(') + """
static void initialize(u32 size) {
""" + between(n64, 'int i;\n	const u32 first =', '#endif\n	memcpy(&ROM_HEADER').replace('(void)name;', '').replace('return false;', 'abort();').replace('rom = file;', '') + """
}
enum { NOTHING, EEPROM, SMALL, BIG };
int marker;
// Compare marker detection alone. The unchanged CRC pass is excluded.
#define crc32(a,b,c) 0
""" + scan(True) + scan(False) + r"""
typedef struct { u8 *src; size_t left; } FCEUFILE;
static __attribute__((noinline)) size_t FCEU_fread(u8 *dst, size_t unit, size_t size, FCEUFILE *f){
    assert(unit == 1);
    if (size > f->left) size = f->left;
    memcpy(dst, f->src, size);
    return size;
}
""" + between(source('nes/fceultra/ines.cpp'), 'static void readBank', 'int iNESLoad') + r"""
static void cacheTest(void) {
    const u32 length=32*MiB+128;
    static const u32 signatures[]={0x80371240,0x37804012,0x40123780};
    for (int mode=0; mode<3; mode++) {
        memcpy(file,&signatures[mode],4);
        for (u32 i=0;i<length;i++) expected[i]=file[i^((int[]){0,1,3})[mode]];
        memcpy(rom,file,CORE_N64_KEEP);
        initialize(CORE_N64_KEEP);
        assert(whole && !memcmp(rom,expected,CORE_N64_KEEP));
        memset(rom,0x55,CORE_N64_KEEP);
        memcpy(rom,file,CORE_N64_PRELOAD);
        reads=0;
        initialize(length);
        assert(!whole && !memcmp(rom,expected,CORE_N64_PRELOAD));
        u8 buf[PIECE+64];
        for (u32 i=0;i<length;i+=PIECE) {
            u32 n=length-i<PIECE ? length-i : PIECE;
            assert(!memcmp(ROMCache_pointer(i),expected+i,n));
            if(i+PIECE == CORE_N64_PRELOAD) assert(!reads);
            if(i+PIECE == CORE_N64_KEEP) assert(placeOf[0]==0);
        }
        assert(reads==(length+PIECE-1-CORE_N64_PRELOAD)/PIECE);
        for (u32 i=0;i<2048;i++) {
            u32 at=(i*2654435761u)%(length-sizeof(buf));
            ROMCache_read(buf,at,sizeof(buf));
            assert(!memcmp(buf,expected+at,sizeof(buf)));
        }
        memset(buf,0xaa,sizeof(buf));
        ROMCache_read(buf,length-77,100);
        assert(!memcmp(buf,expected+length-77,77) && buf[77]==0xaa);
    }
}
static void testFormats(void){
    u32 crc;
    const char *markers[]={"EEPROM_V","SRAM_V","SRAM_F_V","FLASH_V","FLASH512_V","FLASH1M_V"};
    romSize=256;
    for(int m=0;m<6;m++) for(int n=0;n<246;n++){
        memset(rom,0,romSize);
        memcpy(rom+n,markers[m],strlen(markers[m]));
        oldScan(&crc);
        int ref=marker;
        newScan(&crc);
        assert(marker==ref);
    }
    for(int n=0;n<=256;n++){
        FCEUFILE fp={file,n};
        memset(rom,0,256);
        readBank(&fp,rom,192,256);
        for(int i=0;i<256;i++) assert(rom[i]==(i<n && i<192 ? file[i] : 255));
    }
}
static volatile unsigned result;
static __attribute__((noinline)) void fill(u8 *buf, int value, size_t bytes){
    memset(buf, value, bytes);
    __asm__ volatile("" ::: "memory");
}
static __attribute__((noinline)) void run(int what, int old){
    u32 crc;
    FCEUFILE fp={file,512*1024};
    switch(what){
    case 0:
        memcpy(rom,file,old ? CORE_N64_KEEP : CORE_N64_PRELOAD);
        break;
    case 1:
        if (old) oldScan(&crc); else newScan(&crc);
        result+=marker;
        break;
    case 2:
        if(old) fill(rom,0,0x150000);
        fill(rom,0,0x150000);
        break;
    case 3:
        fill(rom,0,fp.left);
        if(old){fill(rom,255,fp.left); FCEU_fread(rom,1,fp.left,&fp);}
        else readBank(&fp,rom,fp.left,fp.left);
        break;
    case 4:
        fill(rom,255,old?0x20000:8192);
        break;
    }
    __asm__ volatile("" ::: "memory");
    result+=rom[0];
}
static int cmp(const void *a,const void *b){
    double x=*(const double*)a,y=*(const double*)b;
    return (x>y)-(x<y);
}
int main(void){
    file=malloc(33*MiB); expected=malloc(33*MiB); rom=malloc(16*MiB);
    assert(file && expected && rom);
    u32 seed=12345;
    for (u32 i=0;i<33*MiB;i++) {seed=1664525*seed+1013904223; file[i]=seed>>24;}
    cacheTest(); testFormats();
    puts("PASS: N64 byte orders, partial end, cache fills/evictions/crossings, GBA markers, NES short/rounded banks");
    const int repeats[]={24,8,512,512,8192};
    const char *names[]={"N64 preload copy","GBA 16 MiB marker scan","GBA JIT table clears","NES 512 KiB bank","SNES 8 KiB SRAM fill"};
    for(int test=0;test<5;test++){
        double times[2][7];
        romSize=16*MiB;
        memcpy(rom,file,romSize);
        for(int round=-1;round<7;round++) for(int j=0;j<2;j++){
            int old=(round+j)&1;
            clock_t start=clock();
            for(int it=0;it<repeats[test];it++) run(test,old);
            if(round>=0) times[old][round]=(clock()-start)*1e6/CLOCKS_PER_SEC/repeats[test];
        }
        for(int j=0;j<2;j++)qsort(times[j],7,sizeof(double),cmp);
        printf("%-26s %9.3f -> %9.3f us\n",names[test],times[1][3],times[0][3]);
    }
}
"""
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--cc', help='C compiler or Zig executable')
args=parser.parse_args()
cc=args.cc or shutil.which('cc') or shutil.which('clang') or shutil.which('gcc') or shutil.which('zig')
if not cc:
    parser.error('Set --cc to your compiler path')
with tempfile.TemporaryDirectory() as temp:
    test=Path(temp)/'check.c'
    binary=Path(temp)/'check.exe'
    test.write_text(code, encoding='utf-8')
    compiler=[cc,'cc'] if Path(cc).stem.lower()=='zig' else [cc]
    subprocess.run([*compiler,'-O3','-std=c11','-o',binary,test],check=True)
    subprocess.run([binary],check=True)
