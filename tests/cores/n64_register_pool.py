"""Compare Wii64's portable register allocator with native PPC block traces.
The real GEN_* macros emit into a guarded instruction log. No guest ROM needed.
"""
from pathlib import Path
import random
import struct
import tempfile
from n64_dynacache import build, PPC, CPU, CORE
from nes_engine import invoke, SRC, DST, DELTA
from unicorn.ppc_const import UC_PPC_REG_MSR


def setup(tmp):
    c=(PPC/"Register-Cache.c").read_text()
    w=(PPC/"Wrappers.h").read_text()
    compiler=(PPC/"Recompile.c").read_text()
    h=(CPU/"r4300.h").read_text()
    (tmp/"routines.c").write_text("""
#include <stddef.h>
#include "ppc/Register-Cache.h"
#include "ppc/MIPS-to-PPC.h"
#define _BIG_ENDIAN 1
#define memcpy __builtin_memcpy
""" + w[w.index("#define DYNAREG_R4300"):w.index("extern unsigned int fpr_odd_base;")] +
    h[h.index("typedef struct {"):h.index("long          fcr0")]+"} R4300;\n"+
    c[c.index("#if defined(__powerpc__)"):])
    (tmp/"replay.c").write_text("""
#include "ppc/Register-Cache.h"
void *memcpy(void *to,const void *from,unsigned n) {
    for (unsigned i=0;i<n;i+=4) *(volatile unsigned*)((char*)to+i)=*(const unsigned*)((const char*)from+i);
    return to;
}
#define _BIG_ENDIAN 1
typedef unsigned PowerPC_instr;
static unsigned *ppc_dst, code_length;
""" + compiler[compiler.index("void set_next_dst("):compiler.index("// Adjusts the code_addr for the current instruction")] + """
void replay(const unsigned *ops, unsigned n){
    RegCacheState *states=(RegCacheState*)0x2c0020;
    unsigned *out=(unsigned*)0x280020;
    ppc_dst=out+4096;
    code_length=0;
    if (ops[0]==21){
        // Isolate code generation from the synthetic memcpy in this harness.
        for(unsigned i=0;i<n;++i){
            emitFlushOf(states);
            emitReloadOf(states+1);
        }
        *out++=(unsigned)ppc_dst;
        *out=code_length;
        return;
    }
    if (ops[0]==22){
        restoreRegisters(states);
        snapshotRegisters(states+2);
        return;
    }
    restoreRegisters(states);
    invalidateRegisters();
    for (unsigned i=0;i<n;++i){
        unsigned k=*ops++,a=*ops++,b=*ops++;
        RegMapping pair;
        int t;
        switch(k){
        case 0:*out++=mapRegister(a);break;
        case 1:*out++=mapRegisterNew(a);break;
        case 2:*out++=mapRegisterNewUnsigned(a);break;
        case 3:pair=mapRegister64(a);*out++=pair.hi;*out++=pair.lo;break;
        case 4:pair=mapRegister64New(a);*out++=pair.hi;*out++=pair.lo;break;
        case 5:*out++=mapFPR(a,b);break;
        case 6:*out++=mapFPRNew(a,b);break;
        case 7:flushRegister(a);break;
        case 8:flushFPR(a);break;
        case 9:invalidateRegister(a);break;
        case 10:invalidateFPR(a);break;
        case 11:flushRegisters();break;
        case 12:invalidateRegisters();break;
        case 13:clearRegisterConstants();break;
        case 14:*out++=mapConstantNew(a,1,b&1);setRegisterConstant(a,b);break;
        case 15:t=mapRegisterTemp();*out++=t;unmapRegisterTemp(t);break;
        case 16:t=mapFPRTemp();*out++=t;unmapFPRTemp(t);break;
        case 17:snapshotRegisters(states+1);break;
        case 18:restoreRegisters(states+1);break;
        case 19:emitFlushOf(states+1);emitReloadOf(states+1);break;
        case 24: {
            pair=mapConstant64New(a,1);
            *out++=pair.hi;
            *out++=pair.lo;
            setRegisterConstant64(a,((unsigned long long)b<<32)|(~b));
            break;
        }
        case 25: {
            unsigned long long c=getRegisterConstant64(a);
            *out++=c>>32;
            *out++=c;
            *out++=getRegisterConstant(a);
            *out++=getRegisterMapping(a);
            *out++=isRegisterConstant(a);
            break;
        }
        case 26:{
            const unsigned char *v=(const unsigned char*)getVolatileAvailableRegs();
            unsigned mask=0;
            for(int i=0;i<10;++i) mask=(mask<<1)|v[i];
            *out++=mask;
            break;
        }
        case 23: {
            int base=0x12345678;
            *out++=fprOffset(a,b,&base);
            *out++=base;
            genFprAddress((i*13)&31,a,b);
            break;
        }
        case 20: {
            RegCacheState *s=states+1;
            snapshotRegisters(s);
            for(unsigned j=0;j<32;++j)
                s->availableRegs[j]=s->availableFPRs[j]=j==a ? b : 0;
            if(a==32){
                // Equal ages must evict the first mapped register. GPR
                // zero is unavailable even if a snapshot says otherwise.
                s->regMap[0].map.lo=19;
                s->regMap[1].map.lo=6;
                s->regMap[33].map.lo=7;
                s->fprMap[0].map=8;
                s->fprMap[31].map=9;
                s->regMap[0].lru=0x80000000u;
                s->regMap[1].lru=s->regMap[33].lru=(int)b;
                s->fprMap[0].lru=s->fprMap[31].lru=(int)b;
            }
            restoreRegisters(s);
            *out++=mapRegisterTemp();
            *out++=mapFPRTemp();
            break;
        }
        }
    }
    snapshotRegisters(states+2);
    *out++=(unsigned)ppc_dst;
    *out=code_length;
}
""")


def workload(rng,group):
    ops=[]
    def op(k,a=0,b=0):
        ops.append((k,a,b))
    for block in range(8):
        if group==0:
            for i in range(24):
                op(0,rng.randrange(1,31))
                op(0,rng.randrange(1,31))
                op(rng.choice([1,2,4]),rng.randrange(1,34))
        elif group==1:
            for i in range(24):
                op(5,rng.randrange(32),rng.randrange(2))
                op(6,rng.randrange(32),rng.randrange(2))
                op(rng.choice([5,6,8,10,16]),rng.randrange(32),rng.randrange(2))
        elif group==2:
            for i in range(20):
                op(0,1+i%4)
                op(1,1+(i+1)%4)
                if i%4==0:
                    op(11)
        else:
            for i in range(60):
                k=rng.choice([0,0,1,2,3,4,5,6,7,8,9,10,13,14,15,16])
                op(k,rng.randrange(32),rng.getrandbits(32) if k==14 else rng.randrange(2))
            if block==3:
                op(17)
                op(11)
                op(18)
                op(19)
        op(11 if block%3 else 12)
        op(13)
    return ops


def spill_tests(machines):
    rng=random.Random(2742)
    for workload in ("empty","fastmem","full"):
        tally=[0,0]
        for trial in range(72):
            states=bytearray(rng.randbytes(5200))
            for base in (0,1672):
                gprs=set(rng.sample(range(1,34),{"empty":0,"fastmem":7,"full":33}[workload]))
                fprs=set(rng.sample(range(32),{"empty":0,"fastmem":5,"full":32}[workload]))
                for i in range(34):
                    lo=rng.randrange(32) if i in gprs else -1
                    hi=rng.randrange(32) if lo>=0 and trial%3==0 else -1
                    struct.pack_into(">iiii",states,base+32*i,hi,lo,trial%2,int((trial+i)%4!=0))
                for i in range(32):
                    reg=rng.randrange(32) if i in fprs else -1
                    struct.pack_into(">iii",states,base+1124+16*i,reg,trial%2,int((trial+i)%3!=0))
            data={SRC:struct.pack(">I",21),DST:bytes(65536),DELTA:bytes(states)}
            for k,m in enumerate(machines):
                y,steps=invoke(m,"replay",(SRC,16),data,trial<12)
                tally[k]+=steps
                if not k:
                    reference=y
                else:
                    assert reference==y,(workload,trial)
                end,count=struct.unpack_from(">II",y[DST])
                assert end==DST+16384+4*count and y[DELTA]==data[DELTA]
            data[SRC]=struct.pack(">I",22)
            for m in machines:
                out,_=invoke(m,"replay",(SRC,1),data,False)
                assert out[DELTA][3344:5016]==states[:1672]
        print("PASS",workload,"72 snapshot and code pairs, 12 measured x16 C / PPC",tally)
        assert tally[1]<tally[0],tally


def mapping_checks(machines):
    for label,ops in (
        ("GPR reuse",[(k,1+i%6,0) for i in range(192) for k in (0,1,0,2)]),
        ("GPR signed/unsigned expansion",[(k,i%34,0) for i in range(128) for k in (1,3,2,3,7)]),
        ("GPR 64-bit saturation",[(k,1+i%33,0) for i in range(200) for k in (4,26,3)]),
        ("GPR constants",[(k,i%34,(i*0x9e3779b9)&0xffffffff) for i in range(80)
                           for k in (14,25,24,25,7,25,9,25)]),
        ("GPR temporary",[(15,0,0)]*512),
        ("FPR addresses",[(23,i,d) for d in [0,1] for i in range(32)]*8),
        ("paired modes",[(k,i,d) for i in range(32) for d in [0,1,0,1]
                         for k in [6,5,5,8,5,10]]),
        ("temporary",[(16,0,0)]*512),
        ("reuse",[(k,2*(i%4),1) for i in range(192) for k in [6,5,5]]),
        ("double spills",[(6,i%32,1) for i in range(512)])):
        data={SRC:b"".join(struct.pack(">III",*op) for op in ops),DST:bytes(65536),DELTA:bytes(5200)}
        counts=[]
        for machine in machines:
            out,steps=invoke(machine,"replay",(SRC,len(ops)),data,True)
            if counts:
                assert ref==out,label
            else:
                ref=out
            # Remove the snapshot and test setup overhead from this comparison.
            baseline={**data,SRC:bytes(12)}
            _,setup=invoke(machine,"replay",(SRC,0),baseline,True)
            counts.append(steps-setup)
        assert counts[1]<counts[0],(label,counts)
        print("PASS",label,len(ops),"operations, C / PPC excluding setup",counts)


def main():
    with tempfile.TemporaryDirectory() as folder:
        tmp=Path(folder)
        setup(tmp)
        machines=[build(tmp,p,assembly="register_pool.S",extra=(CORE/"register_fp.S",CORE/"register_gpr.S")) for p in (True,False)]
    for cpu,_ in machines:
        cpu.reg_write(UC_PPC_REG_MSR,cpu.reg_read(UC_PPC_REG_MSR)|0x2000)
    mapping_checks(machines)
    spill_tests(machines)
    for pos in range(33):
        for value in (1,0x80,0xff,0x80000001):
            data={SRC:struct.pack(">III",20,pos,value),DST:bytes(65536),DELTA:bytes(5200)}
            a,b=[invoke(m,"replay",(SRC,1),data,False)[0] for m in machines]
            assert a==b
            assert struct.unpack(">II",a[DST][:8])==((pos,pos) if pos<16 else (0xffffffff,pos) if pos<32 else (6,8))
    print("PASS 132 byte-order, reservation and LRU tie checks")
    rng=random.Random(4300)
    for group in range(4):
        tally=[0,0]
        for trial in range(40):
            ops=workload(rng,group)
            data={SRC:b"".join(struct.pack(">III",*op) for op in ops),DST:bytes(65536),DELTA:bytes(5200)}
            for k,machine in enumerate(machines):
                result,count=invoke(machine,"replay",(SRC,len(ops)),data,trial<6)
                tally[k]+=count
                if not k:
                    ref=result
                    continue
                for addr,x in ref.items():
                    y=result[addr]
                    if x!=y:
                        j=next(i for i,v in enumerate(y) if x[i]!=v)
                        raise AssertionError((group,trial,hex(addr),j,x[j:j+8],y[j:j+8]))
        assert tally[1]<tally[0],tally
        print("PASS",("integer pressure","FP pressure","short blocks","mixed")[group],"40 traces, 6 measured C / PPC",tally)


if __name__=="__main__":
    main()
