"""Replay the Wii64 dispatcher against the original C and inline PPC handoff.

Use synthetic PPC blocks that return via blr/blrl like emitted code, real page
alias logic and function trees, and modeled allocation, compilation and IRQs.
Instruction counts include both dispatch and the surrounding modeled workload.
"""
from pathlib import Path
import random
import struct
import tempfile

from n64_dynawrap import CORE, PPC, build, sources
from n64_dynacache import TABLE
from nes_engine import DST, SRC, DELTA, invoke


def prepare(tmp):
    sources(tmp)
    wrappers = (PPC/"Wrappers.c").read_text()
    header = (PPC/"Wrappers.h").read_text()
    with (tmp/"types.h").open("a") as f:
        f.write(header[header.index("#define DYNAREG_R4300"):header.index("typedef enum { MEM_LW")]+"""
#define calloc N64_Calloc
typedef unsigned u32;
extern unsigned long *rdram;
extern unsigned int ag_resume_pc, ag_unpinned;
void *N64_Calloc(unsigned,unsigned);
void release(int);
void init_block(PowerPC_block*);
void invalidate_block(PowerPC_block*, int);
MIPS_instr *fast_mem_access(unsigned);
PowerPC_func *recompile_block(PowerPC_block*,unsigned);
void RecompCache_Update(PowerPC_func*);
void RecompCache_Link(PowerPC_func*,PowerPC_instr*,PowerPC_func*,PowerPC_instr*);
void dynarec(unsigned);
void ag_forget_entries(void);
#define WIDE_BIT(reg) ((reg)<32 ? 1u<<(reg) : 1u)
extern unsigned ag_wide_regs, ag_wide_wanted;
void *memset(void*,int,unsigned);
void ag_upper_halves(void);
unsigned ag_find_wide(void);
void ag_widen_regs(unsigned);
void ag_registers_in(void);
""")
    begin = wrappers.index("#if defined(__powerpc__)")
    end = wrappers.index("#if defined(__powerpc__)", begin+1)
    # Clang names the entire register containing GCC's "ca" carry clobber.
    (tmp/"loop.c").write_text('#include "types.h"\n'+wrappers[begin:end].replace('"ca"','"xer"'))
    (tmp/"guest.S").write_text(r"""
    .text
    .globl guest0,guest1,guest2,guest3,linksite
guest0: li 3,0
    b 1f
guest1: li 3,1
    b 1f
guest2: li 3,2
    b 1f
guest3: li 3,3
    // Like a block with one call to C, which gets the clock register, and
    // that leaves with the clock for the next PC or through ag_return. After
    // a PC change by C code the dispatcher must not look at the clock.
1:  mr 4,27
    mr 5,28
    mr 6,29
    mr 7,30
    mr 8,31
    mr 9,17
    lis 11,pins@ha
    addi 11,11,pins@l
    .set i,0
    .irp r,19,20,21,22,26
    stw \r,i(11)
    .set i,i+4
    .endr
    bl step
    .irp r,19,20,21,22,26           // translated code changes them
    addi \r,\r,77
    .endr
    lwz 0,12(1)
    lis 4,tailfunc@ha
    lwz 30,tailfunc@l(4)
    lis 5,left@ha
    mtlr 0
    andi. 4,3,1
    clrrwi 3,3,2
    addi 5,5,left@l
    lwz 17,0(5)
    bne linksite
    lwz 6,4(5)
    cmpwi 6,0
    beqlr
    lwz 4,8(5)
    lis 17,0x1234
    lis 30,0x1234
    b ag_return
linksite:
    blrl
    trap
""")
    (tmp/"replay.c").write_text(r"""
#include "types.h"
extern PowerPC_instr guest0[], guest1[], guest2[], guest3[], linksite[];
static PowerPC_instr *const targets[]={guest0,guest1,guest2,guest3};
unsigned long *rdram;
unsigned long count_per_op=2, ram_size=0x400000;
unsigned int fpr_odd_base;
unsigned char *const invalid_code=(unsigned char*)0x400020;
PowerPC_block **block_table[1024];
static PowerPC_block *slots[1024];
PowerPC_func *tailfunc;
// For the guest: the clock for the next PC, whether to use ag_return, and its r4.
struct { unsigned clock,jump,due; } left;
static unsigned returns,expected,regs;
// What the guest found in the registers of pins.inc, and what should be there
unsigned pins[5];
static unsigned pinned[5];
static const unsigned char guests[5]={5,4,2,31,29};
unsigned ag_wide_regs, ag_wide_wanted;
void *memset(void *to,int c,unsigned n){
    for(unsigned i=0;i<n;i+=4) *(volatile unsigned*)((char*)to+i)=c*0x01010101u;
    return to;
}
static const unsigned *trace;
static unsigned remain;
typedef struct {
    unsigned events,alloc,meta,retry,overflow,link,irq,compile,dirty,fault;
    unsigned log[24576];
    PowerPC_block blocks[32];
    PowerPC_func_node nodes[512];
    PowerPC_func funcs[512];
    PowerPC_instr *entries[512][4];
} State;
_Static_assert(sizeof(State)<0x38000,"state fits");
#define state ((State*)0x280020)
static void record(unsigned a,unsigned b) {
    unsigned i=state->events;
    if(i>=24576)__builtin_trap();
    state->log[i]=a;
    state->log[i+1]=b;
    state->events=i+2;
}
void *MetaCache_Alloc(unsigned size){
    if(state->meta==512)__builtin_trap();
    return state->nodes + state->meta++;
}
void MetaCache_Free(void *ptr){record(18,0);}
unsigned long virtual_to_physical_address(unsigned long a,int mode){
    record(10,a);
    if(mode!=2)__builtin_trap();
    if(a==0x1000) {
        state->fault++;
        r4300.pc=0x80004180;
        return 0;
    }
    return 0x80000000|a;
}
void *N64_Calloc(unsigned n,unsigned size){
    if(n!=1||size!=sizeof(PowerPC_block)||state->alloc==32)__builtin_trap();
    if(state->retry) return 0;
    return state->blocks + state->alloc++;
}
void release(int n){state->retry=0;record(11,n);}
void block_set(unsigned long page,PowerPC_block *b){
    block_at(page)=b;
    record(12,page);
}
void init_block(PowerPC_block *b){
    invalid_code[b->start_address>>12]=0;
    unsigned physical=b->start_address|0x80000000;
    invalid_code[physical>>12]=0;
    invalid_code[(physical^0x20000000)>>12]=0;
    record(13,b->start_address);
}
void invalidate_block(PowerPC_block *b,int deinit){
    if(deinit)__builtin_trap();
    state->dirty++;
    // The dispatcher must forget the page even when nothing is reported.
    if (tailfunc && (state->dirty&1)) note_freed_func(tailfunc);
    b->funcs=0;
    init_block(b);
}
MIPS_instr *fast_mem_access(unsigned a){
    record(14,a);
    return (MIPS_instr*)(a|0x80000000);
}
PowerPC_func *recompile_block(PowerPC_block *b,unsigned a){
    unsigned i=state->compile++;
    PowerPC_func *f=find_func(&b->funcs,a);
    if(!f){
        f=&state->funcs[i];
        f->start_addr=a&~15;
        f->end_addr=f->start_addr+16;
        f->code_addr=state->entries[i];
        insert_func(&b->funcs,f);
    }
    // Some of the others can only be entered after an interrupt.
    else if(f->code_addr[(a&15)>>2] && !((unsigned)f->code_addr[(a&15)>>2]&1))__builtin_trap();
    if(f==&state->funcs[i]) for(unsigned j=0;j<4;j++)
        if((a>>4^a>>6^j)&1) f->code_addr[j]=(PowerPC_instr*)((unsigned)targets[j]|1);
    f->code_addr[(a&15)>>2]=targets[(a&15)>>2];
    f->lru=r4300.nextLRU-1;
    record(15,(unsigned)b->mips_code);
    return f;
}
void RecompCache_Update(PowerPC_func *f){
    f->lru=r4300.nextLRU++;
    if(!r4300.nextLRU||r4300.nextLRU>0x80000000){
        state->overflow++;
        r4300.nextLRU=32;
    }
}
void RecompCache_Link(PowerPC_func *src,PowerPC_instr *site,PowerPC_func *dst,PowerPC_instr *target){
    if(site!=linksite)__builtin_trap();
    state->link++;
    record(src->start_addr,dst->start_addr);
    record(16,target==guest0 ? 0 : target==guest1 ? 1 : target==guest2 ? 2 : 3);
}
void gen_interupt(void){
    state->irq++;
    record(17,r4300.pc);
    // Without an exception the guest goes on where it was.
    if(state->irq&1) r4300.pc=0x80004180;
    r4300.next_interrupt=Count+0x10000;
}
unsigned step(unsigned entry, unsigned odd, R4300 *cpu, unsigned long *ram, PowerPC_func *f,unsigned zero,unsigned clock){
    if(!remain || odd!=fpr_odd_base || cpu!=&r4300 || ram!=rdram || zero)__builtin_trap();
    unsigned pc=r4300.pc;
    if(pc==0xdead0000){
        // The fast way says nothing about where it went, the code knows.
        pc=expected;
        f=find_func(&block_at(pc>>12)->funcs,pc);
        if(!f || f->code_addr[(pc&15)>>2]!=targets[entry])__builtin_trap();     // not one of those with a 1
    }
    if(regs){
        // Translated code only keeps the lower halves of some registers.
        if(ag_wide_regs!=((regs!=3)<<5|(regs&1)<<31|1))__builtin_trap();
        ((unsigned*)&r4300.gpr[7])[0]=clock;
    }
    for(unsigned i=0;i<5;i++) if(!(ag_wide_regs>>guests[i]&1)){
        if(pins[i]!=pinned[i])__builtin_trap();
        pinned[i]+=77;
    }
    if(returns && !state->overflow && r4300.nextLRU-f->lru>1)__builtin_trap();
    Count=clock+r4300.next_interrupt+((pc&0xfff)>>2)*count_per_op;
    r4300.last_pc=pc;
    record(f->start_addr,entry);
    record(pc,Count);
    unsigned next=*trace++, flags=*trace++;
    tailfunc=flags&128 ? state->funcs : f;
    if(flags&2) note_freed_func(tailfunc);
    if(flags&256) {
        // Free the next function in place, as a store into its code does.
        PowerPC_block *b=block_at(next>>12);
        PowerPC_func *gone=b ? find_func(&b->funcs,next) : 0;
        if(gone) {
            note_freed_func(gone);
            remove_func(&b->funcs,gone);
        }
    }
    if(flags&4) {
        invalid_code[next>>12]=1;
#ifndef AFTERGLOW_PORTABLE
        ag_forget_entries();
#endif
    }
    if(flags&8) r4300.noCheckInterrupt=1;
    if(flags&16) r4300.next_interrupt=Count;
    if(flags&32) fpr_odd_base ^= 12;
    if(flags&64) rdram+=1;
    if(flags&512) ag_resume_pc=next;    // ERET
    if(!--remain) r4300.stop=1;
    Count+=2;
    left.due=Count-r4300.next_interrupt;
    left.clock=r4300.noCheckInterrupt ? 0x12345678 : left.due-((next&0xfff)>>2)*count_per_op;
    // Registers with something else in them, a changed PC and a stop need the dispatcher.
    left.jump=returns && !(flags&(1|8|32|64)) && remain;
    if(left.jump) r4300.pc=0xdead0000;
    expected=next;
    return next|(flags&1);
}
void replay(const unsigned *ops,unsigned n,unsigned lru,unsigned retry){
    for(unsigned i=0;i<1024;i++){slots[i]=0;block_table[i]=slots;}
    state->retry=retry&1;
    returns=retry>>1&1;
    regs=retry>>2;
    ag_wide_regs=0;
    for(unsigned i=1;i<32;i++) r4300.gpr[i]=(int)(0x12345678*i);
    r4300.hi=r4300.lo=-5;
    if(regs){ if(regs!=3) r4300.gpr[5]=0x123456789ll; if(regs&1) r4300.gpr[31]=0x80000000ll; r4300.lo=1ll<<32; }
    for(unsigned i=0;i<5;i++) pinned[i]=(unsigned)r4300.gpr[guests[i]];
    remain=n; trace=ops;
    r4300.stop=n==0;
    r4300.nextLRU=lru;
    r4300.next_interrupt=0x10000;
    fpr_odd_base=0x1020;
    rdram=(unsigned long*)0x100000;
    tailfunc=0;
#ifndef AFTERGLOW_PORTABLE
    ag_forget_entries();    // as init_blocks() does
#endif
    dynarec(0x80004000);
    if(remain || (long long)r4300.gpr[7]!=(int)(0x12345678*7) || (regs && regs!=3 && r4300.gpr[5]!=0x123456789ll))__builtin_trap();
    for(unsigned i=0;i<5;i++) if((unsigned)r4300.gpr[guests[i]]!=pinned[i])__builtin_trap();
    if(returns) {
        // Stamps are coarser on the fast way, step() checks them.
        r4300.nextLRU=state->overflow=0;
        for(unsigned i=0;i<state->compile;i++) state->funcs[i].lru=0;
    }
    // Different ELF layouts relocate the synthetic guest functions.
    for(unsigned i=0;i<state->compile;i++)
        for(unsigned j=0;j<4;j++) if(state->entries[i][j])
            state->entries[i][j]=(PowerPC_instr*)(j+1);
}
""")


def main():
    with tempfile.TemporaryDirectory() as folder:
        tmp=Path(folder)
        prepare(tmp)
        # Calls that guest_clock.S would make, but not from here.
        symbols=["--defsym=r4300=0x2c0020"]+[f"--defsym={n}=0" for n in ("ag_plain_registers",
            "dyna_mem","decodeNInterpret","dyna_cop0_status","dyna_check_cop1_unusable","check_interupt")]
        def compile_loop(portable):
            return build(tmp,portable,(tmp/"loop.c",tmp/"guest.S",CORE/"dispatch.S",CORE/"guest_clock.S"),
                         symbols,flags=("-DUSE_RECOMP_CACHE",))
        machines=[compile_loop(True),compile_loop(False)]
        # Previous state of the branch used the C loop with the assembly cache.
        for file in ("routines.c","cache.S"):
            src=tmp/file
            content=(CORE/"dynacache.S").read_text() if file=="cache.S" else src.read_text()
            src.write_text("#undef AFTERGLOW_PORTABLE\n"+content)
        machines.insert(1,build(tmp,True,(tmp/"loop.c",tmp/"guest.S",tmp/"cache.S",CORE/"guest_clock.S"),
                                symbols,assembly="dispatch.S",
                                flags=("-DUSE_RECOMP_CACHE",)))
    total=0

    def check(ops,lru=0,retry=0,label=None):
        nonlocal total
        data=b"".join(struct.pack(">II",*op) for op in ops)
        buffers={SRC:data,DST:bytes(0x38000),DELTA:bytes(4096),TABLE:bytes(1<<20)}
        out=[invoke(m,"replay",(SRC,len(ops),lru,retry),buffers,bool(label)) for m in machines]
        for other,_ in out[1:]:
            for addr,lhs in out[0][0].items():
                rhs=other[addr]
                if lhs!=rhs:
                    off=next(j for j,(a,b) in enumerate(zip(lhs,rhs)) if a!=b)
                    raise AssertionError((total,hex(addr),off,lhs[off:off+20],rhs[off:off+20]))
        if label:
            print(label,"C/previous/PPC instructions",*(m[1] for m in out),
                  "event counters",struct.unpack_from(">10I",out[0][0][DST]))
        total+=len(ops)

    check([])
    for lru in (0,0x7fffffff,0x80000000,0xffffffff):
        check([(0x80004000,1)]*8,lru,1)
    # A plain return to a recent entry has to notice the same limits.
    for lru in (0x7ffffff8,0xfffffff8):
        check([(0x80004000+4*(i%4),0) for i in range(32)],lru)
    check([(0x80004000+4*(i%8),i%2) for i in range(1024)],label="warm dispatch")
    check([(0xa0007000+4*(i%4),5 if i%13==0 else 1) for i in range(320)],label="uncached alias")
    # 24 functions of one page, called in an order links cannot serve.
    far=random.Random(64)
    check([(0x80004000+16*far.randrange(24)+4*far.randrange(4),0) for i in range(1500)],
          label="returns")
    # Distinct pages share the slots of the table of recent entries.
    check([(0x80004000+0x1000*far.randrange(6)+4*far.randrange(8),0) for i in range(1500)],
          label="shared slots")
    check([(0x80004000+4*far.randrange(32),256 if i%5==0 else 0) for i in range(900)],
          label="freed functions")
    rng=random.Random(808)
    for trial in range(32):
        ops=[]
        for i in range(384):
            address=rng.choice([0x80004000,0x80005000,0x6000])+4*rng.randrange(24)
            flags=rng.randrange(1024) if not i%7 else rng.randrange(2)
            ops.append((0x1000 if i%41==0 else address,flags))
        check(ops,0x7ffffff0,1,"mixed dispatch" if trial==0 else None)
    # The same through ag_return, which goes straight to recent entries. Without
    # the dispatcher nothing clears the list of freed functions, so links are
    # only tried where nothing is freed.
    check([(0x80004000+16*far.randrange(24)+4*far.randrange(4),0) for i in range(1500)],0,2,"fast returns")
    check([(0x80004000+0x1000*far.randrange(6)+4*far.randrange(8),0) for i in range(1500)],0,2,"fast, shared slots")
    for trial in range(48):
        ops=[]
        allowed=(0,1,4,8,16,32,64,512) if trial%2 else (0,2,4,8,16,32,64,128,256,512)
        for i in range(384):
            address=rng.choice([0x80004000,0x80005000,0xa0004000,0x6000])+4*rng.randrange(24)
            flags=rng.choice(allowed)|rng.choice(allowed) if not i%7 else trial%2 and not i%5
            ops.append((0x1000 if i%41==0 else address,int(flags)))
        check(ops,rng.choice([0,0x7ffffff0,0xfffffff0]),2+trial%3//2,"fast, mixed" if trial==0 else None)
    # Registers that already hold more than 32 bits, as after loading a state.
    for way in (4,6,8,10,12,14):
        check([(0x80004000+4*(i%16),0) for i in range(64)],0,way)
    print("PASS",total,"guest block returns")


if __name__=="__main__":
    main()
