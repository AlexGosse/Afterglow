"""Wii booter handoff with modeled VI calls and real big-endian framebuffer writes."""
from pathlib import Path
import tempfile

from quick_input import ROOT, compile_test, run
from check import DST


def build(tmp):
    patch = (ROOT/"nintendont/launch-video.patch").read_text()
    assert "+\t\tBeforeGameRead(dst, len);\n \t\tWDVD_Read(dst, len, offset);" in patch
    assert "Disc_SetVMode(vmode, vmode_reg, faded || retired, blackRoom);" in patch
    def added(s):
        return "\n".join(l[1:] for l in s.splitlines() if l.startswith((" ","+")))
    guard = added(patch[patch.index("+static bool blackRoom"):patch.index("+#if defined(__powerpc__)",patch.index("+static bool blackRoom"))])
    mode = added(patch[patch.index("+void Disc_SetVMode(",patch.index("+++ b/source/disc.c")):patch.index("--- /dev/null\n+++ b/source/agFade.S")])
    code = """
#ifdef AFTERGLOW_PORTABLE
#define BeforeGameRead ReferenceRead
#define Disc_SetVMode ReferenceMode
#endif
typedef unsigned int u32;
typedef unsigned char u8;
struct GXRModeObj {int viTVMode;};
struct {u8 *picture;int pictureLines;} normalCFG;
static u8 *out;
static u32 modeWord;
static int field;
#define Video_Mode (&modeWord)
#define TRUE 1
#define FALSE 0
#define NULL 0
#define VI_NON_INTERLACE 1
#define MEM_K0_TO_K1(p) (p)
#define DCFlushRange(addr,len) ((void)0)
#define VIDEO_SetNextFramebuffer(p) (*out++='P')
#define WAITSKY_AT 0x90A00000
#define WAITSKY_SIZE 0x300000
static bool sky;
static bool WaitSky_On() { return sky; }
static u8 *WaitSky_End() { *out++='D'; sky=false; return 0; }
#define VIDEO_Configure(p) (*out++='C')
#define VIDEO_SetBlack(b) (*out++=(b?'B':'!'))
#define VIDEO_Flush() (*out++='F')
#define VIDEO_WaitVSync() (*out++='V')
#define VIDEO_GetNextField() (field-- > 0)
""" + guard + "\n" + mode + """
}
extern "C" void entry(u8 *trace,u32 address,int len,int lines,int config,int faded) {
    out=trace;
    normalCFG.picture=(u8*)0x91900000;normalCFG.pictureLines=lines;
    blackRoom=true;retired=false;sky=config>>8;config&=255;
    GXRModeObj m={config&1};
    field=(config>>1)&1;
    BeforeGameRead((void*)address,len);
    *out++='R';
    BeforeGameRead((void*)address,len);
    *out++='R';
    Disc_SetVMode(config==4 ? NULL : &m, 0x12, faded||retired, blackRoom);
    *out++=normalCFG.picture?'A':'X';*out++=modeWord;
    *out=0;
}
"""
    state=compile_test(tmp,code,(),cpp=True)
    state[0].mem_map(0x815ff000,0xb6000)
    return state


def main():
    with tempfile.TemporaryDirectory() as tmp:
        state=build(Path(tmp))
        cpu=state[0]
        n=0
        for lines in (240,480,576):
            length=1280*lines
            for addr,size,hits,room in [
                    (0x80004000,64,False,True),(0x918ffff0,16,False,True),
                    (0x918ffff0,17,True,True),(0x91900000,0,False,True),
                    (0xd1900000,10,True,True),(0x91900000+length,32,False,True),
                    (0x91900000+length-1,32,True,True),(0x81600000,32,False,False),
                    (0xc15fffff,2,False,False),(0x81600000+1280*576,32,False,True)]:
                for cfg in range(5):
                    for faded in (0,1):
                        blank=b"\x10\x80"*640*576
                        sentinel=b"\x77"*len(blank)
                        cpu.mem_write(0x815ffffc,b"head"+sentinel+b"tail")
                        data,_=run(state,"native",(DST,addr,size,lines,cfg,faded),b"",64,DST)
                        trace=data.split(b"\0")[0]
                        expected=(b"DBFV" if hits else b"")+b"RR"+(b"P" if room else b"")+b"B"
                        if not (hits or faded):
                            expected+=b"FV"
                        expected+=(b"C" if cfg!=4 else b"")+b"BFV"+(b"V" if cfg else b"")
                        expected+=(b"X" if hits else b"A")+b"\x12"
                        assert trace==expected,(addr,cfg,trace,expected)
                        assert cpu.mem_read(0x815ffffc,len(blank)+8)==b"head"+(blank if room else sentinel)+b"tail"
                        n+=1
        # while the sky is being drawn all of its memory counts, whatever the one picture is
        at,size=0x90A00000,0x300000
        for addr,length,hits in [(at-16,16,False),(at-16,17,True),(0xd0000000|at&0xffffff,32,True),(at+size-1,1,True),
                (at+size,64,False),(0x91900000,64,False),(0x80004000,64,False)]:
            data,_=run(state,"native",(DST,addr,length,480,0x100,0),b"",64,DST)
            trace=data.split(b"\0")[0]
            assert trace[:6]==(b"DBFVRR" if hits else b"RRPBFV"),(addr,length,trace)
            assert trace[-2:]==(b"X\x12" if hits else b"A\x12")
            n+=1
        print("PASS",n,"Wii handoffs: VI ordering, cached aliases, field sync and guarded black fill")


if __name__=="__main__":
    main()
