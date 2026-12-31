"""Compare actual ARM7 interpreter dispatch and graphics against portable VBA."""
from gba_thumb import run_interpreter


alu = """
extern "C" void PREF_branch(u32 seed) {
    u32 *p=(u32*)0x300000;
    for (unsigned i=0; i<256; ++i)
        map[i]={workRAM + ((i*2048)&0x3ffff), (i&1) ? 0x7ffu : 0x3ffu};
    for (unsigned i=0; i<8208; ++i) {
        const u32 limits[] = {0,1,2,0x7fffff,0x800000,0x800001,0xfffffe,0xffffff};
        const u32 offset=(i&4095)<8 ? limits[i&7] : ((i*0x56a18du+seed*0x4ac75u)&0xffffff);
        u32 op=i<8192 ? (i<4096 ? 0xea000000 : 0xeb000000)|offset : 0xe12fff10|(i&15);
        for (u32 r=0; r<16; ++r) reg[r].I=op*0x76d483u+seed*0x11931u+r*0x93dea5bu;
        reg[15].I=(seed<<24)-4;
        if (seed<4 && i>=8192) reg[i&15].I=0x08fffffcu+seed;
        armState=true;
        armNextPC=reg[15].I-4;
        busPrefetchCount=seed<8 ? seed : (seed&3)|0x100;
        cpuPrefetch[0]=0xabcdef; cpuPrefetch[1]=0x123456;
        gbaFlags.N=seed>>3; gbaFlags.Z=(seed>>2)&1;
        gbaFlags.C=(seed>>1)&1; gbaFlags.V=seed&1;
        clockTicks=0;
        armInsnTable[((op>>16)&0xff0)|((op>>4)&15)](op);
        for (int r=0;r<16;++r) *p++=reg[r].I;
        *p++=armNextPC; *p++=busPrefetchCount; *p++=clockTicks; *p++=armState;
        *p++=cpuPrefetch[0]; *p++=cpuPrefetch[1];
        *p++=(gbaFlags.N<<3)|(gbaFlags.Z<<2)|(gbaFlags.C<<1)|gbaFlags.V;
    }
}

extern "C" void PREF_block(u32 seed) {
    u32 *p=(u32*)0x300000;
    GBA_InitMemoryPages();
    ioMem=(u8*)0x3e0000;
    for (unsigned i=0; i<1024; ++i) ioReadable[i]=1;
    for (unsigned i=0; i<256; ++i) {
        map[i]={workRAM + ((i*2048)&0x3ffff), (i&1) ? 0x7ffu : 0x3ffu};
        cpuBitsSet[i]=__builtin_popcount(i);
    }
    const u32 bases[] = {0x02010001,0x03000102,0x02fffff4,0x03007ffb,
                         0x04000040,0x06000360,0x02040004,0x03000040};
    for (u32 form=0; form<16; ++form) {
        for (u32 i=0; i<256; ++i) {
            u32 rn=i&15;
            u32 list=i<16 ? 1u<<i : i==16 ? 0 : i==17 ? 65535 :
                     ((i*0x7415u+seed*0xab43u)&65535);
            u32 op=0xe8000000|((form>>2)<<23)|((form&3)<<20)|(rn<<16)|list;
            for (u32 r=0; r<16; ++r) reg[r].I=op*0x19ad83u+r*0x8731beu;
            reg[rn].I=bases[seed&7];
            armNextPC=0x08000004;
            busPrefetchCount=seed<16 ? 0 : 0x103;
            busPrefetchEnable=seed>=8;
            busPrefetch=seed>=20;
            cpuPrefetch[0]=0x123456; cpuPrefetch[1]=0x654321;
            clockTicks=0;
            armInsnTable[((op>>16)&0xff0)|((op>>4)&15)](op);
            for (int r=0;r<16;++r) *p++=reg[r].I;
            *p++=armNextPC; *p++=clockTicks; *p++=busPrefetch; *p++=busPrefetchCount;
            *p++=cpuPrefetch[0]; *p++=cpuPrefetch[1]; *p++=smc; *p++=hooks;
        }
    }
}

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
    for (u32 i=0; i<512; ++i) {
        u32 op=0xe1010090 | ((i>>8)<<22) | ((i>>4&15)<<12) | (i&15);
        for (u32 r=0; r<16; ++r) reg[r].I=(seed*0x148befu+i)*(r+2);
        reg[1].I=regions[seed&3]+((i*11+seed)&255);
        busPrefetch=(seed&4)!=0;
        busPrefetchCount=seed<8 ? 0 : (seed&3);
        armNextPC=0x08000008;
        clockTicks=0;
        armInsnTable[((op>>16)&0xff0)|9](op);
        *p++=reg[1].I; *p++=reg[(i>>4)&15].I; *p++=clockTicks;
        *p++=busPrefetchCount; *p++=busPrefetch; *p++=gbaFlags.C;
        *p++=smc; *p++=hooks;
    }
    // Immediate words/bytes and split or register halfword offsets.
    // Test every Rd including Rn, Rm, PC and signed byte/halfword loads.
    for (unsigned i=0; i<256; ++i)
        map[i]={workRAM + ((i*2048)&0x3ffff), (i&1) ? 0x7ffu : 0x3ffu};
    const u32 pages[]={2,3,4,6,8};
    for (unsigned mode=0; mode<32; ++mode)
        for (unsigned kind=0; kind<4; ++kind) {
            if (kind && !(mode&16) && (mode&2)) continue;
            if (kind>=2 && !(mode&1)) continue;
            for (unsigned rd=0; rd<16; ++rd) {
                const u32 opBase=0xe0010000 | (mode<<20) | (rd<<12);
                const u32 value=(rd*0x101u+seed*0x11u)&0xfff;
                const u32 off=!kind ? value : mode&4 ? value&255 : value*0x5aa519u;
                const u32 op=!kind ? opBase|0x04000000|off :
                    opBase|0x90|(kind<<5)|((mode&4) ? ((off&0xf0)<<4)|(off&15) : 2);
                const u32 target=(pages[(rd+seed)%5]<<24) | ((rd*37+mode+seed)&255);
                reg[rd].I=0xf1843779u + mode*rd;
                reg[1].I=mode&16 ? (mode&8 ? target-off : target+off) : target;
                reg[2].I=off;
                armNextPC=((seed+mode)&15)<<24;
                cpuPrefetch[0]=0x123456; cpuPrefetch[1]=0x654321;
                busPrefetch=false;
                busPrefetchEnable=seed&1;
                busPrefetchCount=seed<8 ? 0 : (seed&3)|0x100;
                clockTicks=0;
                armInsnTable[((op>>16)&0xff0)|((op>>4)&15)](op);
                *p++=reg[rd].I; *p++=reg[1].I; *p++=reg[2].I; *p++=clockTicks;
                *p++=armNextPC; *p++=cpuPrefetch[0]; *p++=cpuPrefetch[1];
                *p++=busPrefetchCount; *p++=busPrefetch; *p++=smc; *p++=hooks;
            }
        }
}

extern "C" void PREF_dispatch(u32 seed) {
#ifdef AG_VBA_PPC
    // Verify the split index against every table entry without executing
    // reserved instructions. Vary unrelated bits to catch mask leakage.
    for (u32 index=0; index<4096; ++index) {
        u32 opcode=((index&0xff0)<<16)|((index&15)<<4)|((seed*0x9e3779b9u)&0xf00fff0f);
        if (armHandlerPpc(opcode)!=armInsnTable[index]) __builtin_trap();
    }
#endif
    map[8]={rom,0x1ffffff};
    u32 *p=(u32*)0x300000;
    for (u32 c=0; c<16; ++c)
        for (u32 f=0; f<16; ++f)
            for (u32 v=0; v<16; ++v) {
                busPrefetchCount = seed < 4 ? seed : 0x201;
                cpuTotalTicks=0; cpuNextEvent=1;
                armNextPC=seed==5 ? 0x08020000 : 0x08000000;
                armState=true;
                gbaFlags.N=f>>3; gbaFlags.Z=(f>>2)&1;
                gbaFlags.C=(f>>1)&1; gbaFlags.V=f&1;
                reg[1].I=0x12345678; reg[2].I=1; reg[15].I=armNextPC+4;
                cpuPrefetch[0]=(c<<28)|0x02821000|(v<<4);
                cpuPrefetch[1]=0x13579bdf;
                *p++=armExecute();
                *p++=reg[1].I; *p++=reg[15].I; *p++=armNextPC;
                *p++=cpuPrefetch[0]; *p++=cpuPrefetch[1];
                *p++=cpuTotalTicks; *p++=busPrefetchCount;
            }
}

extern "C" void PREF_shift(u32 seed) {
    const u32 inputs[]={0,1,0x7fffffff,0x80000000,0xfffffffc,0xffffffff,0x13579bdf,0xeca86420};
    u32 *p=(u32*)0x300000;
    for (unsigned op=0; op<8; ++op) {
        const u32 modes[]={1,3,17,19,25,27,29,31};
        for (unsigned kind=0; kind<4; ++kind) {
            for (unsigned n=0; n<256; ++n) {
                unsigned rm = seed&8 ? 15 : 2;
                unsigned rd = op==2 || op==3 ? 0 : 4;
                u32 code=0xe0010310 | (modes[op]<<20) | (rd<<12) | (kind<<5) | rm;
                reg[1].I=0xabcd1234; reg[rm].I=inputs[seed&7];
                reg[3].I=n;
#ifndef AG_VBA_PPC
                // The C++ ROR expression is undefined for counts >32.
                // Use the equivalent positive count modulo one full turn.
                if (kind==3 && n>32) reg[3].I=((n-1)&31)+1;
#endif
                reg[4].I=0x12345678;
                armNextPC=0x08000004; busPrefetchCount=seed&3;
                gbaFlags.C=seed&1; gbaFlags.V=(seed>>1)&1;
                gbaFlags.Z=gbaFlags.N=0; clockTicks=0;
                armInsnTable[((code>>16)&0xff0)|((code>>4)&15)](code);
                *p++=reg[4].I; *p++=gbaFlags.C; *p++=gbaFlags.V;
                *p++=gbaFlags.N; *p++=gbaFlags.Z; *p++=clockTicks; *p++=busPrefetchCount;
            }
        }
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
    // All twelve multiply forms. Include accumulator/source aliases,
    // signed extremes and one-bit changes at every timing threshold.
    for (u32 mode=0; mode<16; ++mode) {
        if (mode>=4 && mode<8) continue;
        for (u32 i=0; i<256; ++i) {
            u32 op=0xe0000090 | (mode<<20) | ((i>>4)<<16) | ((i&15)<<12)
                  | (((i+seed)&15)<<8) | ((i*3+seed)&15);
            for (u32 r=0; r<16; ++r)
                reg[r].I = (seed<4) ? boundaries[(r+seed)&7] : (i*0x923189u+seed)*(r+5);
            u32 bit=1u<<((i>>1)&31);
            reg[(i+seed)&15].I = i&128 ? (i&1 ? ~bit : bit-1) : bit;
            armNextPC = (i&15)<<24;
            busPrefetchCount = seed<4 ? 0 : (seed&3) | (seed>=8 ? 0x100 : 0);
            clockTicks = 0;
            gbaFlags.C = seed&1; gbaFlags.V = (seed>>1)&1;
            gbaFlags.N = gbaFlags.Z = (seed>>2)&1;
            armInsnTable[(mode<<4)|9](op);
            for (int r=0;r<16;++r) *p++=reg[r].I;
            *p++=gbaFlags.N; *p++=gbaFlags.Z; *p++=gbaFlags.C; *p++=gbaFlags.V;
            *p++=clockTicks; *p++=busPrefetchCount;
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
    # Save and restore r0-r12 and LR around mixed register arithmetic.
    block = [0xe92d5fff, 0xe0833004, 0xe0277005, 0xe8bd5fff]
    # Call via BL, return via BX LR and jump around the subroutine.
    branch = [0xeb000001, 0xea000002, 0xe1a00000, 0xe2833001, 0xe12fff1e]
    # Signed and unsigned products, carry across halves, and multiply-add.
    mul = [0xe0030495, 0xe0237594, 0xe0998495, 0xe0b98594, 0xe0cba795, 0xe0fba497]
    swap = [0xe1023094, 0xe1424093, 0xe2833001, 0xe2844001]
    # MOVS LSL, EORS LSR, ORRS ASR, BICS ROR, RRX and a rotated literal.
    shift = [0xe3a01013, 0xe1b08415, 0xe0389537, 0xe199a453, 0xe1dab176, 0xe1b0c06b, 0xe23c5681]
    # Compare, update under mutually exclusive conditions, then repeat.
    predicated = [0xe1530004, 0x32833001, 0x82433001, 0x10277005, 0x02855003]
    # Immediate word, byte and halfword addressing with mixed sign extension.
    immediate = [0xe5923010, 0xe5d24004, 0xe1d250f6, 0xe1d270d1,
                 0xe5803020, 0xe1c040b4, 0xe5c25010, 0xe5823000]
    programs = (("immediate", immediate, (1,0,0,0)), ("imm+DMA", immediate, (1,1,1,1)),
                ("conditional", predicated, (1,0,0,0)), ("shift", shift, (0,0,0,0)), ("shift+DMA", shift, (1,1,1,1)),
                ("multiply", mul, (0,0,0,0)), ("swap", swap, (1,0,0,0)),
                ("mul+DMA", mul, (1,1,1,1)), ("branch", branch, (0,0,0,0)), ("block", block, (1,1,1,1)), ("math", math, (0,0,0,0)), ("stack", stack, (0,0,0,0)),
                ("paint", paint, (1,0,0,0)), ("paint+DMA", paint, (1,1,1,1)),
                ("copy", copy, (1,0,0,0)), ("copy+DMA", copy, (1,1,1,1)))
    run_interpreter(28 * 9 * 32 + 12 + 12 * 256, programs, alu)
