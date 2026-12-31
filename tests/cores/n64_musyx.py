"""Run both MusyX tasks with synthetic sample buffers on big-endian PPC."""
from pathlib import Path
import random
import re
import struct
import tempfile

from n64_audio_commands import CORE, COEF, DST, DELTA, build, invoke, support


def buffers(rng, trial, version, voices, taps):
    state = bytearray(16400)
    struct.pack_into(">II", state, 0, DELTA, COEF)
    struct.pack_into(">I", state, 84, DST+16384)
    dmem = bytearray(4096)
    ram = bytearray(rng.randbytes(0x10000))
    count = 1 + trial%2
    struct.pack_into(">II", dmem, 0xff0, 0x100, count)
    header = 16 if version == 1 else 40
    # Signed filter gain extremes, circular delays including wraparound.
    struct.pack_into(">IIHH", ram, 0x4000, 0x4400, 768, taps, (0x8000,0,0x7fff)[trial%3])
    struct.pack_into(">8I", ram, 0x400c, 0,1,191,192,193,384,576,767)
    struct.pack_into(">HH", ram, 0x403c, 65535, 32768)
    for j in range(8):
        struct.pack_into(">IH",ram,0x5000+8*j,0xae006000+0x500*j,rng.getrandbits(16))
    for frame in range(count):
        sfd = 0x100+frame*(header+32*80)
        struct.pack_into(">HHIII",ram,sfd,voices,(frame+trial)%4,rng.getrandbits(32),
                         0x3000,0x4000 if taps else 0)
        if version == 2:
            struct.pack_into(">IBBHIIII",ram,sfd+16,0,0,rng.randrange(16),
                             (0,1,255)[trial%3],0x5000,0x81005100,0x5300,0x5800)
        for j in range(max(1,voices)):
            v=sfd+header+80*j
            src=0x9000+j*1024
            packed=(j+trial)%3==1
            if trial%6==0:
                ram[src:src+1024]=bytes.fromhex("80007fff")*256
                struct.pack_into(">4I",ram,v,0x80000000,0x7fffffff,0,0xffff0000)
                struct.pack_into(">4I",ram,v+16,0,0,0x80000000,0xffff)
            pitch=(0,1,0xfff,0x1000,0x1fff,65535)[(trial+j)%6]
            struct.pack_into(">HH",ram,v+32,rng.getrandbits(16),pitch)
            size = (160 if packed else 512) if voices else 0
            struct.pack_into(">IIHH",ram,v+36,src,src+size//2,size//2,size//2)
            struct.pack_into(">IIHH",ram,v+48,src+512,0,512,0)
            skip=rng.randrange(4)
            struct.pack_into(">BBBB",ram,v+60,8 if packed else 0,0,skip,0)
            if packed:
                struct.pack_into(">I",ram,v+64,0x5a00)
                for pair in range(4):
                    for pos in (8,24):
                        ram[src+pair*40+pos]&=127
            else:
                struct.pack_into(">HH",ram,v+64,256-skip,256)
            restart=0x8010 if not packed and j%2 else 4
            struct.pack_into(">IHHHH",ram,v+68,0x6000 if j+1>=voices else 0,
                             240,restart,0,rng.randrange(16))
    return {DST:bytes(state), COEF:bytes(dmem), DELTA:bytes(ram)}


def main():
    # First two Q15 taps cannot saturate even when both inputs are -32768.
    table=(CORE/"rsp_hle/audio.c").read_text().split("const int16_t RESAMPLE_LUT")[1].split("};")[0]
    lut=[(int(x,16)+32768)%65536-32768 for x in re.findall("0x[0-9a-fA-F]+",table)]
    assert len(lut)==256 and max(abs(x)+abs(y) for x,y in zip(lut[::4],lut[1::4]))<=29414
    with tempfile.TemporaryDirectory() as folder:
        tmp=Path(folder)
        support(tmp)
        machines=[build(tmp,True,musyx=True),build(tmp,True,commands_only=True,musyx=True),
                  build(tmp,False,musyx=True)]
    rng=random.Random(304)
    for version in (1,2):
        steps=[0,0,0]
        for i in range(60):
            voices=(0,1,2,4,8)[i%5]
            taps=(0,1,4,8)[(i//5)%4]
            data=buffers(rng,i,version,voices,taps)
            measure=i<20
            for k,machine in enumerate(machines):
                out,n=invoke(machine,f"musyx_v{version}_task",(DST,),data,measure)
                steps[k]+=n
                if k==0:
                    ref=out
                    assert struct.unpack_from(">II",ref[DST],16388)==(1,0x200)
                    continue
                for addr,buf in out.items():
                    if buf!=ref[addr]:
                        pos=next(j for j,(a,b) in enumerate(zip(buf,ref[addr])) if a!=b)
                        raise AssertionError((version,i,k,hex(addr),hex(pos),buf[pos:pos+8],ref[addr][pos:pos+8]))
        print("PASS MusyX",version,"60 tasks, 20 measured. C / PPC helpers / PPC mixer",steps)
        assert steps[2]<steps[1]


if __name__=="__main__":
    main()
