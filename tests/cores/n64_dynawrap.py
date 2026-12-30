"""Replay dynarec calls on emulated PPC with real C decode, tree and wrappers.

Interpreter/exception callbacks record entry state and model PC redirection.
Use fixed guest CPU and tree addresses so pointer-valued operands compare too.
"""
from pathlib import Path
import random
import struct
import tempfile

from n64_dynacache import CORE, CPU, PPC, TABLE, build, prepare
from nes_engine import DST, SRC, DELTA, invoke


def sources(tmp):
    prepare(tmp)
    head = (PPC/"Recompile.h").read_text()
    cpu = (CPU/"r4300.h").read_text()
    wrapper = (PPC/"Wrappers.c").read_text()
    decoder = (CPU/"recomp.c").read_text()
    with (tmp/"types.h").open("a") as f:
        f.write("""
typedef unsigned int uint, MIPS_instr;
#include "../gc_memory/tlb.h"
#include "recomp.h"
#define R4300_H
#include "interupt.h"
""" + head[head.index("typedef struct _PowerPC_block"):head.index("#define MAX_JUMPS")] +
        cpu[cpu.index("typedef struct {"):cpu.index("extern R4300")] + """
extern R4300 r4300;
#include "ppc/MIPS.h"
#include "Invalid_Code.h"
extern precomp_instr PC;
extern unsigned long op, count_per_op;
extern long src;
extern void (*interp_ops[64])(void);
#define Status r4300.reg_cop0[12]
#define Cause r4300.reg_cop0[13]
void exception_general(void);
void update_count(void);
void set_fpr_pointers(int);
void RecompCache_Free(unsigned);
unsigned decodeNInterpret(unsigned,unsigned,int);
unsigned dyna_cop0_status(unsigned,unsigned,unsigned,int);
int dyna_update_count(unsigned);
unsigned dyna_check_cop1_unusable(unsigned,int);
void invalidate_func(unsigned);
void invalidate_func_range(unsigned,unsigned);
""")
    (tmp/"decode.c").write_text('#include "types.h"\n' + decoder[decoder.index("long src;"):])
    guard = "#if defined(__powerpc__)"
    first = wrapper.rindex(guard, 0, wrapper.index("unsigned int dyna_cop0_status("))
    last = wrapper.index(guard, wrapper.index("void invalidate_func_range("))
    (tmp/"wrap.c").write_text('#include "types.h"\n' + wrapper[first:last])
    (tmp/"replay.c").write_text(r"""
#include "types.h"
unsigned long op, count_per_op;
unsigned interrupt_unsafe_state;
unsigned char *const invalid_code = (unsigned char *)0x400020;
PowerPC_block **block_table[1024];
static PowerPC_block *slots[1024];
typedef struct {
    unsigned alloc, released, freed, calls, hash, fp, checks, irq;
    unsigned log[512];
    PowerPC_block blocks[4];
    PowerPC_func funcs[256];
    PowerPC_func_node nodes[256];
} Cache;
#define cache ((Cache*)0x260020)
_Static_assert(sizeof(Cache)<16384,"cache size");
void *MetaCache_Alloc(unsigned n) {
    if (cache->alloc == 256) __builtin_trap();
    return &cache->nodes[cache->alloc++];
}
void MetaCache_Free(void *p) {cache->released ^= (unsigned)p;}
unsigned long virtual_to_physical_address(unsigned long a, int m) {__builtin_trap();}
void RecompCache_Free(unsigned addr) {
    PowerPC_block *b = block_at(addr >> 12);
    PowerPC_func *f = find_func(&b->funcs, addr);
    if (!f || cache->freed >= 512) __builtin_trap();
    cache->log[cache->freed++] = addr;
    remove_func(&b->funcs, f);
    if (!b->funcs) invalid_code[addr >> 12] = 1;
}
static void observe(unsigned n) {
    cache->calls++;
    cache->hash = 31*cache->hash + n + r4300.pc + r4300.delay_slot*37;
}
void exception_general(void) {observe(Cause); r4300.pc=0x80000180;}
void set_fpr_pointers(int v) {observe(v); cache->fp++;}
void update_count(void) {
    Count+= ((r4300.pc-r4300.last_pc)>>2)*count_per_op;
    r4300.last_pc=r4300.pc;
}
void check_interupt(void) {observe(Status); cache->checks++;}
void gen_interupt(void) {
    observe(interrupt_unsafe_state);
    cache->irq++;
    interrupt_unsafe_state ^= 2;
    r4300.pc=0x80000180;
}
static void normal(void) {observe(op); r4300.pc+=4;}
static void redirect(void) {observe(~op); r4300.pc=0x80000000;}
void (*interp_ops[64])(void);
typedef struct {
    precomp_instr operands;
    unsigned instr, raw, result, pc, delay, skip, count, cause, status, unsafe;
} Snapshot;
#define snapshots ((Snapshot *)0x280020)
_Static_assert(sizeof(Snapshot)<=64,"snapshot size");
void replay(const unsigned *trace, unsigned n) {
    interrupt_unsafe_state=2;
    count_per_op=2;
    for(unsigned j=0;j<64;j++) interp_ops[j]=j%5 ? normal : redirect;
    for(unsigned i=0;i<n;i++) {
        unsigned type=*trace++, a=*trace++, b=*trace++, c=*trace++, d=*trace++;
        Snapshot *s=snapshots+i;
        r4300.noCheckInterrupt=i&1;
        switch(type) {
        case 0: s->result=decodeNInterpret(a,b,c); break;
        case 1: s->result=dyna_cop0_status(a,b,c,d); break;
        case 2: s->result=dyna_check_cop1_unusable(a,b); break;
        case 3: count_per_op=b; s->result=dyna_update_count(a); break;
        case 4: Count=a; r4300.next_interrupt=b; interrupt_unsafe_state=c; break;
        case 5: {
            PowerPC_block *block=&cache->blocks[c];
            block_table[a>>22]=slots;
            block_at(a>>12)=block;
            invalid_code[a>>12]=0;
            PowerPC_func *func=&cache->funcs[cache->alloc];
            func->start_addr=a;
            func->end_addr=a+b;
            insert_func(&block->funcs,func);
            break;
        }
        case 6: invalidate_func_range(a,b); break;
        case 7: invalidate_func(a); break;
        }
        s->operands=PC; s->instr=op; s->raw=src; s->pc=r4300.pc;
        s->delay=r4300.delay_slot; s->skip=r4300.noCheckInterrupt;
        s->count=Count; s->cause=Cause; s->status=Status; s->unsafe=interrupt_unsafe_state;
    }
}
""")


def main():
    with tempfile.TemporaryDirectory() as path:
        tmp = Path(path)
        sources(tmp)
        machines = [build(tmp, p, (tmp/"decode.c",tmp/"wrap.c",CORE/"dynawrap.S"),
                          ("--defsym=r4300=0x2c0020","--defsym=PC=0x2c1020")) for p in (True,False)]
    rng = random.Random(7432)
    total = 0

    def check(ops, label=None):
        nonlocal total
        assert len(ops) <= 1024
        data = b"".join(struct.pack(">5I", *args, *([0]*(5-len(args)))) for args in ops)
        buffers = {SRC:data, DST:bytes(64*len(ops)), DELTA:bytes(4096)+b"\xcd"*16,
                   0x260020:bytes(16384), TABLE:b"\x01"*(1<<20)}
        out = [invoke(m,"replay",(SRC,len(ops)),buffers,bool(label)) for m in machines]
        for addr,lhs in out[0][0].items():
            rhs = out[1][0][addr]
            if lhs != rhs:
                off = next(j for j,(a,b) in enumerate(zip(lhs,rhs)) if a != b)
                raise AssertionError((total,hex(addr),off,ops[off//56] if addr==DST else None,
                                      lhs[off:off+12],rhs[off:off+12]))
        if label:
            print(label,"C/PPC instructions",out[0][1],out[1][1])
        total += len(ops)

    def decode(words):
        return [(0,w,0x80001000+i*4,i&1) for i,w in enumerate(words)]

    for opcode in (0,1,16,17):
        for first in (0,16):
            check(decode([(opcode<<26)|(i<<21)|(((j if opcode==1 else rng.getrandbits(5))&31)<<16)|
                          (rng.getrandbits(10)<<6)|j for i in range(first,first+16) for j in range(64)]))
    check(decode([rng.getrandbits(32) for _ in range(1024)]))
    check(decode([0x40026000,0x40826000,0x46220802,0x0043001c,0x04410002,0x8c620010,
                  0x4442f800,0x42000018]*96),"interpreter handoff")
    ops = []
    for i in range(200):
        pc = rng.choice([0xfffffffc,0x80001000,rng.getrandbits(32)])
        ops.extend([(4,rng.getrandbits(32),rng.getrandbits(32),rng.getrandbits(32)),
                    (3,pc,i%4),(1,pc,rng.getrandbits(32),rng.getrandbits(32),i%2),(2,pc,i%2)])
    check(ops)
    for base in (0x803fe000,0x80001000):
        ops = []
        for page in range(4):
            order = list(range(64))
            rng.shuffle(order)
            ops.extend((5,base+4096*page+64*idx,24,page) for idx in order)
        for i in range(512):
            addr = base+rng.randrange(-16,16400)
            ops.append((6 if i%3 else 7, addr, rng.choice([0,1,2,4,8,16,32,64])))
        check(ops,"compiled-page stores" if base==0x803fe000 else None)
        ops.extend([(6,base-3,16400),(6,base,16384)])
        check(ops,"cross-page stress" if base==0x803fe000 else None)
    for trial in range(16):
        base = rng.choice([0, 0xffffe000, 0x7fffe000, 0xa0000000])
        ops = []
        for page in range(4):
            order = list(range(64))
            rng.shuffle(order)
            for idx in order:
                addr = (base + 4096*page + 64*idx + 4*rng.randrange(8)) & 0xffffffff
                ops.append((5,addr,4*rng.randrange(1,9),page))
        for _ in range(160):
            ops.append((6,(base+rng.randrange(16384)) & 0xffffffff,rng.randrange(1,385)))
        check(ops)
    print("PASS",total,"dynarec calls and setup operations")


if __name__ == "__main__":
    main()
