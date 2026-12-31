"""Compare actual ARM7 interpreter dispatch and graphics against portable VBA."""
from gba_thumb import run_interpreter


alu = """
extern "C" void PREF_memory(u32 seed) {
    u32 *p = (u32*)0x300000;
    ioMem=(u8*)0x3e0000;
    for (unsigned i=0; i<1024; ++i) ioReadable[i]=1;
    GBA_InitMemoryPages();
    map[2]={workRAM,0x3ffff}; map[3]={internalRAM,0x7fff}; map[4]={ioMem,0x3ff};
    // The load and data-cache hint can cross separate mapping boundaries.
    for (unsigned i=0; i<64; ++i) {
        armNextPC=0x02ffff80 + i*4;
        ARM_PREFETCH_NEXT;
        *p++=cpuPrefetch[1];
        THUMB_PREFETCH_NEXT;
        *p++=cpuPrefetch[1];
        armNextPC+=2;
        THUMB_PREFETCH_NEXT;
        *p++=cpuPrefetch[1];
    }
    const u32 regions[]={0x02000000,0x03000000,0x04000000,0x06000000};
    // Exercise both directions, pre/post indexing, writeback, byte/word
    // transfers and register shifts. Solve for Rn so the target stays mapped.
    for (unsigned mode=0; mode<32; ++mode)
        for (unsigned kind=0; kind<4; ++kind)
            for (unsigned n=0; n<32; ++n) {
                u32 op=0xe6014002 | (mode<<20) | (n<<7) | (kind<<5);
                armNextPC=0x08000004;
                busPrefetch=false;
                busPrefetchEnable=seed&1;
                busPrefetchCount=seed<4 ? 0 : (seed&3);
                gbaFlags.C=(seed>>1)&1;
                u32 v=(seed*0xd1b54a35u) ^ (n*0x1234567u);
                u32 off = kind==0 ? v<<n :
                          kind==1 ? (n ? v>>n : 0) :
                          kind==2 ? u32(s32(v)>>(n ? n : 31)) :
                          n ? (v>>n)|(v<<(32-n)) : (v>>1)|(gbaFlags.C<<31);
                u32 target=regions[seed&3]+((n*37+mode+seed)&255);
                reg[1].I=mode&16 ? ((mode&8) ? target-off : target+off) : target;
                reg[2].I=v;
                reg[4].I=0x87213fe9u+n*mode;
                clockTicks=0;
                armInsnTable[((op>>16)&0xff0)|((op>>4)&15)](op);
                *p++=reg[1].I; *p++=reg[4].I; *p++=clockTicks;
                *p++=busPrefetchCount; *p++=busPrefetch; *p++=gbaFlags.C;
                *p++=smc; *p++=hooks;
            }
}

extern "C" void PREF_alu(u32 seed) {
    static const u32 boundaries[] = {0, 1, 0x7fffffff, 0x80000000, 0xfffffffe, 0xffffffff, 32, 64};
    u32 *p = (u32*)0x300000;
    for (u32 op=0; op<32; ++op) {
        // S=0 in the test/compare group selects status register instructions.
        if (op>=16 && op<24 && !(op&1)) continue;
        for (u32 form=0; form<9; ++form) {
            for (u32 amount=0; amount<32; ++amount) {
                for (int r=0; r<16; ++r)
                    reg[r].I = seed < 8 ? boundaries[(r+seed)&7] :
                        (op*0x1f1f1f1fu + seed + amount*0x4444u) * (2*r+1);
                // Avoid the portable handler's undefined C++ shifts for ROR > 32.
                reg[3].B.B0 = amount + (form == 7 ? 0 : 32*(seed & 7));
                u32 dest = op>=16 && op<24 ? 0 : (amount+seed)%15;
                u32 opcode = 0xe0010000 | (dest<<12) | (op<<20);
                if (form == 8)
                    opcode |= 0x02000000 | ((amount&15)<<8) | ((amount*17+seed)&255);
                else
                    opcode |= (form<<4) | ((form&1) ? (3<<8) : (amount<<7)) | 2;
                armNextPC = 0x08000000;
                busPrefetchCount = seed < 4 ? seed : (seed&1) | 0x100;
                clockTicks = 0;
                gbaFlags.C = seed & 1;
                gbaFlags.V = (seed >> 1) & 1;
                gbaFlags.N = gbaFlags.Z = 0;
                armInsnTable[((opcode>>16)&0xff0)|((opcode>>4)&15)](opcode);
                for (int r=0;r<16;++r) *p++ = reg[r].I;
                *p++=gbaFlags.N; *p++=gbaFlags.Z; *p++=gbaFlags.C; *p++=gbaFlags.V;
                *p++=clockTicks; *p++=busPrefetchCount;
            }
        }
    }
    // PC writes refill the pipeline. Record mode switch requests without
    // changing the CPU mode in the fixture so the incoming flags stay visible.
    map[8] = {rom,0x1ffffff};
    for (u32 op=4; op<16; ++op) {
        bool reverse = op/2==3 || op/2==7;
        reg[1].I = reverse ? 0 : 0x08000020;
        reg[2].I = reverse ? 0x08000020 : 0;
        armNextPC=0x08000008;
        modeSwitches=clockTicks=0;
        gbaFlags.C=seed&1; gbaFlags.V=(seed>>1)&1;
        gbaFlags.N=gbaFlags.Z=1;
        busPrefetchCount=seed&3;
        armInsnTable[op<<4](0xe001f002 | (op<<20));
        for (int r=0;r<12;++r) *p++=reg[r].I;
        *p++=reg[15].I; *p++=armNextPC; *p++=modeSwitches;
        *p++=cpuPrefetch[0] ^ cpuPrefetch[1];
        *p++=gbaFlags.N; *p++=gbaFlags.Z; *p++=gbaFlags.C; *p++=gbaFlags.V;
        *p++=clockTicks; *p++=busPrefetchCount;
    }
}
"""


if __name__ == "__main__":
    # ADDS, ADCS, SUBS, EOR, RSBS, SBCS, CMP, ADDNE.
    math = [0xe0933004, 0xe0b55003, 0xe2533001, 0xe0277005,
            0xe0777003, 0xe0d55004, 0xe3530020, 0x12844001]
    # STMDB sp!, MOV, ADD with register shift, LDMIA sp!, ADD, CMP.
    stack = [0xe92d0038, 0xe1a04183, 0xe0877314, 0xe8bd0038, 0xe2833001, 0xe1540003]
    # LDRH, ADD, STRH, ADD, CMP, MOVHS. Update 120 pixels per pass.
    paint = [0xe19250b1, 0xe0844005, 0xe18040b1, 0xe2811002, 0xe35100f0, 0x23a01000]
    # Copy 60 words with LDR [r2,r1,LSR #1], STR [r0,r1,ASR #1].
    copy = [0xe79250a1, 0xe78050c1, 0xe2811008, 0xe3510e1e, 0x23a01000]
    programs = (("math", math, (0,0,0,0)), ("stack", stack, (0,0,0,0)),
                ("paint", paint, (1,0,0,0)), ("paint+DMA", paint, (1,1,1,1)),
                ("copy", copy, (1,0,0,0)), ("copy+DMA", copy, (1,1,1,1)))
    run_interpreter(28 * 9 * 32 + 12, programs, alu)
