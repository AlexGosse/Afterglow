"""Run MoveMem lists with the production PPC dispatcher and geometry setters.

Compare C++ reference, C++ decoding plus PPC geometry and the fully native path.
The force-matrix boundary records its argument, normalization records its pointer.
Broadway quantized loads/stores use the model shared with n64_graphics.
"""
from pathlib import Path
import random
import re
import struct
import tempfile
from unicorn.ppc_const import UC_PPC_REG_MSR
from nes_engine import build, invoke, SRC, COEF, DST, DELTA
from n64_geometry import source as geometry_source
from n64_graphics import GFX, model_paired_transfers

UCODES = ("F3D", "F3DEX2", "F3DEX2ACCLAIM", "F3DFLX2", "F3DCBFD")
RSP = DELTA+32


def body(file, name):
    text = (GFX / (file+".cpp")).read_text()
    start = text.index("void "+name+"( ")
    return text[start:text.index("\n}",start)+2]+"\n"


def source():
    code = geometry_source()
    # Keep the normal TU boundary between command and setter.
    code = code.replace("void ref_gSP","__attribute__((noinline)) void ref_gSP")
    rsp = (GFX/"RSP.h").read_text()
    code += rsp[rsp.index("typedef struct"):rsp.index("extern RSPInfo")]
    for h in ("GBI","F3D","F3DEX2","F3DCBFD"):
        text = (GFX/(h+".h")).read_text()
        code += "\n".join(re.findall(r"^#define\s+(?:LIGHT_[1-8]|G_MV_\w+|F3D\w*_MV_\w+)\s+.*$",text,re.M))+"\n"
    code += r"""
#define TRUE 1
asm(".globl RSP\n.set RSP,0x2c0040");
extern "C" {
extern RSPInfo RSP;
void gSPViewport(u32);
void gSPLight(u32,s32);
void gSPLightAcclaim(u32,s32);
void gSPLookAt(u32,u32);
__attribute__((noinline)) void gSPForceMatrix(u32 a) {
    *(volatile unsigned*)0x2c0024=a;
}
void halt(u32,u32) {RSP.halt=1;}
__attribute__((noinline))
""" + body("gSP","gSPSetVertexColorBase")
    for prefix in ("ref_", "prev_"):
        src = body("F3DFLX2","F3DFLX2_LoadAlphaLight")
        for uc in UCODES:
            src += body(uc,uc+"_MoveMem")
        if prefix=="ref_":
            src = re.sub(r"\bgSP(LightAcclaim|Light|LookAt|Viewport)\(",r"ref_gSP\1(",src)
        code += re.sub(r"\bF3D(\w+)\(",prefix+r"F3D\1(",src)
    return code+"}\n"


def machine(tmp):
    asm = tmp/"combined.S"
    # Purge private macros between the production assembly translation units.
    parts = []
    for f in ("movemem.S","geometry.S","display_list.S"):
        text = (GFX/f).read_text()
        parts.append(text)
        parts.extend(".purgem "+name for name in re.findall(r"^\s*\.macro (\w+)",text,re.M))
    asm.write_text("\n".join(parts))
    state = build(tmp,False,source,"ag_rsp_dispatch",asm,"F3D_MoveMem")
    cpu=state[0]
    cpu.reg_write(UC_PPC_REG_MSR,cpu.reg_read(UC_PPC_REG_MSR)|0x2000)
    model_paired_transfers(state,["ag_flx_alpha","gSPViewport","gSPLight","gSPLookAt",
                                  "ref_gSPLight","ref_gSPLightAcclaim"])
    return state


def alpha_boundary(state):
    # Use an independent oracle. A mistaken sizeof(Light) check in both
    # decoders could otherwise read two bytes from the mapped guard area.
    for remaining in (11,12,13,14,15,16):
        addr=4096-remaining
        ram=bytearray(4096)
        ram[addr+8:min(4096,addr+14)]=bytes.fromhex("80007fffff00")[:remaining-8]
        inp={SRC:bytes(ram),DST:bytes(17228),DELTA:bytes(248)}
        for prefix in ("ref_","prev_",""):
            output,_=invoke(state,prefix+"F3DFLX2_MoveMem",(0xdc00030a,addr),inp,False)
            result=bytearray(17228)
            trace=bytearray(248)
            if remaining>=14:
                struct.pack_into(">fff",result,17012,-128.,32767/256,-1.)
                struct.pack_into(">I",result,17036,1)
                struct.pack_into(">I",trace,0,DST+17012)
            assert output[DST]==result and output[DELTA]==trace,(remaining,prefix)
    print("PASS FLX2 alpha 11..16 bytes remaining, including truncated inputs")


def main():
    with tempfile.TemporaryDirectory() as tmp:
        state = machine(Path(tmp))
    alpha_boundary(state)
    rng = random.Random(0x3d)
    symbols=state[1]
    for uc in UCODES:
        counts=[0,0,0]
        for trial in range(100):
            measure=trial<20
            f3d=uc=="F3D"
            op=3 if f3d else 0xdc
            ram=bytearray(rng.randbytes(4096))
            sp=bytearray(rng.randbytes(17228))
            struct.pack_into(">16I",sp,0,0,2048,*[0]*14)
            aux=bytearray(248)
            stack=trial%18
            struct.pack_into(">I",aux,32+72,stack)
            struct.pack_into(">I",aux,32+112,0xffffffff)
            if measure:
                if f3d:
                    records=[128]+[134+2*k for k in range(8)]
                else:
                    records=[8]+[(k<<8)|10 for k in range(0,30,3)]
                records*=4
            else:
                # All selectors and all record offsets. Include matrix skip,
                # truncated loads, sign boundaries, and wrapped segments.
                start=(trial-20)*16
                records=[(start+k)%256 for k in range(16)]
                if not f3d:
                    records+=[10|(((start+k)%256)<<8) for k in range(16)]
                records+=[158 if f3d else 14, 134 if f3d else (3<<8)|10]
            pc=0
            for j,selector in enumerate(records):
                addr=0x01000000+16*(j%32)
                if not measure and j==len(records)-1:
                    addr=(4096-12,4096-14,4096-16,4096+32)[trial%4]
                w0=(op<<24)|(selector<<16 if f3d else selector)
                struct.pack_into(">II",ram,pc,w0,addr)
                pc+=8
                if (f3d and selector==158) or (not f3d and uc!="F3DCBFD" and selector&255==14):
                    pc+=24 if f3d else 8
            struct.pack_into(">II",ram,pc,0xdf000000,0)
            for k,prefix in enumerate(("ref_","prev_","")):
                table=bytearray(1152)
                struct.pack_into(">I",table,4*op,symbols[prefix+uc+"_MoveMem"])
                struct.pack_into(">I",table,4*0xdf,symbols["halt"])
                struct.pack_into(">I",table,1032,COEF+1088)
                struct.pack_into(">I",table,1108,trial%2)
                inp={SRC:bytes(ram),DST:bytes(sp),DELTA:bytes(aux),COEF:bytes(table)}
                out,count=invoke(state,"ag_rsp_dispatch",(RSP,SRC,4096,COEF),inp,measure)
                counts[k]+=count
                if k==0:
                    ref=out
                    assert struct.unpack_from(">I",out[DELTA],32+4*stack)[0]==pc+8
                else:
                    assert ref==out,(uc,trial,prefix)
        print("PASS",uc,"100 lists, 20 measured C++ / PPC setters / PPC decoder",counts)
        assert counts[2]<counts[1]<counts[0]


if __name__=="__main__":
    main()
