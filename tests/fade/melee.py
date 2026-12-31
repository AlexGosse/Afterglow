"""Check Melee XFB ownership, scan cadence and guarded rendering on emulated PPC."""
from gamecube import PATCH, END, build
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_LR, UC_PPC_REG_PC


STUBS = r"""
typedef unsigned char u8;
typedef signed short s16;
typedef unsigned int u32;
#define NULL ((void*)0)
#define ATTRIBUTE_ALIGN(n) __attribute__((aligned(n)))
#define MEM_K1_TO_K0(x) (x)
#define gettime() stubMs
#define ticks_to_millisecs(x) (x)
static struct {u32 fbWidth,xfbHeight;} mode, *rmode=&mode;
static void *xfb[2], *current, *next;
static u32 fb, lineNumber, stubMs;
#define VIDEO_GetCurrentLine() lineNumber
#define VIDEO_GetCurrentFramebuffer() current
#define VIDEO_GetNextFramebuffer() next
volatile u32 invalidated, flushed, callbacks;
#define DCFlushRangeNoSync(ptr,bytes) (flushed++)
#define DCInvalidateRange(ptr,bytes) (invalidated+=bytes)
#define VIDEO_SetPostRetraceCallback(cb) (callbacks++)
static void memcpy(void *d, const void *s, int n) {
    for(int j=0;j<n;j++) ((u8*)d)[j]=((const u8*)s)[j];
}
static void memset(void *d, int v, int n) {
    for(int j=0;j<n;j++) ((u8*)d)[j]=v;
}
"""
RUN = r"""
void run(u8 *image, u32 h, u32 line, u32 time, int init, int fault) {
    s16 place[5]={5120,6240,384,96,96}, rise[3]={144,72,0};
    fb=fault==1 ? 2 : 0;
    current=next=xfb[0]=image;
    if(fault==2) current=NULL;
    if(fault==3) next=NULL;
    if(fault==4) xfb[0]=NULL;
    if(fault==5) place[0]=0;
    mode.fbWidth=fault==6 ? 720 : 640;
    mode.xfbHeight=h;
    lineNumber=line;
    stubMs=time;
    if(init==1) {
        invalidated=flushed=callbacks=0;
        Launch_KernelImage(place, rise);
    } else if(init==2) {
        callbacks=0;
        Dots_Begin(image,h,place,time);
    } else Launch_KernelFrame();
}
"""


def main():
    patch = PATCH.read_text()

    def extract(name):
        block = patch.split("+++ b/loader/" + name + "\n")[1].split("\ndiff --git")[0]
        return "\n".join(line[1:] for line in block.splitlines() if line.startswith("+"))

    header, launch = extract("include/waitdots.h"), extract("source/launch.c")
    dots = header[header.index("enum { DOTS_X"):header.index("/* Every program")] + \
        header[header.index("#define DOTS_W"):header.index("/* Leave all three")]
    kernel = launch[launch.index("static void *kernelXfb;"):launch.index("int Launch_Hold(")]
    cpu, syms = build(STUBS + dots + kernel + RUN)
    cpu.mem_map(0x200000, 0x100000)
    image = 0x200020

    def call(height, line, t, init=0, fault=0, addr=image):
        cpu.reg_write(UC_PPC_REG_LR, END)
        cpu.reg_write(UC_PPC_REG_0 + 1, END - 256)
        for i, arg in enumerate((addr, height, line, t, init, fault)):
            cpu.reg_write(UC_PPC_REG_0 + 3 + i, arg)
        cpu.emu_start(syms["run"], END, count=500000)
        assert cpu.reg_read(UC_PPC_REG_PC) == END
        return tuple(int.from_bytes(cpu.mem_read(syms[k], 4), "big")
                     for k in ("invalidated", "flushed", "callbacks"))

    for h in (240, 480, 528, 576):
        size = h * 1280
        guard = bytes([0xa5])*32
        frame = bytes([60, 128])*(size//2)
        cpu.mem_write(image-32, guard + frame + guard)
        assert call(h, 50, 0, 1) == call(h, 100, 1) == (0, 0, 0)
        used, n, registered = call(h, 3, 0xfffffffe)
        assert (used, registered) == (size, 0) and n > 32
        first = cpu.mem_read(image, size)
        for x, y in ((296,381), (320,386), (344,390)):
            assert first[(y*h//480)*1280+x*2] > 140
        assert call(h, 101, 10) == (size, n, 0)
        assert call(h, 1, 17) == (size, n*2, 0)
        assert first != cpu.mem_read(image, size)
        assert call(h, 70, 21, fault=3) == call(h, 0, 37) == (size, n*2, 0)
        assert cpu.mem_read(image-32, 32) == cpu.mem_read(image+size, 32) == guard
        assert call(h, 5, 0, 2)[2] == 1  # ordinary Wii handoff still registers
        assert cpu.mem_read(image + (390*h//480)*1280 + 296*2, 1)[0] > 140
    for h, fault, addr in [(480, i, image) for i in range(1, 7)] + [
            (239, 0, image), (577, 0, image), (480, 0, image+2)]:
        call(h, 30, 1, 1, fault, addr)
        assert call(h, 0, 2, fault=fault, addr=addr)[1:] == (0, 0)
    print("PASS Melee scanline rollovers, XFB guards, pulse offsets and Wii callback")


if __name__ == "__main__":
    main()
