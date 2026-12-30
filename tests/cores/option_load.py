"""Compare SD settings discovery, size checks and missing-file handling."""
from pathlib import Path
import tempfile

from gameopts import build
from quick_input import ROOT, SRC, compile_test, run
from check import DST


def harness(tmp):
    patch = "\n".join(line[1:] for line in (ROOT / "nintendont/start-menu.patch").read_text().splitlines())
    file = patch.index("++ b/loader/source/gameopts.c")
    limits = patch[patch.index("#define MAIN_FILE", file):patch.index("extern FATFS", file)]
    first = patch.index("#ifdef AG_OPTION_PPC\n_Static_assert(FILE_MAX",file)
    read = patch[first:patch.index("#ifdef AG_OPTION_PPC",first+1)]
    c = "char *strcpy(char *,const char *);\n" + build(tmp,access=True).replace("static void strcpy(", "static void localcopy(")
    c += limits + """
#define DEV_SD 0
typedef unsigned char u8;
static char *devices[1];
void setup(u8 *,u8 *);
u8 *Page_ReadFile(const char *,u32 *);
int Page_FileExists(const char *);
void *calloc(u32,u32);
void free(void *);
#ifndef AFTERGLOW_PORTABLE
static u8 *in,*logbuf;
static u8 empty;
void setup(u8 *s,u8 *out) {
    in=s; logbuf=out;
    for(int i=0;i<8;i++) out[i]=0;
}
u8 *Page_ReadFile(const char *path,u32 *n) {
    int i=logbuf[0]++;
    u8 *s=in+8;
    if(i) s+=((u32)in[4]<<8)+in[5]+1;
    if(in[i]==1) return NULL;
    *n=in[i]==2 ? FILE_MAX+1 : ((u32)in[4+i*2]<<8)+in[5+i*2];
    return s;
}
int Page_FileExists(const char *path) {logbuf[1]++; return (signed char)in[2];}
void *calloc(u32 a,u32 b) {logbuf[2]++;return in[3]&1 ? NULL : &empty;}
void free(void *s) {logbuf[3]++;}
void *memchr(const void *p,int v,u32 n) {
    const u8 *s=p;
    while(n--) {if (*s==v) return (void*)s; s++;}
    return NULL;
}
void *memcpy(void *d,const void *p,u32 n) {
    for(u32 i=0;i<n;i++) ((u8*)d)[i]=((const u8*)p)[i];
    return d;
}
char *strcpy(char *d,const char *s) {localcopy(d,s);return d;}
#else
static void snprintf(char *d,u32 size,const char *fmt,int n,const char *s) {
    while(n--) *d++=*s++;
    localcopy(d,"/" GAMES_FILE);
}
#endif
""" + read + """
void entry(u8 *s,u8 *out) {
    setup(s,out);
    devices[0]=(s[3]&2) ? NULL : (char*)s;
    state=NOT_READ; text[0]=text[1]=NULL;
    for(int i=0;i<128;i++) gamesPath[i]=0;
    readFiles();
    readFiles();
    out[4]=state;out[5]=text[0]!=NULL;out[6]=text[1]!=NULL;
    for(int i=0;i<128;i++) out[8+i]=gamesPath[i];
}
"""
    return compile_test(tmp,c,("ini_scan.S","option_access.S","option_load.S"))


def main():
    with tempfile.TemporaryDirectory() as folder:
        state=harness(Path(folder))
        def compare(main=b"",game=b"",a=0,b=0,exists=0,flags=0):
            data=bytes((a,b,exists,flags))+len(main).to_bytes(2,"big")+len(game).to_bytes(2,"big")
            data+=main+b"\0"+game+b"\0"
            def call(name):
                return run(state,name,(SRC,DST),data,136,DST)[0]
            ref,asm=call("portable"),call("native")
            assert ref==asm,(data[:120],ref,asm)
            return asm
        assert compare()[4]==1
        assert compare(flags=2)[4]==0
        assert compare(a=2)[3:5]==bytes([1,2])
        assert compare(b=1,exists=255)[4]==2
        assert compare(b=1,flags=1)[4]==2
        assert compare(b=1)[4]==1
        assert compare(main=b"one\0two")[4]==2
        for n in (0,1,95,96,97):
            path=b"SD:/"+b"x"*n
            result=compare(b"[GENERAL]\r\ndir_settings="+path+b"\r\n")
            assert result[4]==(1 if n<=96 else 2)
        for main in (b"",b"broken",b"[general]\ndir_settings=sd:/games",b"[GENERAL]\ndir_settings=usb:/",
                     b"[GENERAL]\ndir_settings=",b"[GENERAL]\ndir_settings=sd:/a\ndir_settings=SD:/b\n"):
            for game in (b"",b"[GZLE01]\nx=1",b"x\0y"):
                for exists in (0,1,255):
                    for b in (0,1,2):
                        compare(main,game,b=b,exists=exists)
        print("PASS 174 SD option loads, retries, path boundaries and file errors")


if __name__=="__main__":
    main()
