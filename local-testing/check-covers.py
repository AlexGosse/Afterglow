"""Run offline cover worker checks with Python 3 and Zig, GCC or Clang."""
from pathlib import Path
import argparse
import os
import shutil
import subprocess
import tempfile

patch = Path(__file__).resolve().parents[1] / 'nintendont/start-menu.patch'
s=patch.read_text(encoding='utf8').split('+++ b/loader/source/covers.c\n')[1].split('diff --git')[0]
s='\n'.join(x[1:] for x in s.splitlines() if x.startswith('+'))
def section(a,b): return s[s.index(a):s.index(b,s.index(a))]
code=r'''
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#undef NDEBUG
#include <assert.h>
#define NAME_KEY 96
#define GH_PLACE "AlexGosse/Afterglow"
#define memalign(a,n) malloc(n)
#define usleep(n) do {} while(0)
typedef unsigned char u8;
typedef unsigned u32;
typedef int CoverPic;
enum { WEB_OK=1, WEB_STOPPED=0, WEB_NO_HOST=-1, WEB_LOST=-2, WEB_MISSING=-3, WEB_REFUSED=-4, WEB_SINK=-5 };
int up_https_code, mode, calls, answer;
int Name_Key(char *s,bool shortname,char *out){strcpy(out,s);return 1;}
int Name_Distance(char *a,char *b){return 0;}
int CoverPic_Make(u8 *d,u32 n,bool box,int (*over)(void),CoverPic *p){return mode!=2 && n==3 && !memcmp(d,"png",3);}
void CoverPic_Free(CoverPic *p){}
int up_https_get(const char *host,const char *path,int (*sink)(void*,const void*,int,unsigned),void *c,int (*over)(void)){
 calls++;
 if(mode==1 && calls==1)return WEB_NO_HOST;
 if(mode==3)return WEB_MISSING;
 if(mode==4){
  if(calls==1){const char *s="#from old\nU\tTest\tbad.png\npartial";sink(c,s,strlen(s),0);return WEB_LOST;}
  if(calls==2){assert(!strcmp(host,"api.github.com")&&!strcmp(path,"/repos/AlexGosse/Afterglow/contents/covers/nes.txt?ref=updates"));const char *s="#from NES\nU\tTest\tNew File.png\n";sink(c,s,strlen(s),0);return WEB_OK;}
  if(calls==3){sink(c,"x",1,3);return WEB_LOST;}
  assert(!strcmp(host,"api.github.com")&&!strcmp(path,"/repos/libretro-thumbnails/NES/contents/Named_Boxarts/New%20File.png?ref=master"));
 } else assert(!strcmp(path,"/wii/cover/US/RMCE01.png"));
 assert(sink(c,"png",3,3));return WEB_OK;
}
#define up_http_get up_https_get
''' + section('#ifndef TDB_HOST','static void handOver') + '''
static void handOver(int i,int what){answer=what;}
''' + section('static void *loading','/* ------------------------------------------------------------ the main thread')+'''
int main(void){
 Wish w={0};wish=&w;wishes=1;strcpy(w.id,"RMCE01");
 for(mode=0;mode<=4;mode++){
  answer=calls=0;
  if(mode==4){w.id[0]=0;w.list=SYS_NES;strcpy(w.key,"Test");}
  loading(NULL);
  assert(calls==((int[]){1,2,1,3,4})[mode]);
  assert(answer==((int[]){GOT,GOT,NOTHING,NOT_THERE,GOT})[mode]);
  assert(trouble==(mode==2));
 }
 puts("PASS: direct download, DNS retry, failed decode, regional misses, partial index and image fallback");
}
'''


# Test the shelf and cover path with simulated SD entries and two distinct Wii IDs.
def embedded(name):
    raw=patch.read_text(encoding='utf8').split('+++ b/loader/source/'+name+'.c\n')[1].split('diff --git')[0]
    return '\n'.join(x[1:] for x in raw.splitlines() if x.startswith('+'))

s=embedded('shelffix').replace('SYS_', 'SHELF_SYS_')
code+=r'''

#define THUMBS "sd:/wiiflow/thumbs"
#define BOXES "sd:/wiiflow/boxcovers"
#define FRONTS "sd:/wiiflow/covers"
enum { COVER_NO, COVER_THERE, COVER_NOT_THERE, COVER_BLOCKED };
static int image;
int Page_FileExists(const char *p){return (image && strstr(p, "boxcovers")) || (image==2 && strstr(p, "/covers/"));}
bool pluginFolder(const char *p,char *name,u32 n){return false;}
bool makeThumb(const char *path,bool box,const char *thumb){return !box;}
#define ATTRIBUTE_ALIGN(n)
#define COVER_SIZE 34944
#define FA_READ 1
#define FA_OPEN_EXISTING 0
#define FR_OK 0
typedef int FIL;
typedef unsigned UINT;
int f_open_char(FIL *f,const char *p,int flags){return image==3?0:1;}
int f_size(FIL *f){return 34976;}
int f_read(FIL *f,u32 *to,UINT n,UINT *got){*got=n;*to=0x54484d31;return 0;}
void f_close(FIL *f){}
''' + section('static const char *const order[]','static const char *const *had') + section('static void field(', 'static bool sameDrive') + section('static u32 coverHash','typedef struct { FIL file') + section('static bool usableThumb','static void romCovers') + section('int ShelfFix_Cover(', '/* ------------------------------------------------------------ a new game')
s=embedded('shelf')
code+=r'''
static int count=2, own=-1, settledAt=1;
enum { VALID, WANTED, NO_PICTURE };
static int state=VALID;
typedef struct Changed {struct Changed *next;char line[];} Changed;
static Changed *changedLines;
static struct {const char *line;int state;} items[2]={
 {"WII\tRMGE01\tSuper Mario Galaxy\t\t\tgame",NO_PICTURE},
 {"WII\tRZTE01\tWii Sports Resort\t\t\tgame",NO_PICTURE}};
''' + section('bool Shelf_SetPicture(', 'void Shelf_Save(') + r'''
static void shelfTest(void){
 char cover[400],thumb[64],what[300],id[8];
 #define coverFor(line) ShelfFix_Cover(line,cover,sizeof cover,thumb,sizeof thumb,what,sizeof what,id)
 assert(coverFor(items[0].line)==COVER_NOT_THERE && !strcmp(id,"RMGE01"));
 assert(Shelf_SetPicture(what,thumb) && items[0].state==WANTED && items[1].state==NO_PICTURE && settledAt==-1);
 assert(coverFor(items[1].line)==COVER_NOT_THERE && !strcmp(id,"RZTE01"));
 image=1;assert(coverFor(items[0].line)==COVER_NOT_THERE);
 image=2;assert(coverFor(items[0].line)==COVER_THERE);
 image=3;assert(coverFor(items[0].line)==COVER_NO);
 free(changedLines);
 puts("PASS: distinct pathless Wii IDs, damaged box, front fallback and existing thumbnails");
}
'''
code='static void shelfTest(void);\n'+code.replace('int main(void){','int main(void){ shelfTest();')

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--cc', help='Path to zig, gcc or clang')
args = parser.parse_args()
cc = args.cc or shutil.which('cc') or shutil.which('clang') or shutil.which('gcc') or shutil.which('zig')
if not cc:
    parser.error('Pass --cc with the full path to a compiler')
compiler = [cc, 'cc'] if Path(cc).stem.lower() == 'zig' else [cc]
with tempfile.TemporaryDirectory(prefix='afterglow-covers-') as folder:
    test = Path(folder) / 'test.c'
    binary = Path(folder) / ('test.exe' if os.name == 'nt' else 'test')
    test.write_text(code, encoding='utf8')
    subprocess.run([*compiler, '-std=c11', '-O1', '-o', binary, test], check=True)
    subprocess.run([binary], check=True)
