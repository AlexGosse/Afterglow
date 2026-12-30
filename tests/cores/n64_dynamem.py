"""Compare dyna_mem to the preserved Wii64 C handler on emulated Broadway.

Synthetic bus callbacks exercise faults, remapping, LL/SC and invalidation.
The reported counts include trace setup, bus callbacks and observations.
"""
from pathlib import Path
import random
import struct
import tempfile

from n64_dynawrap import CORE, PPC, build, sources
from nes_engine import DST, SRC, DELTA, invoke


def prepare(tmp):
    sources(tmp)
    wrapper = (PPC/"Wrappers.c").read_text()
    header = (PPC/"Wrappers.h").read_text()
    bus = (CORE/"gc_memory/memory.h").read_text()
    with (tmp/"types.h").open("a") as f:
        f.write("\n#include <stdint.h>\ntypedef uint32_t u32; typedef uint64_t u64;\n" +
                header[header.index("typedef enum { MEM_LW"):header.index("void dynarec(")] +
                header[header.index("unsigned int dyna_mem("):header.index("//cop0 macros")] +
                bus[bus.index("enum { MEM_READ_WORD"):bus.index("extern unsigned long SP_DMEM")] +
                bus[bus.index("extern unsigned long address"):bus.index("typedef struct _RDRAM_register")])
    (tmp/"routines.c").write_text('#include "types.h"\n' + wrapper[wrapper.rindex("#if defined(__powerpc__)"):])
    (tmp/"replay.c").write_text(r"""
#include "types.h"
unsigned long address,word;
unsigned char byte;
unsigned short hword;
unsigned long long dword;
void (**rwmem[65536])();
typedef struct {
    unsigned addr,type,hi,lo,pc,delay;
} Event;
typedef struct {
    unsigned result,pc,delay,skip,stop,ll,addr,w,b,h,hi,lo,pos;
} Snapshot;
typedef struct {
    Snapshot result[512];
    unsigned pos, fault, remap;
    Event records[8192];
} Trace;
_Static_assert(sizeof(Trace)<0x38000,"trace bounds");
#define trace ((Trace*)0x280020)
static void record(unsigned a, unsigned kind, unsigned hi, unsigned lo) {
    if(trace->pos >= 8192) __builtin_trap();
    Event *e=&trace->records[trace->pos++];
    e->addr=a; e->type=kind; e->hi=hi; e->lo=lo;
    e->pc=r4300.pc; e->delay=r4300.delay_slot;
}
void invalidate_func(unsigned a) {record(a,32,0,0);}
void invalidate_func_range(unsigned a,unsigned bytes) {
    for(unsigned i=0;i<bytes;i+=4) invalidate_func(a+i);
}
static void service(unsigned bus) {
    unsigned val=(address*0x81662135u)^0xa7c704b9u;
    unsigned hi=0,lo=0;
    switch(bus&7) {
    case 0: word=val; break;
    case 1: byte=val; break;
    case 2: hword=val; break;
    case 3: dword=((uint64_t)val<<32)|~val; break;
    case 4: lo=word; break;
    case 5: lo=byte; break;
    case 6: lo=hword; break;
    case 7: hi=dword>>32; lo=dword; break;
    }
    record(address,bus,hi,lo);
    if (trace->fault && !--trace->fault) {
        address=0;
        r4300.pc=0x80000180;
        r4300.llbit=0;
    } else if (trace->remap) {
        address ^= 0x10000;
    }
}
#define HANDLER(n) static void h##n(void) {service(n);}
HANDLER(0) HANDLER(1) HANDLER(2) HANDLER(3) HANDLER(4) HANDLER(5) HANDLER(6) HANDLER(7)
HANDLER(8) HANDLER(9) HANDLER(10) HANDLER(11) HANDLER(12) HANDLER(13) HANDLER(14) HANDLER(15)
static void (*even[])()={h0,h1,h2,h3,h4,h5,h6,h7};
static void (*odd[])()={h8,h9,h10,h11,h12,h13,h14,h15};
void replay(const unsigned *ops,unsigned n) {
    address=word=byte=hword=dword=0;
    rwmem[0]=even;
    for(unsigned j=0;j<32;j++) {
        r4300.fpr_single[j]=(float*)&r4300.fpr_data[(j*7)&31]+1;
        r4300.fpr_double[j]=(double*)&r4300.fpr_data[(j*3)&31];
    }
    for(unsigned i=0;i<n;i++) {
        unsigned a=*ops++, rt=*ops++, count=*ops++, type=*ops++;
        unsigned flags=*ops++, fault=*ops++;
        unsigned page=a>>16;
        rwmem[page]=page&1 ? odd : even;
        rwmem[page^1]=page&1 ? even : odd;
        rwmem[(page+1)&65535]=page&1 ? even : odd;
        trace->fault=fault; trace->remap=flags&4;
        r4300.noCheckInterrupt=(flags>>3)&1;
        if (flags&16) r4300.llbit=!!(flags&32);
        Snapshot *s=&trace->result[i];
        s->result=dyna_mem(a,rt,count,type,0x80001000+4*i,flags&1,flags&2);
        s->pc=r4300.pc; s->delay=r4300.delay_slot; s->skip=r4300.noCheckInterrupt;
        s->stop=r4300.stop; s->ll=r4300.llbit; s->addr=address; s->w=word;
        s->b=byte; s->h=hword; s->hi=dword>>32; s->lo=dword; s->pos=trace->pos;
    }
}
""")


def main():
    with tempfile.TemporaryDirectory() as path:
        tmp = Path(path)
        prepare(tmp)
        machines = [build(tmp, p, linker=("--defsym=r4300=0x2c0020",), assembly="dynamem.S")
                    for p in (True, False)]
    rng = random.Random(41023)
    total = 0

    def check(ops,label=None):
        nonlocal total
        assert len(ops)<=512
        data = b"".join(struct.pack(">6I",*args) for args in ops)
        cpu = bytearray(4096)
        for off in (8,424):
            cpu[off:off+256] = rng.randbytes(256)
        buffers = {SRC:data,DST:bytes(0x38000),DELTA:bytes(cpu)}
        out = [invoke(m,"replay",(SRC,len(ops)),buffers,bool(label)) for m in machines]
        for addr,lhs in out[0][0].items():
            rhs=out[1][0][addr]
            if lhs!=rhs:
                off=next(j for j,(a,b) in enumerate(zip(lhs,rhs)) if a!=b)
                raise AssertionError((total,hex(addr),off,ops[off//52] if off//52<len(ops) else None,
                                      lhs[off:off+16],rhs[off:off+16]))
        if label:
            print(label,"C/PPC instructions",out[0][1],out[1][1])
        total+=len(ops)

    for kind in range(26):
        for offset in range(8):
            check([(0x80001500+offset,13,1,kind,48,0)])
    bounds=[0,0x8000fffc,0x83efffff,0xa3f00000,0xa4040010,0x84900000,0x84900001,0xfffffffc]
    for trial in range(32):
        ops=[]
        for _ in range(256):
            kind=rng.randrange(25)
            addr=rng.choice(bounds+[rng.getrandbits(32) for _ in range(8)])
            count=rng.randrange(1,9)
            rt=rng.randrange(32-2*(count-1))
            ops.append((addr,rt,count,kind,rng.randrange(64),rng.choice([0,0,1,2,4])))
        check(ops)
    check([(0x80001000,12,1,k,0,0) for k in (9,20,20,9,20)]*32)
    check([(addr,8,1,k,0,0) for addr,k in
           [(0xa4040010,0),(0xa4040004,14),(0xa4600010,14),(0xa4400010,4)]]*100,
          "MMIO polling and stores")
    check([(0x8000fff0,8,8,k,rev,0) for k in (0,14,7,18,3,17,8,19) for rev in (0,2)]*12,
          "batched GPR and FPR")
    check([(0x80001000+offset,8,1,k,0,0) for offset in range(8)
           for k in (10,11,12,13,21,22,23,24)]*7,"unaligned merges")
    print("PASS",total,"dyna_mem operations")


if __name__ == "__main__":
    main()
