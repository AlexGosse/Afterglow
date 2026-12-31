"""Compare MIPS ALU conversion and emitted words with both register allocators."""
from pathlib import Path
import random
import struct
import tempfile
from unicorn.ppc_const import UC_PPC_REG_MSR
from nes_engine import invoke, SRC, DST, DELTA
from n64_register_pool import setup, CORE, PPC, build


OPS="ADDIU ADDI ANDI ORI XORI LUI SLL SRL SRA SLLV SRLV SRAV ADDU ADD SUBU SUB AND OR XOR NOR DADDIU DADDI DADD DADDU DSUB DSUBU SLT SLTU SLTI SLTIU DSLL DSRL DSRA DSLL32 DSRL32 DSRA32 MFHI MTHI MFLO MTLO MULT MULTU DIV DIVU DSLLV DSRLV DSRAV".split()


def compile_handlers(tmp,portable,prior):
    setup(tmp)
    replay=tmp/"replay.c"
    compiler=(PPC/"MIPS-to-PPC.c").read_text()
    functions="\n".join(line for line in compiler.splitlines() if line.startswith(("#define MIPS_REG_LO ","#define MIPS_REG_HI ")))+"\n"
    groups=[("ADDIU","ADDI"),("ANDI","LUI"),("SLL","SRAV"),("ADDU","SUB"),
            ("AND","NOR"),("DADDIU","DADDI"),("DADDU","DADD"),("DSUBU","DSUB"),
            ("SLT","SLT"),("SLTU","SLTU"),("SLTI","SLTI"),("SLTIU","SLTIU")]
    groups.extend((name,name) for name in OPS[30:36])
    groups.append(("MFHI","MTLO"))
    groups.extend((name,name) for name in OPS[40:47])
    for name,end in groups:
        begin=compiler.index("static int "+name+"(")
        last=compiler.index("static int "+end+"(",begin)
        stop=compiler.index("\n#endif",compiler.index("\n}",last))
        functions+=compiler[compiler.rindex("\n#if",0,begin):stop+7]+"\n"
    if prior:
        functions=functions.replace("#if defined(__powerpc__)","#if 0")
    code=replay.read_text().split("void replay(")[0]+"""
#include "ppc/MIPS-to-PPC.h"
"""+next(line for line in (PPC/"Wrappers.h").read_text().splitlines()
         if line.startswith("#define DYNAREG_ZERO"))+"\n"+functions+"""
static int (*const handlers[])(MIPS_instr)={"""+",".join(OPS)+"""};
void replay(const unsigned *ops,unsigned n){
    unsigned *out=(unsigned*)0x280020;
    RegCacheState *states=(RegCacheState*)0x2c0020;
    restoreRegisters(states);
    ppc_dst=out+2048;
    code_length=0;
    invalidateRegisters();
    for(unsigned i=0;i<n;i++){
        unsigned opcode=*ops++, word=*ops++;
        *out++=handlers[opcode](word);
        if(n>256 && i%3==2){
            unsigned long long value=getRegisterConstant64(3);
            *out++=value>>32;
            *out++=(unsigned)value;
        }
        if(i%47==46) flushRegisters();
    }
    *out++=(unsigned)ppc_dst;
    *out=code_length;
    snapshotRegisters(states+1);
}
"""
    replay.write_text(code)
    m=build(tmp,portable,assembly="register_pool.S",extra=tuple(CORE/f for f in
         ("register_fp.S","register_gpr.S","recompile_alu.S")),flags=("-fwrapv",))
    m[0].reg_write(UC_PPC_REG_MSR,m[0].reg_read(UC_PPC_REG_MSR)|0x2000)
    return m


def main():
    with tempfile.TemporaryDirectory() as folder:
        tmp=Path(folder)
        machines=[compile_handlers(tmp,*mode) for mode in [(True,False),(False,True),(False,False)]]
    rng=random.Random(1064)
    for label,indices in [("immediate",range(6)),("shift",range(6,12)),("add/sub",range(12,16)),
                          ("logic64",range(16,20)),("math64",range(20,26)),
                          ("compare",range(26,30)),
                          ("shift64",range(30,33)),("shift64+32",range(33,36)),
                          ("hilo",range(36,40)),("muldiv",range(40,44)),
                          ("variable64",range(44,47)),
                          ("mixed",range(len(OPS))),("reuse",range(len(OPS)))]:
        tally=[0]*3
        for i in range(32):
            ops=[]
            for j in range(256):
                op=rng.choice(indices)
                rs,rt,rd=[rng.randrange(6 if label=="reuse" else 32) for _ in range(3)]
                if i==0:
                    rs=rt=rd=j%32
                elif i==1:
                    rs=0
                imm=rng.choice([0,0xffff,0x8000,0x7fff,rng.randrange(65536)])
                word=rs<<21|rt<<16|(imm if op<6 or op in (20,21,28,29) else rd<<11|(j%32)<<6)
                if label=="variable64" and i>=5:
                    # Seed both operands so all 64 counts and negative values
                    # are checked in addition to the raw conversion workload.
                    rs,rt,rd=1,2,3
                    ops.append(struct.pack(">II",0,rs<<16|(j%64)))
                    ops.append(struct.pack(">II",0,rt<<16|imm))
                    word=rs<<21|rt<<16|rd<<11
                ops.append(struct.pack(">II",op,word))
            data={SRC:b"".join(ops),DST:bytes(65536),DELTA:bytes(3344)}
            for k,m in enumerate(machines):
                out,count=invoke(m,"replay",(SRC,len(ops)),data,i<5)
                tally[k]+=count
                if k==0:
                    ref=out
                    continue
                for a,x in ref.items():
                    y=out[a]
                    if x!=y:
                        pos=next(i for i,v in enumerate(x) if v!=y[i])
                        raise AssertionError((label,i,k,hex(a),pos,x[pos:pos+8].hex(),y[pos:pos+8].hex()))
        assert tally[2]<min(tally[:2]),(label,tally)
        print("PASS",label,8192+(27*512 if label=="variable64" else 0),"conversions, 1280 measured C / prior PPC / new PPC",tally)


if __name__=="__main__":
    main()
