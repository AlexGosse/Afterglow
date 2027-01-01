"""Exercise the real emulator preload against a traced FatFs model."""
from pathlib import Path
import random
import struct
import tempfile

from quick_input import ROOT, SRC, compile_test, run
from check import DST


def build(tmp):
    patch = (ROOT/"nintendont/start-menu.patch").read_text().split("+++ b/loader/source/play.c\n")[1]
    code = "\n".join(line[1:] for line in patch.split("diff --git")[0].splitlines())
    a = code.index("#if defined(__powerpc__)",code.index("/* A patch or music beside"))
    probe = code[a:code.index("#ifdef DOLPHIN_TEST",a)]
    a = code.index("static bool readRom(")
    read = code[a:code.index("static void answer(",a)]
    a = code.index("static bool load(void)")
    load = code[a:code.index('TRACE("read %u',a)]
    defines = "\n".join(x for x in (ROOT/"nintendont/cores/include/core.h").read_text().splitlines()
                        if x.startswith("#define CORE_N64_"))
    body = defines + """
typedef unsigned int u32,UINT,size_t;
typedef unsigned char u8;
typedef _Bool bool;
#define false 0
#define true 1
#define NULL ((void *)0)
#define ENGINE_ROOM ((u8*)0x90a00000)
#define SYSTEMS 4
enum {FR_OK,FA_READ,FA_OPEN_EXISTING,AT_GAME};
typedef struct { u32 pos; } FIL;
struct Params {char path[256],sys[8]; u32 len,magic,patch,fail,shortRead,ahead;};
struct Trace {
    char name[256],path[4][256];
    u32 probes,opens,closes,ok,slash,stream,reads,watchdog,seeks,streamOK;
    u32 lengths[40],offsets[40];
    u32 misplaced;
};
static struct Params *in;
static struct Trace *out;
#define game (*in)
static char stem[256];
static u32 sysAt;
static bool romOpen;
static FIL romFile;
static struct {const char *sys;u32 keep,most;} systems[]={
    {"NES",0x2020000,0x2020000},{"SNES",0x2020000,0x2020000},
    {"GBA",0x2020000,0x2020000},{"N64",CORE_N64_KEEP,0x4000000}
};
static int strcmp(const char *a,const char *b){
    while(*a && *a==*b){a++;b++;}return *a-*b;
}
static int memcmp(const void *a,const void *b,int n){
    for(int i=0;i<n;i++)if(((u8*)a)[i]!=((u8*)b)[i])return 1;
    return 0;
}
static int strlen(const char *p){int n=0;while(*p++)++n;return n;}
static const char *strrchr(const char *p,int c){
    const char *q=NULL;for(;*p;p++)if(*p==c)q=p;return q;
}
static int format(char *b,int cap,const char *fmt,int n,const char *s,const char *name,const char *ext,...){
    int i=0;while(i<n){b[i]=s[i];++i;}
    if(name){while(*name)b[i++]=*name++;b[i++]='.';while(*ext)b[i++]=*ext++;}
    b[i]=0;return i;
}
#define snprintf(b,cap,fmt,n,s,...) format(b,cap,fmt,n,s,##__VA_ARGS__,NULL,NULL)
static int Page_FileExists(const char *p){
    char *q=out->path[out->probes++];
    while((*q++=*p++));
    return out->probes==in->patch ? 1 : (in->patch==9 ? -1 : 0);
}
static void at(int stage){out->watchdog++;}
static int f_open_char(FIL *f,const char *p,int mode){
    f->pos=0;out->opens++;return in->fail==99;
}
static int f_close(FIL *f){out->closes++;return 0;}
#define f_size(f) (in->len)
#define f_tell(f) ((f)->pos)
static int f_lseek(FIL *f,u32 offset){out->seeks++;f->pos=offset;return 0;}
static int f_read(FIL *f,void *to,u32 n,UINT *got){
    u32 i=out->reads++;
    out->lengths[i]=n;out->offsets[i]=(u32)to-(u32)ENGINE_ROOM;
    if(f->pos!=out->offsets[i])out->misplaced++;
    if(!f->pos)*(u32*)to=in->magic;
    *got=n-(in->shortRead==i+1);
    f->pos+=*got;
    return in->fail==i+1;
}
""" + probe + read + """
static bool lookStart(u32 size) { return false; }	/* rom_look.py */
static struct { char path[256]; bool bad; u32 size, have; } ahead;
static void Play_AheadDrop(void) { }
static bool lookChunk(FIL *file, void *out, u32 size) { return false; }
static void lookEnd(bool good) { }
""" + load + """
    out->slash=slash-game.path;
    return true;
}
void entry(struct Params *p,struct Trace *q){
    in=p;out=q;
    for(unsigned i=0;i<sizeof(*q);i++)((volatile u8*)q)[i]=0;
    romOpen=false;stem[0]=0;
    ahead.bad=false;ahead.size=p->len;ahead.have=p->ahead;
    for(unsigned i=0;i<256;i++)((volatile char*)ahead.path)[i]=p->path[i];
    if(p->ahead)*(u32*)ENGINE_ROOM=p->magic;
    out->ok=load();
    const u32 misplaced=out->misplaced;
    for(int i=0;(out->name[i]=stem[i]);i++);
    if(romOpen){
        if(out->ok){
            out->stream=romFile.pos;
            u32 a=romFile.pos;
            out->streamOK=readRom(a,ENGINE_ROOM,32) && readRom(a+32,ENGINE_ROOM,32)
                       && readRom(a-32,ENGINE_ROOM,32);
        }
        f_close(&romFile);
    }
    out->misplaced=misplaced;
}
"""
    state = compile_test(tmp,body,"rom_load.S")
    state[0].mem_map(0x90a00000,0x2020000)
    return state


def main():
    rng=random.Random(43)
    with tempfile.TemporaryDirectory() as tmp:
        state=build(Path(tmp))
        total=0
        def compare(path=b"sd:/roms/test.rev.1.z64",system=b"N64",size=0x4000000,
                    magic=0x80371240,patch=0,fail=0,short=0):
            nonlocal total
            data=struct.pack(">256s8s6I",path,system,size,magic,patch,fail,short,0)
            ref,_=run(state,"portable",(SRC,DST),data,1644,DST)
            new,_=run(state,"native",(SRC,DST),data,1644,DST)
            a,b=(struct.unpack_from(">90I",v,1280) for v in (ref,new))
            assert ref[:1280]==new[:1280] and a[:6]==b[:6], (path,system,size,a[:10],b[:10])
            if magic in (0x504b0304,0x377abcaf):
                assert not b[3] and b[6]==b[7]==1 and b[10]==0x100000
                assert sum(a[10:50])==(0x110000 if system==b"N64" else size)
            else:
                assert a[6:8]==b[6:8] and a[9:]==b[9:],(path,a,b)
                if b[5]:
                    assert (a[8],b[8])==(3,1) and b[9]==1
            total+=1
        for system in (b"NES",b"SNES",b"GBA",b"N64",b"OTHER"):
            for size in (0,255,256,257,0xfffff,0x100000,0x100001,0x1000000,0x1000001,
                         0x2020000,0x2020001,0x4000000,0x4000001):
                compare(system=system,size=size)
        for path in (b"no_slash",b"/",b"/.gba",b"sd:/v.1/rom",b"usb:/t/a.",b"sd:/x/y/a.b.c",
                     b"sd:/"+b"a"*246+b".gba",b"sd:/"+b"b"*247+b".gba",b"/"+b"x"*254):
            for patch in (0,1,2,3,4,9):
                compare(path,patch=patch)
        for i in (1,2,3,4,17,33,99):
            compare(system=b"GBA",size=0x2020000,fail=i)
            compare(system=b"GBA",size=0x2020000,short=i)
        for magic in (0x504b0304,0x377abcaf,0x504b0305,0x377abc00):
            compare(magic=magic)
            compare(system=b"SNES",size=0x2000000,magic=magic)
        for _ in range(128):
            path=b"sd:/"+bytes(rng.choices(b"ab./ c0123",k=rng.randrange(250)))
            compare(path,patch=rng.randrange(6))
        for n in range(200):    # a part of the game, or all of it, was read ahead
            n64=rng.random()<.3
            size=rng.randrange(0x40,0x2020000//512)*512 if rng.random()<.8 else rng.randrange(256,0x2020000)
            first=min(size,0x110000) if n64 else size
            have=rng.choice([0,first,min(first,rng.randrange(1,257)*0x20000),min(first,0x600000)])
            data=struct.pack(">256s8s6I",b"sd:/a.gba",b"N64" if n64 else b"GBA",size,0x12345678,0,0,0,have)
            new,_=run(state,"native",(SRC,DST),data,1644,DST)
            b=struct.unpack_from(">91I",new,1280)
            assert b[3] and not b[90],(size,have,b)
            if n64 and size>first:
                continue        # more reads follow, from the stream
            assert sum(b[10:10+b[6]])==first-have,(size,have,b)
            total+=1
        print("PASS",total,"ROM loads: exact probes, byte ranges, errors and fallback")
        print("Three N64 reads: 3 -> 1 seeks. 32 MiB archive fallback: 32 -> 1 MiB read.")


if __name__=="__main__":
    main()
