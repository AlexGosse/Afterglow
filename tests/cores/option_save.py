"""Compare INI edits, failed allocations and interleaved writes on PowerPC."""
from pathlib import Path
import random
import tempfile

from gameopts import build
from quick_input import ROOT, SRC, compile_test, run
from check import DST


def harness(tmp):
    patch = (ROOT / "nintendont/start-menu.patch").read_text()
    patch = "\n".join(line[1:] for line in patch.splitlines())
    first = patch.index("#ifdef AG_OPTION_PPC\n_Static_assert(__builtin_offsetof(Change, now)")
    edit = patch[first:patch.index("const char *Options_GamesFile(", first)]
    save = patch[patch.index("/* A card that is full", first):patch.index("bool Options_Step(", first)]
    c = build(tmp, access=True) + """
#define MAIN_FILE "all"
void *malloc(u32);
void free(void *);
void *memcpy(void *,const void *,u32);
void resetHeap(int, u32 *);
#ifndef AFTERGLOW_PORTABLE
static unsigned char pool[2][1024];
static int current,limit;
static u32 *audit;
void resetHeap(int failAt, u32 *log) {
    current=0; limit=failAt; audit=log;
    audit[0]=audit[1]=audit[2]=0;
}
void *malloc(u32 n) {
    audit[0]++;
    if (n>1024 || audit[0]==limit) return NULL;
    current^=1;
    pool[current][n-1]=0x55;
    return pool[current];
}
void free(void *p) {
    if(p) {
        if(p!=pool[0] && p!=pool[1]) audit[2]++;
        audit[1]++;
    }
}
void *memcpy(void *d,const void *s,u32 n) {
    for(u32 i=0;i<n;i++) ((char*)d)[i]=((const char*)s)[i];
    return d;
}
#endif
static char *calloc(u32 a,u32 b) {
    char *s=malloc(a*b); if(s) *s=0; return s;
}
static int fail,interleave;
static char *logfile;
static char *readFile(const char *path) {
    int f=path==gamesPath;
    if(fail & (4<<f)) return NULL;
    u32 n=strlen(text[f])+1;
    char *s=malloc(n);
    if(s) memcpy(s,text[f],n);
    return s;
}
static int Page_FileExists(const char *path) {return (fail&16)!=0;}
static bool Page_WriteFile(const char *path,char *s,u32 n) {
    int f=path==gamesPath;
    char *out=logfile+f*512;
    if(n>=511) __builtin_trap();
    memcpy(out,s,n+1);
    if(interleave && f==0) {
        interleave=0;
        Options_Set(NULL,0,1);
        Options_Set("NEW123",2,2);
    }
    return !(fail & (1<<f));
}
static int format(char *out,const char *fmt,const char *a,const char *b,...) {
    char *p=out;
    if (*fmt==10) { *p++=10; *p++='['; }
    while(*a) *p++=*a++;
    if (*fmt==10) *p++=']';
    else { *p++='='; while(*b) *p++=*b++; }
    *p++=10; *p=0; return p-out;
}
#define sprintf(d,fmt,...) format(d,fmt,__VA_ARGS__,NULL)
""" + edit + save + """
void entry(unsigned char *data,int count,unsigned char *out) {
    while(count--) {
        fail=data[0]; interleave=data[1];
        state=KNOWN; changes=0; dirty=failed=0; changedAt=0;
        for(int i=0;i<sizeof(change);i++) ((unsigned char *)change)[i]=0;
        resetHeap(data[2],(u32*)out);
        text[0]=(char *)data+4;
        text[1]=text[0]+strlen(text[0])+1;
        int n=data[3];
        data=(unsigned char *)text[1]+strlen(text[1])+1;
        for(int i=0;i<n;i++,data+=4) {
            Options_Set(data[0]==0 ? NULL : data[0]==1 ? "GALE01" : "GZLE01",data[1],data[2]);
            change[changes-1].written=data[3];
        }
        for(int k=0;k<2;k++) {
            logfile=(char*)out+16;
            if(k) { fail=0; Options_Set(NULL,3,0); }
            out[12]=save(); out[13]=failed; out[14]=dirty; out[15]=changes;
            memcpy(out+1040,change,changes*sizeof(Change));
            out+=1280;
        }
    }
}
"""
    return compile_test(tmp, c, ("ini_scan.S","option_access.S","option_save.S"))


def main():
    rng = random.Random(481)
    global_ini = [b"", b"[GAMECUBE]", b"# comment", b"[GAMECUBE]\r\nwideScreen=yes\r\nwidescreen=no\n[WII]\n",
                  b"[GENERAL]\nvideo_mode=0\n[GAMECUBE]\nnative_ctl=no"]
    local = [b"", b"[GALE01]\n[GALE01]\nv=2", b"[GZLE01]\nvideo_mode=4\n[GALE01]\nWIDESCREEN=x",
             b"[gaLe01]\r\nwidescreen = off\r\n# comment\n", b"junk"]
    cases = []
    for i in range(384):
        rows = [(0,0,0,0),(1,0,2,0)] if i<128 else []
        rows += [(rng.randrange(3),rng.randrange(6),rng.randrange(2),rng.randrange(2))
                 for _ in range(rng.randrange(10))]
        cases.append(bytes([i%32 if i<128 else 0,i%2,0 if i<128 else rng.randrange(10),len(rows)])+
                     rng.choice(global_ini)+b"\0"+rng.choice(local)+b"\0"+b"".join(map(bytes,rows)))
    with tempfile.TemporaryDirectory() as folder:
        state=harness(Path(folder))
        def compare(batch,measure=False):
            args=(SRC,len(batch),DST)
            data=b"".join(batch)
            ref,before=run(state,"portable",args,data,2560*len(batch),DST,measure)
            asm,after=run(state,"native",args,data,2560*len(batch),DST,measure)
            if ref!=asm:
                i=next(i for i in range(len(ref)) if ref[i]!=asm[i])
                raise AssertionError((batch[i//2560],i%2560,ref[i:i+16],asm[i:i+16]))
            if measure:
                print("INI write and retry with mock storage C/PPC",before,after)
            return asm
        for at in range(0,len(cases),24):
            compare(cases[at:at+24])
        row=bytes([2,1,0,2])+global_ini[3]+b"\0"+local[3]+b"\0"+bytes([0,0,0,0,1,0,2,0])
        result=compare([row],True)
        assert result[12:16]==bytes([1,1,1,3])
        assert result[1292:1296]==bytes([1,0,0,4])
        assert b"widescreen=yes\n" in result[1296:1808]
        assert b"[NEW123]\nnin_width=120\n" in result[1808:2320]
        print("PASS",len(cases)+1,"two-pass settings saves")


if __name__=="__main__":
    main()
