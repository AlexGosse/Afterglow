"""Check Wii64 compiler branch discovery and PPC patching on synthetic pages."""
from pathlib import Path
import random
import struct
import tempfile
from n64_dynacache import build, PPC
from nes_engine import invoke, SRC, DST, DELTA


def setup(tmp):
    c=(PPC/"Recompile.c").read_text()
    h=(PPC/"Recompile.h").read_text()
    (tmp/"routines.c").write_text("""
#include <stddef.h>
#include "ppc/MIPS.h"
#include "ppc/PowerPC.h"
#define _BIG_ENDIAN 1
#define assert(x) do { if (!(x)) __builtin_trap(); } while (0)
typedef unsigned uint;
typedef void PowerPC_func_node;
""" + h[h.index("typedef struct _PowerPC_block"):h.index("MIPS_instr get_next_src")] +
"""
static MIPS_instr *src_first, *src, *src_last;
static unsigned addr_first,addr_last,current_jump;
static PowerPC_instr **code_addr;
asm(".globl jump_table\\n.set jump_table,0x2c0020");
extern jump_node jump_table[MAX_JUMPS];
asm(".globl isJmpDst\\n.set isJmpDst,0x280020");
extern unsigned char isJmpDst[1024];
void *memset(void *,int,unsigned);
""" + c[c.index("int is_j_out("):c.index("inline unsigned long update_invalid_addr(unsigned long addr);")] +
"""
void replay(MIPS_instr *page,unsigned base,unsigned start,unsigned n,unsigned *out){
    PowerPC_block b={page,base,NULL};
    addr_first=base+start*4;
    src_first=page+start;
    if(n==~0u) {
        out[0]=pass0(&b);
        out[1]=src_last-page;
        out[2]=addr_last;
    } else {
        current_jump=n;
        code_addr=(PowerPC_instr**)(page+1024);
        pass2(&b);
    }
}
""")
    (tmp/"replay.c").write_text("""
void *memset(void *p,int x,unsigned n){
    if(x!=0 || n!=1024) __builtin_trap();
    for(unsigned i=0;i<256;i+=8)
        for(unsigned j=0;j<8;++j) ((volatile unsigned*)p)[i+j]=0;
    return p;
}
""")


def check(machines,args,data,measure):
    a,b=[invoke(m,"replay",args,data,measure) for m in machines]
    for addr,x in a[0].items():
        y=b[0][addr]
        if x!=y:
            pos=next(i for i,v in enumerate(x) if v!=y[i])
            raise AssertionError((args,hex(addr),pos,x[pos:pos+16],y[pos:pos+16]))
    return a[1],b[1]


def scan(machines,rng):
    for group in range(4):
        total=[0,0]
        for i in range(100):
            base=rng.choice([0,0x80001000,0x80505000,0xa0000000,0x1ffff000,0xfffff000])
            if i<12:
                base=0x80001000
            start=rng.choice([0,1,100,900,1022,1023]) if i>=12 else (i*13)%256
            words=[]
            for j in range(1024):
                # Ordinary instructions and branches with arbitrary delay slots.
                op=rng.choice([0,8,9,13,15,35,43,49,57])
                word=op<<26|rng.randrange(1<<26)
                if op==0:
                    word=word&~63|33
                if group==1 and rng.randrange(6)==0:
                    word=rng.choice([1,4,5,6,7,20,21,22,23])<<26|rng.randrange(65536)
                if group==2 and rng.randrange(6)==0:
                    word=rng.choice([0x45000000|rng.randrange(65536),9,
                                     3<<26|(((base>>2)+rng.randrange(1024))&0x3ffffff)])
                if group==3:
                    word=rng.getrandbits(32)
                words.append(word)
            target=rng.randrange(start,1024)
            if group!=0 or i>=12:
                words[target]=rng.choice([8,0x42000018,0x08000000|((base>>2|start)&0x3ffffff),
                                          0x1000fffc,0x10000000,0x14000001,9,0x4500ffff])
            data={SRC:struct.pack(">1024I",*words),DST:b"\xa5"*1036}
            counts=check(machines,(SRC,base,start,0xffffffff,DST+1024),data,i<12)
            total=[a+b for a,b in zip(total,counts)]
        assert total[1]<total[0],total
        print("PASS scan",("straight","branches","calls","random")[group],100,"pages, 12 measured C / PPC",total)


def edges(machines):
    count=0
    for start in (0,1,1021,1022,1023):
        for opcode in (8,9,0x42000018,0x08000400,0x0c0007ff,0x4500ffff,
                       0x10008000,0x10007fff,0x10000000,0x1000ffff):
            words=[0]*1024
            words[start]=opcode
            if start+1<1024:
                words[start+1]=8 # a delay slot must not terminate the scan
            if start+2<1024:
                words[start+2]=0x42000018
            data={SRC:struct.pack(">1024I",*words),DST:b"\\xa5"*1036}
            check(machines,(SRC,0x80001000,start,0xffffffff,DST+1024),data,False)
            count+=1
    print("PASS",count,"page boundaries and signed delay-slot targets")


def patch(machines,rng):
    for group in range(3):
        total=[0,0]
        for i in range(80):
            n=256 if i<12 else rng.choice([0,1,2,7,32,128,512])
            base=rng.choice([0,0x80001000,0x80505000,0xa0000000,0x1ffff000])
            start=rng.randrange(256)
            table=[DST+4*rng.randrange(1024) for _ in range(1024)]
            nodes=bytearray()
            for j in range(n):
                src=rng.randrange(start,1024)
                dst=DST+4*rng.randrange(1024)
                target=rng.randrange(start,1024)
                kind=rng.choice([[0,0,1],[4,5],[0,1,2,3,4,5,6,7]][group])
                if kind&4:
                    old=rng.getrandbits(32)
                elif kind&2:
                    old=rng.getrandbits(30)<<2
                elif kind&1:
                    old=((base>>2)+target)&0x3ffffff
                else:
                    old=(target-src)&0xffffffff
                new=rng.getrandbits(32)
                nodes.extend(struct.pack(">5I",SRC+4*src,dst,old,new,kind))
            data={SRC:bytes(4096)+struct.pack(">1024I",*table),DST:rng.randbytes(4096),DELTA:bytes(nodes)+bytes(20)}
            counts=check(machines,(SRC,base,start,n,DST),data,i<12)
            total=[a+b for a,b in zip(total,counts)]
        assert total[1]<total[0],total
        print("PASS patch",("local","special","mixed")[group],80,"tables, 12 measured C / PPC",total)


def main():
    with tempfile.TemporaryDirectory() as folder:
        tmp=Path(folder)
        setup(tmp)
        machines=[build(tmp,p,assembly="recompile_pass.S",flags=("-fwrapv",)) for p in (True,False)]
    rng=random.Random(338)
    edges(machines)
    scan(machines,rng)
    patch(machines,rng)


if __name__=="__main__":
    main()
