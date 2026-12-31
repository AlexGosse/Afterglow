"""Replay real RDP command decoders into portable and native material setters.

For color and depth, model the GQR load/store instructions missing from Unicorn.
Only compare instruction counts for workloads with no modeled instructions.
"""
from pathlib import Path
import random
import re
import struct
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32, UC_HOOK_BLOCK
from unicorn.ppc_const import UC_PPC_REG_MSR
from nes_engine import BASE, STOP, SRC, COEF, invoke
from n64_graphics import model_paired_transfers
from n64_modes import source, GFX, ZIG

PAIRED = ("EnvColor","BlendColor","FogColor","PrimColor","FillColor","PrimDepth","KeyR","KeyGB")
SETTERS = ("TextureImage","Tile","TileSize","Convert","Scissor",*PAIRED)
COMMANDS = ("TImg",*SETTERS[1:])


def build(tmp):
    code = source()[0].split('extern "C"')[0]
    dp = (GFX/"gDP.cpp").read_text()
    rsp = (GFX/"RSP.h").read_text()
    gbi = (GFX/"GBI.h").read_text()
    code += '\nextern "C" {\nu32 RDRAMSize;\n'
    code += re.search(r"^#define RSP_SegmentToPhysical.*$",rsp,re.M)[0]+"\n"
    code += "\n".join(re.findall(r"^#define (?:G_IM_FMT_|G_IM_SIZ_|FIXED2FLOATRECIP).*$",gbi,re.M))
    code += """
#define _FIXED2FLOAT(v,b) ((f32)(v)*FIXED2FLOATRECIP##b)
static inline float GXcastu8f32(u8 v) { return v*(1.f/256.f); }
void gDPSetTileSize(u32,u32,u32,u32,u32);
u8 *RDRAM=(u8*)0x240020;
u64 TMEM[512];
void RDP_SetTImg(u32,u32);
void RDP_SetTile(u32,u32);
"""
    i=dp.index("void gDPLoadTLUT(")
    code += "void ref_"+dp[i+5:dp.index("\n}",i)+2]+"\n"
    for name in SETTERS:
        i = dp.index("void gDPSet"+name+"(")
        code += "void ref_"+dp[i+5:dp.index("\n}",i)+2]+"\n"
    for prefix in ("","ref_"):
        for name in COMMANDS:
            code += f"void {prefix}RDP_Set{name}(u32,u32);\n"
        code += f"""
void {prefix}RDP_LoadTLUT(u32,u32);
void {prefix}palette(const u32 *cmd,u32 count) {{
    while(count--) {{
        RDP_SetTImg(cmd[0],cmd[1]);
        RDP_SetTile(cmd[2],cmd[3]);
        {prefix}RDP_LoadTLUT(cmd[4],cmd[5]);
        cmd+=6;
    }}
}}
void {prefix}batch(const u32 *cmd,u32 count) {{
    while(count--) {{
        {prefix}RDP_SetTImg(cmd[0],cmd[1]);
        {prefix}RDP_SetTile(cmd[2],cmd[3]);
        {prefix}RDP_SetTileSize(cmd[4],cmd[5]);
        {prefix}RDP_SetScissor(cmd[6],cmd[7]);
        {prefix}RDP_SetConvert(cmd[8],cmd[9]);
        cmd+=10;
    }}
}}
"""
    for name in ("SetColorImage","SetDepthImage","SetCombine","SetOtherMode","FillRectangle",
                 "LoadTile","LoadBlock","NoOp","FullSync","TileSync","PipeSync",
                 "LoadSync","TextureRectangle","TextureRectangleFlip"):
        code += f"void gDP{name}() {{__builtin_trap();}}\n"
    (tmp/"reference.cpp").write_text(code+"}\n")
    asm=(GFX/"rdp.S").read_text().replace("RDP_","ref_RDP_").replace("ag_rdp_","ref_ag_rdp_")
    # Macro-expanded symbols require assembler aliases rather than C macros.
    asm += "".join(f"\n.set gDPSet{name},ref_gDPSet{name}" for name in SETTERS)+"\n"
    asm += ".set gDPLoadTLUT,ref_gDPLoadTLUT\n"
    (tmp/"ref.S").write_text(asm)
    objs=[]
    for src in (tmp/"reference.cpp",GFX/"rdp.S",tmp/"ref.S",GFX/"material.S"):
        obj = src.name+".o"
        subprocess.run([ZIG,"cc","-target","powerpc-freestanding-eabi","-ffreestanding",
                        "-O3","-fno-exceptions","-c",src,"-o",obj],cwd=tmp,check=True)
        objs.append(obj)
    subprocess.run([ZIG,"ld.lld","-m","elf32ppc","-Ttext=0x100000","-e","batch",
                    *objs,"-o","test.elf"],cwd=tmp,check=True)
    cpu=Uc(UC_ARCH_PPC,UC_MODE_BIG_ENDIAN|UC_MODE_PPC32)
    cpu.reg_write(UC_PPC_REG_MSR,cpu.reg_read(UC_PPC_REG_MSR)|0x2000)
    cpu.mem_map(BASE,0x210000)
    with (tmp/"test.elf").open("rb") as f:
        elf=ELFFile(f)
        for sec in elf.iter_sections():
            if sec["sh_flags"]&2 and sec.data_size:
                assert sec["sh_addr"]+sec.data_size<STOP
                cpu.mem_write(sec["sh_addr"],sec.data())
        syms=list(elf.get_section_by_name(".symtab").iter_symbols())
        addresses={s.name:s["st_value"] for s in syms}
        sizes={s.name:s["st_size"] for s in syms}
    model_paired_transfers((cpu,addresses),["gDPSet"+s for s in PAIRED])
    return (cpu,addresses),sizes


def palettes(machine,sizes,rng):
    cpu,sym=machine
    ram=rng.randbytes(1<<17)
    cpu.mem_write(sym["RDRAMSize"],struct.pack(">I",len(ram)))
    cpu.mem_write(sym["gSP"],bytes(sizes["gSP"]))
    groups=[(16,64),(256,64),(19,12),(300,8)]
    for trial in range(400):
        data=bytearray()
        start=rng.randbytes(4096)
        expected=bytearray(start)
        init=rng.randbytes(sizes["gDP"])
        n=groups[trial][1] if trial<len(groups) else 1
        for j in range(n):
            w=groups[trial][0] if trial<len(groups) else rng.randrange(1,1025)
            h=1 if trial<len(groups) else rng.randrange(1,80)
            base=(256+16*(j%16) if trial==0 else 256 if trial==1 else
                  rng.choice((0,255,256,257,271,272,511,rng.randrange(512))))
            tile=rng.randrange(8)
            x=rng.randrange(1025-w)
            y=rng.randrange(32)
            size=2 if trial<len(groups) else rng.randrange(4)
            width=rng.randrange(1,1025)
            address=rng.randrange(4096)
            if trial in (4,5,6,7):
                base=256
                w,h,x,y=16,1,0,0
                address=len(ram)-30-(trial-4)
            if trial==8:
                base=256
                w,h,x,y=1024,64,0,0
            data+=struct.pack(">6I",0xfd000000|size<<19|(width-1),address,
                              0xf5000000|base,tile<<24,
                              0xf0000000|x<<14|y<<2,
                              tile<<24|(x+w-1)<<14|(y+h-1)<<2)
            count=16 if base>=272 else (w*h)&65535
            addr=address+y*((width<<size)>>1)+((x<<size)>>1)
            if base<256 or addr+2*count>len(ram):
                continue
            for i in range(max(0,count-256),count):
                pos=(256+(base+i)%256)*8
                expected[pos:pos+8]=ram[addr+i*2:addr+i*2+2]+bytes(6)
        steps=[]
        for prefix in ("ref_",""):
            cpu.mem_write(sym["gDP"],init)
            cpu.mem_write(sym["TMEM"],start)
            _,cost=invoke(machine,prefix+"palette",(SRC,n),{SRC:bytes(data),COEF:ram},trial<len(groups))
            steps.append(cost)
            actual=cpu.mem_read(sym["TMEM"],4096)
            assert actual==expected,(prefix,trial,base,w,h,addr)
            state=cpu.mem_read(sym["gDP"],sizes["gDP"])
            if prefix:
                ref=state
            else:
                assert state==ref,trial
        if trial<len(groups):
            print("RDP palette commands",n,"width",w,"C++ / PPC",steps)
            if trial<2:
                assert steps[1]<steps[0]
    print("PASS 400 palette lists, TMEM wrap, tail entries, truncation and state")


def main():
    with tempfile.TemporaryDirectory() as folder:
        machine,sizes=build(Path(folder))
    cpu,sym=machine
    rng=random.Random(2474)
    count=0
    # Ensure every macro-expanded decoder tail call reaches the intended
    # implementation. Accidentally linking both to the same path is a false pass.
    targets={sym[p+"gDPSet"+name]:p+name for name in SETTERS for p in ("ref_","")}
    visited=[]

    def observe(_cpu,pc,_length,_user):
        if pc in targets:
            visited.append(targets[pc])

    cpu.hook_add(UC_HOOK_BLOCK,observe)

    def check(name,args,data=b""):
        nonlocal count
        dp=rng.randbytes(sizes["gDP"])
        sp=rng.randbytes(sizes["gSP"])
        cpu.mem_write(sym["RDRAMSize"],struct.pack(">I",rng.choice([1<<22,1<<23])))
        results=[]
        steps=[]
        for prefix in ("ref_",""):
            visited.clear()
            cpu.mem_write(sym["gDP"],dp)
            cpu.mem_write(sym["gSP"],sp)
            _,n=invoke(machine,prefix+name,args,{SRC:data} if data else {},bool(data))
            if name.startswith("RDP_Set"):
                assert visited==[prefix+SETTERS[COMMANDS.index(name[7:])]],(name,prefix,visited)
            steps.append(n)
            assert cpu.mem_read(sym["gSP"],len(sp))==sp
            results.append(cpu.mem_read(sym["gDP"],len(dp)))
        a,b=results
        if a!=b:
            off=next(i for i,(v,w) in enumerate(zip(a,b)) if v!=w)
            raise AssertionError((name,args,off,a[off:off+16],b[off:off+16]))
        if data:
            print("RDP image/tile/scissor/convert workload C++/PPC instructions",steps)
        count+=1

    for cmd in COMMANDS:
        for i in range(160):
            words=(0,0) if i==0 else (0xffffffff,0xffffffff) if i==1 else (rng.getrandbits(32),rng.getrandbits(32))
            check("RDP_Set"+cmd,words)
    for i in range(128):
        check("gDPSetTileSize",(i%8,0,0xffffffff,rng.getrandbits(32),0x7fffffff))
    for masks in range(16):
        for maskt in range(16):
            check("RDP_SetTile",((masks%4)<<19,(maskt<<14)|(masks<<4)))
    data=rng.randbytes(40*256)
    check("batch",(SRC,256),data)
    palettes(machine,sizes,rng)
    print("PASS",len(SETTERS),"material setters,",count,"cases including modeled GQR transfers")


if __name__=="__main__":
    main()
