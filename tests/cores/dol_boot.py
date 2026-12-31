"""Execute the shipped and candidate MEM2 booters to a synthetic DOL entry."""
from pathlib import Path
from random import Random
from struct import pack, pack_into
import subprocess
from tempfile import TemporaryDirectory

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32, UC_HOOK_BLOCK, UC_HOOK_CODE
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_PC
from quick_input import ROOT, ZIG

BOOT, DOL, ARGS, ENTRY = 0x90800000, 0x91000000, 0x90900000, 0x80004000
END = 0x81800000


def build(tmp):
    patch = (ROOT/"nintendont/start-menu.patch").read_text()
    for name in ("crt0.s","link.ld"):
        block=patch.split("+++ b/loader/booter/"+name+"\n")[1].split("\ndiff --git")[0]
        (tmp/name).write_text("\n".join(line[1:] for line in block.splitlines()[1:])+"\n")
    for src,obj in (("crt0.s","entry.o"),(ROOT/"nintendont/booter/launch.S","launch.o")):
        subprocess.run([ZIG,"cc","-target","powerpc-freestanding-eabi","-c",src,"-o",obj],cwd=tmp,check=True)
    subprocess.run([ZIG,"ld.lld","-m","elf32ppc","-T","link.ld","entry.o","launch.o","-o","boot.elf"],cwd=tmp,check=True)
    with (tmp/"boot.elf").open("rb") as f:
        elf=ELFFile(f)
        assert elf["e_entry"]==BOOT
        assert [s.name for s in elf.iter_sections() if s["sh_flags"]&2 and s.data_size]==[".text"]
        assert elf.get_section_by_name(".symtab").get_symbol_by_name("_stack_top")[0]["st_value"]<ARGS
        return elf.get_section_by_name(".text").data()


def runner(code):
    cpu=Uc(UC_ARCH_PPC,UC_MODE_PPC32|UC_MODE_BIG_ENDIAN)
    cpu.mem_map(BOOT,0x10000)
    cpu.mem_map(ARGS,0x1000)
    cpu.mem_map(DOL,0x1000000)
    cpu.mem_map(0x80000000,0x1800000)
    cpu.mem_write(BOOT,code)
    counts=[]
    cache=[]
    # Observe effective addresses of dcbst and icbi without patching either binary.
    def event(u,pc,size,item):
        op,ra,rb=item
        address=(u.reg_read(UC_PPC_REG_0+ra) if ra else 0)+u.reg_read(UC_PPC_REG_0+rb)
        cache.append((op,address))
    for i in range(0,len(code),4):
        op=int.from_bytes(code[i:i+4],"big")
        if op & 0xfc0007fe in (0x7c00006c,0x7c0007ac):
            cpu.hook_add(UC_HOOK_CODE,event,(op&0x7fe,(op>>16)&31,(op>>11)&31),BOOT+i,BOOT+i)
    cpu.hook_add(UC_HOOK_BLOCK,lambda u,pc,n,_: counts.append(n//4))
    def execute(image,argv,regions,expected,events):
        cache.clear()
        counts.clear()
        cpu.mem_write(DOL,bytes(image))
        cpu.mem_write(ARGS,argv)
        for addr,n in regions:
            cpu.mem_write(addr,b"\xa5"*n)
        cpu.emu_start(BOOT,ENTRY,timeout=60000000)
        assert cpu.reg_read(UC_PPC_REG_PC)==ENTRY
        for (addr,n),result in zip(regions,expected):
            assert cpu.mem_read(addr,n)==result,(hex(addr),n)
        assert cache==events,(cache[:4],events[:4],len(cache),len(events))
        return sum(counts)
    return execute


def main():
    with TemporaryDirectory() as folder:
        code=build(Path(folder))
    original=(ROOT/"nintendont/start-menu-data/booter.bin").read_bytes()
    engines=[runner(b) for b in (original,code)]
    rng=Random(9192)
    def check(n,src_align,dst_align,bss,magic,sections=1,measure=False):
        image=bytearray(256)
        regions=[(ENTRY-32,96)]
        expected=[bytearray(b"\xa5"*96)]
        events=[]
        def sync(addr,length):
            for line in range(addr & ~31,(addr+length+31)&~31,32):
                events.extend(((108,line),(1964,line)))
        for i in range(sections):
            image.extend(bytes((src_align-len(image))%4))
            addr=0x80010000+i*0x2000+dst_align
            data=rng.randbytes(n)
            for j,v in enumerate((len(image),addr,n)):
                pack_into(">I",image,i*4+72*j,v)
            image.extend(data)
            regions.append((addr-32,n+64))
            expected.append(b"\xa5"*32+data+b"\xa5"*32)
            if n:
                sync(addr,n)
        base=END-4096+dst_align
        pack_into(">III",image,216,base,bss,ENTRY)
        length=min(END-base,bss)
        regions.append((base-32,END-base+32))
        expected.append(b"\xa5"*32+bytes(length)+b"\xa5"*(END-base-length))
        sync(base,length)
        argv=pack(">I",0x5f617267 if magic else 0)+rng.randbytes(20)
        if magic:
            expected[0][40:64]=argv
            sync(ENTRY+8,24)
        # The shipped version can wrap on invalid BSS lengths. Exercise
        # that malformed case only on the candidate, with the bounded oracle.
        targets=engines if bss!=0xffffffff else engines[1:]
        counts=[fn(image,argv,regions,expected,events) for fn in targets]
        if measure:
            print(n,"DOL bytes, shipped vs assembly instructions",counts)
            assert counts[1]<counts[0]
    for i in range(128):
        check([0,1,3,4,7,24,31,32,33,63,64,127,255,512,1001,2048][i%16],
              (i//4)%4,i%4,[0,1,33,96,4096,4500][i%6],i%3==0,18 if i%5==0 else 1)
    check(65536,0,0,4096,True,measure=True)
    check(5*1024*1024,0,0,4096,True,measure=True)
    check(128,0,0,0xffffffff,True)
    print("PASS 130 boot comparisons and one wrapping BSS case including cache addresses and argv, binary bytes",len(original),len(code))


if __name__=="__main__":
    main()
