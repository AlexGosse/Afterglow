/**
 * Wii64 - MIPS-to-PPC.c
 * Copyright (C) 2007, 2008, 2009, 2010 Mike Slegeir
 * 
 * Convert MIPS code into PPC (take 2 1/2)
 *
 * Wii64 homepage: http://www.emulatemii.com
 * email address: tehpola@gmail.com
 *
 *
 * This program is free software; you can redistribute it and/
 * or modify it under the terms of the GNU General Public Li-
 * cence as published by the Free Software Foundation; either
 * version 2 of the Licence, or any later version.
 *
 * This program is distributed in the hope that it will be use-
 * ful, but WITHOUT ANY WARRANTY; without even the implied war-
 * ranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
 * See the GNU General Public Licence for  more details.
 *
**/

/* TODO: Optimize idle branches (generate a call to gen_interrupt)
         Optimize instruction scheduling & reduce branch instructions
 */
#include <string.h>
#include "MIPS-to-PPC.h"
#include "Register-Cache.h"
#include "Interpreter.h"
#include "Wrappers.h"
#include "../Recomp-Cache.h"
#include "../../gc_memory/memory.h"
#include "../../gui/DEBUG.h"
#include <math.h>
#include "../Invalid_Code.h"

#include <assert.h>

// Inline TLB lookup for loads that miss the rdram fast path. Needs the flat tlb_LUT_r in MEM2.
#if defined(HW_RVL) && defined(FASTMEM) && !defined(USE_TLB_CACHE)
#define FASTMEM_TLB_TIER
#include "../../gc_memory/tlb.h"
#include "../../main/gamehacks.h"
#endif

#define RAM_TOP (0x80000000 + ram_size)

// Prototypes for functions used and defined in this file
static void genCallInterp(MIPS_instr);
#define JUMPTO_REG  0
#define JUMPTO_OFF  1
#define JUMPTO_ADDR 2
static void genJumpTo(unsigned int loc, unsigned int type);
extern PowerPC_func* current_func;
static void genCheckCount(void);
static void genInterruptExit(const RegCacheState* live);
static void genClockCarryBack(int back);
static void genCheckFP(void);
static void genCheckFPRun(int count);
static void genCallDynaMem(memType type, int count, int reverse, int _rs, int _rt, short immed);
void RecompCache_Update(PowerPC_func*);
static int inline mips_is_jump(MIPS_instr);
void jump_to(unsigned int);
void check_interupt();
extern unsigned long count_per_op;

unsigned long long __udivmoddi4(unsigned long long, unsigned long long, unsigned long long*);
double __ieee754_sqrt(double);
float __ieee754_sqrtf(float);
void ag_sqrtf(void);
unsigned long long ag_divide(unsigned long long, unsigned long long, unsigned long long*);
long long __fixdfdi(double);
long long __fixsfdi(float);

// DYNAREG_CLOCK is Count - next_interrupt - clock_ticks(pc) at any instruction pc, so straight
// code leaves it alone and a jump adds the difference of two constants. Count and last_pc in
// memory are only up to date outside translated code, see guest_clock.S.
static inline int clock_ticks(unsigned int pc){ return ((pc & 0xfff) >> 2) * count_per_op; }

#define CANT_COMPILE_DELAY() \
	((get_src_pc()&0xFFF) == 0xFFC && \
	 (get_src_pc() <  0x80000000 || \
	  get_src_pc() >= 0xC0000000))

static inline unsigned short extractUpper16(unsigned int address){
	unsigned int addr = (unsigned int)address;
	return (addr>>16) + ((addr>>15)&1);
}

static inline short extractLower16(unsigned int address){
	unsigned int addr = (unsigned int)address;
	return addr&0x8000 ? (addr&0xffff)-0x10000 : addr&0xffff;
}
#define MIPS_REG_HI 32
#define MIPS_REG_LO 33

void genNarrowCheck(int type, int reg);
void genStoreUpper(int count, int reg);
void ag_want_interpreted(MIPS_instr mips);
void genClockCarry(int back);

// The lower half of a register that is not mapped, after everything was written back
static inline void genLoadLow(int to, int reg){
	const int pinned = pinnedHost(reg);
	if(pinned){
		GEN_MR(to, pinned);
	} else {
		GEN_LWZ(to, (reg*8+4)+offsetof(R4300,gpr), DYNAREG_R4300);
	}
}

#if defined(__powerpc__) && defined(_BIG_ENDIAN) && !defined(AFTERGLOW_PORTABLE) && \
    defined(FASTMEM_TLB_TIER) && defined(FASTMEM_HOT_NOFLUSH)
// The converter is in recompile_alu.S, recompile_cop1.S, recompile_mem.S and recompile_flow.S.
// They hold one layout of each choice above. Other builds use the C below.
#define AG_RECOMPILE_PPC 1
int FP_need_check __asm__("ag_fp_check");
int delaySlotNext __asm__("ag_delay_next");
int slotSkip __asm__("ag_slot_skip");
PowerPC_instr* slotSkipFrom __asm__("ag_slot_from");
int isDelaySlot __asm__("ag_delay_slot");
_Static_assert(__builtin_offsetof(R4300, last_pc) == 4 &&
               __builtin_offsetof(R4300, gpr) == 8 &&
               __builtin_offsetof(R4300, hi) == 264 &&
               __builtin_offsetof(R4300, local_gpr) == 280 &&
               __builtin_offsetof(R4300, reg_cop0) == 296 &&
               __builtin_offsetof(R4300, fcr31) == 940 &&
               __builtin_offsetof(R4300, next_interrupt) == 944 &&
               __builtin_offsetof(R4300, llbit) == 964 &&
               __builtin_offsetof(R4300, nextLRU) == 2768 &&
               __builtin_offsetof(R4300, two16) == 2776 &&
               __builtin_offsetof(PowerPC_block, funcs) == 8 &&
               __builtin_offsetof(PowerPC_func, lru) == 12, "Broadway converter guest layout");
_Static_assert(DYNAREG_CLOCK == 17 && DYNAREG_FPRODD == 27 && DYNAREG_R4300 == 28 && DYNAREG_RDRAM == 29 &&
               DYNAREG_FUNC == 30 && DYNAREG_ZERO == 31 && DYNAOFF_LR == 12 &&
               sizeof(RegCacheState) == 1672, "Broadway converter register contract");
_Static_assert(MEM_LW == 0 && MEM_LH == 1 && MEM_LB == 2 && MEM_LD == 3 && MEM_LWU == 4 &&
               MEM_LHU == 5 && MEM_LBU == 6 && MEM_LWC1 == 7 && MEM_LDC1 == 8 && MEM_LL == 9 &&
               MEM_LWL == 10 && MEM_LWR == 11 && MEM_LDL == 12 && MEM_LDR == 13 && MEM_SW == 14 &&
               MEM_SH == 15 && MEM_SB == 16 && MEM_SD == 17 && MEM_SWC1 == 18 && MEM_SDC1 == 19 &&
               MEM_SC == 20 && MEM_SWL == 21 && MEM_SWR == 22 && MEM_SDL == 23 && MEM_SDR == 24,
               "Broadway converter memory table");
#else
static int FP_need_check;




// Variable to indicate whether the next recompiled instruction
//   is a delay slot (which needs to have its registers flushed)
//   and the current instruction
static int delaySlotNext, isDelaySlot;
// The jump over a delay slot that is converted again in place, until that is done
static int slotSkip;
static PowerPC_instr* slotSkipFrom;
// This should be called before the jump is recompiled
//   how: 1 to have the registers flushed after it, 3 to keep them as they are
static inline int check_delaySlot(int how){
	if(peek_next_src() == 0){ // MIPS uses 0 as a NOP
		get_next_src();   // Get rid of the NOP
		return 0;
	} else {
		if(mips_is_jump(peek_next_src())) return CONVERT_WARNING;
		delaySlotNext = how;
		convert(); // This just moves the delay slot instruction ahead of the branch
		return 1;
	}
}


// Initialize register mappings
void start_new_block(void){
	invalidateRegisters();
	// Check if the previous instruction was a branch
	//   and thus whether this block begins with a delay slot
	unget_last_src();
	if(mips_is_jump(get_next_src())) delaySlotNext = 2;
	else delaySlotNext = 0;
}
void start_new_mapping(void){
	flushRegisters();
	FP_need_check = 1;
	reset_code_addr();
}


static inline int signExtend(int value, int size){
	int signMask = 1 << (size-1);
	int negMask = 0xffffffff << (size-1);
	if(value & signMask) value |= negMask;
	return value;
}

static void genCmp64(int cr, int _ra, int _rb){

	if(isRegisterNarrow(_ra) && isRegisterNarrow(_rb)){
		int ra = mapRegister(_ra), rb = mapRegister(_rb);
		
		GEN_CMP(cr, ra, rb);
	} else {
		RegMapping ra = mapRegister64(_ra), rb = mapRegister64(_rb);
		
		GEN_CMP(cr, ra.hi, rb.hi);
		// Skip low word comparison if high words are mismatched
		GEN_BNE(cr, 2, 0, 0);
		// Compare low words if r4300.hi words don't match
		GEN_CMPL(cr, ra.lo, rb.lo);
	}
}

static void genCmpi64(int cr, int _ra, short immed){
	
	if(isRegisterNarrow(_ra)){
		int ra = mapRegister(_ra);
		
		GEN_CMPI(cr, ra, immed);
	} else {
		RegMapping ra = mapRegister64(_ra);
		
		GEN_CMPI(cr, ra.hi, immed < 0 ? ~0 : 0);
		// Skip low word comparison if high words are mismatched
		GEN_BNE(cr, 2, 0, 0);
		// Compare low words if r4300.hi words don't match
		GEN_CMPLI(cr, ra.lo, immed);
	}
}

// Which register each host pointer belongs to, and the one used last, see genHostAccess
typedef struct { unsigned char owner[4]; int used; } PointerState;
static PointerState pointerState;

typedef enum { NONE=0, EQ, NE, LT, GT, LE, GE } condition;
// Branch a certain offset (possibly conditionally, linking, or likely)
//   offset: N64 instructions from current N64 instruction to branch
//   cond: type of branch to execute depending on cr 7
//   link: if nonzero, branch and link
//   likely: if nonzero, the delay slot will only be executed when cond is true
// Jump within the function. On an interrupt, return to the trampoline with the target instead.
static void genJumpNear(int dst, int absolute, unsigned int target){
	GEN_ADDI(DYNAREG_CLOCK, DYNAREG_CLOCK, (int)get_src_ticks() - clock_ticks(target));
	GEN_BGE(CR0, 2, 0, 0);
	// Even though this is an absolute branch for J and JAL
	//   in pass 2, we generate a relative branch
	GEN_B(add_jump(dst, absolute, 0), 0, 0);
	GEN_LIS(R3, extractUpper16(target));
	GEN_ADDI(R3, R3, extractLower16(target));
	GEN_BLR(0);
}

static int branch(short offset, condition cond, int link, int likely){

	// Condition codes for bc (and their negations) 
	int bo, bi, nbo;
	switch(cond){
		case EQ:
			bo = 0xc, nbo = 0x4, bi = 18;
			break;
		case NE:
			bo = 0x4, nbo = 0xc, bi = 18;
			break;
		case LT:
			bo = 0xc, nbo = 0x4, bi = 16;
			break;
		case GE:
			bo = 0x4, nbo = 0xc, bi = 16;
			break;
		case GT:
			bo = 0xc, nbo = 0x4, bi = 17;
			break;
		case LE:
			bo = 0x4, nbo = 0xc, bi = 17;
			break;
		default:
			bo = 0x14; nbo = 0x4; bi = 19;
			break;
	}
	(void)bo;

	if(link){
		// Set LR to next instruction
		int lr = mapRegisterNew(MIPS_REG_LR);
		// lis	lr, pc@ha(0)
		GEN_LIS(lr, extractUpper16(get_src_pc()+8));
		// la	lr, pc@l(lr)
		GEN_ADDI(lr, lr, extractLower16(get_src_pc()+8));
	}

	// The registers stay mapped where the branch isn't taken. Only the way to the destination
	// writes them back, and the way out for an interrupt.
	RegCacheState live;
	PointerState pointers;
	const int needCheck = FP_need_check;
	const MIPS_instr slot = peek_next_src();
	int not_taken;
	PowerPC_instr* jump;
	if(likely){
		// b[!cond] <past the delay slot and the jump>, where things are as they are here
		snapshotRegisters(&live);
		pointers = pointerState;
		not_taken = add_jump_special(0);
		jump = get_curr_dst();
		GEN_BC(not_taken, 0, 0, nbo, bi);
		check_delaySlot(3);
		// Sets cr0 to (cycle_count ? 0)
		genCheckCount();
		flushRegisters();
	} else {
		check_delaySlot(3);
		genCheckCount();
		snapshotRegisters(&live);
		// b[!cond] <past the jump>
		not_taken = add_jump_special(0);
		jump = get_curr_dst();
		GEN_BC(not_taken, 0, 0, nbo, bi);
		emitFlushOf(&live);
	}

#ifndef INTERPRET_BRANCH
	// If we're jumping out, we need to trampoline using genJumpTo
	if(is_j_out(offset, 0)){
#endif // INTEPRET_BRANCH

		genJumpTo(offset, JUMPTO_OFF);

#ifndef INTERPRET_BRANCH
	} else {
		genJumpNear(offset, 0, get_src_pc() + (offset<<2));
	}
#endif // INTERPRET_BRANCH
	set_jump_special(not_taken, get_curr_dst() - jump);
	if(likely){
		restoreRegisters(&live);
		pointerState = pointers;
		genCheckCount();
	}
	FP_need_check = needCheck;
	// The branch isn't taken, but we need to check interrupts
	genInterruptExit(&live);

	// Let's still recompile the delay slot in place in case its branched to
	// Unless the delay slot is in the next block, in which case there's nothing to skip
	//   Testing is_j_out with an offset of 0 checks whether the delay slot is out
	if(!slot){
		if(is_j_dst(0)){
			flushRegisters();
			nop_ignored();
			FP_need_check = 1;
		}
	} else if(!mips_is_jump(slot) && is_j_dst(0) && !is_j_out(0, 0)){
		// Step over the already executed delay slot if the branch isn't taken
		// b <past the delay slot>
		//   It may take another number of instructions this time, so convert() fills this in
		flushRegisters();
		slotSkip = add_jump_special(1);
		slotSkipFrom = get_curr_dst();
		GEN_B(slotSkip, 0, 0);
		unget_last_src();
		delaySlotNext = 2;
	}

#ifdef INTERPRET_BRANCH
	return INTERPRETED;
#else // INTERPRET_BRANCH
	return CONVERT_SUCCESS;
#endif
}

// After a store to rdram, with its address in rd and tmp free: pages with compiled code go to
// ag_store_watch, which drops any function that was written over. It keeps every register, takes
// the address in CTR and the size in R0, and restores LR for the trampoline by itself.
static void genCheckMemoryRange(int rd, int tmp, int nbytes){
	GEN_RLWINM(tmp, rd, 20, 21, 31);					// the page within 8 MB
	GEN_ADDIS(tmp, tmp, extractUpper16((unsigned int)code_pages));
	GEN_LBZ(R0, extractLower16((unsigned int)code_pages), tmp);
	GEN_CMPI(CR6, R0, 0);
	int watched = add_jump_far(0, 0);
	GEN_BNE(CR6, watched, 0, 0);
	PowerPC_instr* past = get_curr_dst();
	begin_rare(watched);
	GEN_MTCTR(rd);
	GEN_LI(R0, nbytes);
	GEN_B(add_jump((unsigned long)&ag_store_watch, 1, 1), 0, 1);
	int back = add_jump_far(1, past);
	GEN_B(back, 0, 0);
	end_rare();
}

// CR7 tells whether the floating-point unit is off. Functions in C don't keep it.
static inline void genTestCop1(void){
	GEN_LWZ(R0, (12*4)+offsetof(R4300,reg_cop0), DYNAREG_R4300);
	GEN_RLWINM(R0, R0, 0, 2, 2);
	GEN_CMPI(CR7, R0, 0);
}

#define check_memory_range(nbytes) genCheckMemoryRange(rd, tmp, nbytes)

static int (*gen_ops[64])(MIPS_instr);

int convert(void){
	int needFlush = delaySlotNext;
	isDelaySlot = delaySlotNext & 1;
	delaySlotNext = 0;

	MIPS_instr mips = get_next_src();
#if 0
	// This probably isn't even worth it...
	if (!isDelaySlot && !is_j_dst(1) &&
        MIPS_GET_OPCODE(mips) == MIPS_OPCODE_LW &&
        has_next_src())
    {
        MIPS_instr next = peek_next_src();

        if (MIPS_GET_OPCODE(next) == MIPS_OPCODE_SW)
        {
            int lw_rs = MIPS_GET_RS(mips);
            int lw_rt = MIPS_GET_RT(mips);

            int sw_rs = MIPS_GET_RS(next);
            int sw_rt = MIPS_GET_RT(next);

            short lw_off = MIPS_GET_IMMED(mips);
            short sw_off = MIPS_GET_IMMED(next);

			if (lw_rt == sw_rt && lw_rt != lw_rs)
			{
				if (isRegisterConstant(lw_rs) && isRegisterConstant(sw_rs))
				{
					unsigned long base = getRegisterConstant(lw_rs);
					unsigned long base_sw = getRegisterConstant(sw_rs);

					// Only handle RDRAM range explicitly
					if (base >= 0x80000000 && base < 0x80800000 && base_sw >= 0x80000000 && base_sw < 0x80800000)
					{
						unsigned long vaddr_lw = base + lw_off;
						unsigned long vaddr_sw = base_sw + sw_off;

						unsigned long rdram_lw = (vaddr_lw - 0x80000000) & 0x7FFFFF;
						unsigned long rdram_sw = (vaddr_sw - 0x80000000) & 0x7FFFFF;

						int tmp = mapRegisterTemp();
						int rt = mapRegisterNew(lw_rt);

						// Build RDRAM address for LW
						GEN_LIS(tmp, extractUpper16(rdram_lw));
						GEN_ADDI(tmp, tmp, extractLower16(rdram_lw));
						GEN_ADD(tmp, tmp, DYNAREG_RDRAM);
						GEN_LWZ(rt, 0, tmp);

						// Build RDRAM address for SW
						GEN_LIS(tmp, extractUpper16(rdram_sw));
						GEN_ADDI(tmp, tmp, extractLower16(rdram_sw));
						GEN_ADD(tmp, tmp, DYNAREG_RDRAM);
						GEN_STW(rt, 0, tmp);

						// Unmap temp before flush
						unmapRegisterTemp(tmp);
						flushRegisters();

						// Set R3 = virtual address for invalidate_func
						GEN_LIS(R3, vaddr_sw >> 16);
						GEN_ORI(R3, R3, vaddr_sw & 0xFFFF);
						check_memory_range(4);

						// Consume SW
						get_next_src();
						return CONVERT_SUCCESS;
					}
				}
			}
			if(lw_rs == sw_rs && lw_off == sw_off) {
				print_gecko("dead load/store\r\n");
			}
        }
    }
#endif
	int result = mips ? gen_ops[MIPS_GET_OPCODE(mips)](mips) : CONVERT_SUCCESS;

	if(needFlush && needFlush != 3){
		flushRegisters();
		if(slotSkipFrom){
			set_jump_special(slotSkip, get_curr_dst() - slotSkipFrom);
			slotSkipFrom = NULL;
			// What the delay slot found out this time isn't known if it was stepped over
			clearRegisterConstants();
			FP_need_check = 1;
		}
	}
	return result;
}

static int NI(MIPS_instr mips){
	return CONVERT_ERROR;
}

static int NI_COP(MIPS_instr mips, int _){
	return CONVERT_ERROR;
}

// -- Primary Opcodes --

static int J(MIPS_instr mips){
	unsigned int naddr = (MIPS_GET_LI(mips)<<2)|((get_src_pc()+4)&0xf0000000);

	if(naddr == get_src_pc() || CANT_COMPILE_DELAY()){
		// J_IDLE || virtual delay
		genCallInterp(mips);
		return INTERPRETED;
	}

	// Check the delay slot, and note how big it is. Registers stay mapped for it.
	PowerPC_instr* preDelay = get_curr_dst();
	check_delaySlot(3);
	int delaySlot = get_curr_dst() - preDelay;

	// Sets cr0 to (cycle_count ? 0)
	genCheckCount();
	flushRegisters();

#ifdef INTERPRET_J
	genJumpTo(MIPS_GET_LI(mips), JUMPTO_ADDR);
#else // INTERPRET_J
	// If we're jumping out, we can't just use a branch instruction
	if(is_j_out(MIPS_GET_LI(mips), 1)){
		genJumpTo(MIPS_GET_LI(mips), JUMPTO_ADDR);
	} else {
		genJumpNear(MIPS_GET_LI(mips), 1, naddr);
	}
#endif

	// Let's still recompile the delay slot in place in case its branched to
	if(delaySlot){ if(is_j_dst(0)){ unget_last_src(); delaySlotNext = 2; } }
	else nop_ignored();

#ifdef INTERPRET_J
	return INTERPRETED;
#else // INTERPRET_J
	return CONVERT_SUCCESS;
#endif
}

static int JAL(MIPS_instr mips){
	unsigned int naddr = (MIPS_GET_LI(mips)<<2)|((get_src_pc()+4)&0xf0000000);

	if(CANT_COMPILE_DELAY()){
		genCallInterp(mips);
		return INTERPRETED;
	}

	// Check the delay slot, and note how big it is. Registers stay mapped for it.
	PowerPC_instr* preDelay = get_curr_dst();
	check_delaySlot(3);
	int delaySlot = get_curr_dst() - preDelay;

	// Sets cr0 to (cycle_count ? 0)
	genCheckCount();

	// Set LR to next instruction
	int lr = mapRegisterNew(MIPS_REG_LR);
	// lis	lr, pc@ha(0)
	GEN_LIS(lr, extractUpper16(get_src_pc()+4));
	// la	lr, pc@l(lr)
	GEN_ADDI(lr, lr, extractLower16(get_src_pc()+4));

	flushRegisters();

#ifdef INTERPRET_JAL
	genJumpTo(MIPS_GET_LI(mips), JUMPTO_ADDR);
#else // INTERPRET_JAL
	// If we're jumping out, we can't just use a branch instruction
	if(is_j_out(MIPS_GET_LI(mips), 1)){
		genJumpTo(MIPS_GET_LI(mips), JUMPTO_ADDR);
	} else {
		genJumpNear(MIPS_GET_LI(mips), 1, naddr);
	}
#endif

	// Let's still recompile the delay slot in place in case its branched to
	if(delaySlot){ if(is_j_dst(0)){ unget_last_src(); delaySlotNext = 2; } }
	else nop_ignored();

#ifdef INTERPRET_JAL
	return INTERPRETED;
#else // INTERPRET_JAL
	return CONVERT_SUCCESS;
#endif
}

static int BEQ(MIPS_instr mips){

	if((MIPS_GET_IMMED(mips) == 0xffff &&
	    MIPS_GET_RA(mips) == MIPS_GET_RB(mips)) ||
	   CANT_COMPILE_DELAY()){
		// BEQ_IDLE || virtual delay
		genCallInterp(mips);
		return INTERPRETED;
	}
	
	genCmp64(CR4, MIPS_GET_RA(mips), MIPS_GET_RB(mips));

	return branch(MIPS_GET_IMMED(mips), EQ, 0, 0);
}

static int BNE(MIPS_instr mips){

	if(CANT_COMPILE_DELAY()){
		genCallInterp(mips);
		return INTERPRETED;
	}

	genCmp64(CR4, MIPS_GET_RA(mips), MIPS_GET_RB(mips));

	return branch(MIPS_GET_IMMED(mips), NE, 0, 0);
}

static int BLEZ(MIPS_instr mips){

	if(CANT_COMPILE_DELAY()){
		genCallInterp(mips);
		return INTERPRETED;
	}

	genCmpi64(CR4, MIPS_GET_RA(mips), 0);

	return branch(MIPS_GET_IMMED(mips), LE, 0, 0);
}

static int BGTZ(MIPS_instr mips){

	if(CANT_COMPILE_DELAY()){
		genCallInterp(mips);
		return INTERPRETED;
	}

	genCmpi64(CR4, MIPS_GET_RA(mips), 0);

	return branch(MIPS_GET_IMMED(mips), GT, 0, 0);
}

#if defined(__powerpc__) && defined(_BIG_ENDIAN) && !defined(AFTERGLOW_PORTABLE)
#define AG_ALU_PPC 1
_Static_assert(CONVERT_SUCCESS == 0, "Broadway conversion status");
extern int ADDIU(MIPS_instr) __asm__("ag_convert_ADDIU");
extern int ADDI(MIPS_instr) __asm__("ag_convert_ADDIU");
#else
static int ADDIU(MIPS_instr mips){
	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips);
	short immed = MIPS_GET_IMMED(mips);
	
	int rs = mapRegister(_rs);
	int rt = mapConstantNew(_rt, isRegisterConstant(_rs), 1);
	setRegisterConstant(_rt, getRegisterConstant(_rs) + immed);
	
	GEN_ADDI(rt, rs, immed);
	return CONVERT_SUCCESS;
}

static int ADDI(MIPS_instr mips){
	return ADDIU(mips);
}
#endif

#if defined(AG_ALU_PPC) && !defined(INTERPRET_SLTI)
extern int SLTI(MIPS_instr) __asm__("ag_convert_SLTI");
#else
static int SLTI(MIPS_instr mips){
#ifdef INTERPRET_SLTI
	genCallInterp(mips);
	return INTERPRETED;
#else
	// FIXME: Do I need to worry about 64-bit values?
	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips);
	short immed = MIPS_GET_IMMED(mips);
	int rs = mapRegister(_rs);
	int rt = mapConstantNew(_rt, isRegisterConstant(_rs), 1);
	setRegisterConstant(_rt, getRegisterConstant(_rs) < immed ? 1 : 0);

	int sa = mapRegisterTemp();
	GEN_CMPI(CR0, rs, immed);
	GEN_MFCR(sa);
	GEN_RLWINM(rt, sa, 1, 31, 31);
	unmapRegisterTemp(sa);
	return CONVERT_SUCCESS;
#endif
}
#endif

#if defined(AG_ALU_PPC) && !defined(INTERPRET_SLTIU)
extern int SLTIU(MIPS_instr) __asm__("ag_convert_SLTIU");
#else
static int SLTIU(MIPS_instr mips){
#ifdef INTERPRET_SLTIU
	genCallInterp(mips);
	return INTERPRETED;
#else
	// FIXME: Do I need to worry about 64-bit values?
	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips);
	unsigned short immed = MIPS_GET_IMMED(mips);
	
	int rs = mapRegister(_rs);
	int rt = mapConstantNew(_rt, isRegisterConstant(_rs), 1);
	setRegisterConstant(_rt, (unsigned long)getRegisterConstant(_rs) < immed ? 1 : 0);

	GEN_NOT(R0, rs);
	GEN_ADDIC(R0, R0,immed);
	GEN_ADDZE(rt, DYNAREG_ZERO);

	return CONVERT_SUCCESS;
#endif
}
#endif

#ifdef AG_ALU_PPC
extern int ANDI(MIPS_instr) __asm__("ag_convert_ANDI");
extern int ORI(MIPS_instr) __asm__("ag_convert_ORI");
extern int XORI(MIPS_instr) __asm__("ag_convert_XORI");
extern int LUI(MIPS_instr) __asm__("ag_convert_LUI");
#else
static int ANDI(MIPS_instr mips){
	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips);
	unsigned short immed = MIPS_GET_IMMED(mips);
	
	int rs = mapRegister(_rs);
	int rt = mapConstantNew(_rt, isRegisterConstant(_rs), 1);
	setRegisterConstant(_rt, getRegisterConstant(_rs) & immed);
	
	GEN_ANDI(rt, rs, immed);
	return CONVERT_SUCCESS;
}

static int ORI(MIPS_instr mips){
	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips);
	unsigned short immed = MIPS_GET_IMMED(mips);
	
	if(isRegisterNarrow(_rs)){
		int rs = mapRegister(_rs);
		int rt = mapConstantNew(_rt, isRegisterConstant(_rs), 1);
		setRegisterConstant(_rt, getRegisterConstant(_rs) | immed);
		GEN_ORI(rt, rs, immed);
		return CONVERT_SUCCESS;
	}
	RegMapping rs = mapRegister64(_rs);
	RegMapping rt = mapConstant64New(_rt, isRegisterConstant(_rs));
	setRegisterConstant64(_rt, getRegisterConstant64(_rs) | immed);

	GEN_MR(rt.hi, rs.hi);
	GEN_ORI(rt.lo, rs.lo, immed);

  	return CONVERT_SUCCESS;
}

static int XORI(MIPS_instr mips){
	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips);
	unsigned short immed = MIPS_GET_IMMED(mips);
	
	if(isRegisterNarrow(_rs)){
		int rs = mapRegister(_rs);
		int rt = mapConstantNew(_rt, isRegisterConstant(_rs), 1);
		setRegisterConstant(_rt, getRegisterConstant(_rs) ^ immed);
		GEN_XORI(rt, rs, immed);
		return CONVERT_SUCCESS;
	}
	RegMapping rs = mapRegister64(_rs);
	RegMapping rt = mapConstant64New(_rt, isRegisterConstant(_rs));
	setRegisterConstant64(_rt, getRegisterConstant64(_rs) ^ immed);
  
	GEN_MR(rt.hi, rs.hi);
	GEN_XORI(rt.lo, rs.lo, immed);  
	return CONVERT_SUCCESS;
}

static int LUI(MIPS_instr mips){
	int _rt = MIPS_GET_RT(mips);
	short immed = MIPS_GET_IMMED(mips);

	int rt = mapConstantNew(_rt, 1, 1);
	setRegisterConstant(_rt, immed << 16);
	GEN_LIS(rt, immed);
	return CONVERT_SUCCESS;
}
#endif

static int BEQL(MIPS_instr mips){

	if(CANT_COMPILE_DELAY()){
		genCallInterp(mips);
		return INTERPRETED;
	}

	genCmp64(CR4, MIPS_GET_RA(mips), MIPS_GET_RB(mips));

	return branch(MIPS_GET_IMMED(mips), EQ, 0, 1);
}

static int BNEL(MIPS_instr mips){

	if(CANT_COMPILE_DELAY()){
		genCallInterp(mips);
		return INTERPRETED;
	}

	genCmp64(CR4, MIPS_GET_RA(mips), MIPS_GET_RB(mips));

	return branch(MIPS_GET_IMMED(mips), NE, 0, 1);
}

static int BLEZL(MIPS_instr mips){

	if(CANT_COMPILE_DELAY()){
		genCallInterp(mips);
		return INTERPRETED;
	}

	genCmpi64(CR4, MIPS_GET_RA(mips), 0);

	return branch(MIPS_GET_IMMED(mips), LE, 0, 1);
}

static int BGTZL(MIPS_instr mips){

	if(CANT_COMPILE_DELAY()){
		genCallInterp(mips);
		return INTERPRETED;
	}

	genCmpi64(CR4, MIPS_GET_RA(mips), 0);

	return branch(MIPS_GET_IMMED(mips), GT, 0, 1);
}

#if defined(AG_ALU_PPC) && !defined(INTERPRET_DW) && !defined(INTERPRET_DADDIU)
extern int DADDIU(MIPS_instr) __asm__("ag_convert_DADDIU");
extern int DADDI(MIPS_instr) __asm__("ag_convert_DADDIU");
#else
static int DADDIU(MIPS_instr mips){
#if defined(INTERPRET_DW) || defined(INTERPRET_DADDIU)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_DW || INTERPRET_DADDIU

	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips);
	short immed = MIPS_GET_IMMED(mips);

	if(!_rs) return ADDIU(mips);	// loads a number
	RegMapping rs = mapRegister64(_rs);
	RegMapping rt = mapConstant64New(_rt, isRegisterConstant(_rs));
	setRegisterConstant64(_rt, getRegisterConstant64(_rs) + immed);

	// Add the immediate to the LSW
	GEN_ADDIC(rt.lo, rs.lo, immed);
	// Add the MSW with the sign-extension and the carry
	if(immed < 0){
		GEN_ADDME(rt.hi, rs.hi);
	} else {
		GEN_ADDZE(rt.hi, rs.hi);
	}
	return CONVERT_SUCCESS;
#endif
}

static int DADDI(MIPS_instr mips){
	return DADDIU(mips);
}
#endif

static int LDL(MIPS_instr mips){
#ifdef INTERPRET_LDL
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_LDL
	genCallDynaMem(MEM_LDL, 1, 0, MIPS_GET_RS(mips), MIPS_GET_RT(mips), MIPS_GET_IMMED(mips));
	genNarrowCheck(MEM_LDL, MIPS_GET_RT(mips));
	return CONVERT_SUCCESS;
#endif
}

static int LDR(MIPS_instr mips){
#ifdef INTERPRET_LDR
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_LDR
	genCallDynaMem(MEM_LDR, 1, 0, MIPS_GET_RS(mips), MIPS_GET_RT(mips), MIPS_GET_IMMED(mips));
	genNarrowCheck(MEM_LDR, MIPS_GET_RT(mips));
	return CONVERT_SUCCESS;
#endif
}

static int LB(MIPS_instr mips){
#ifdef INTERPRET_LB
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_LB
	int count = 1;
	int reverse = 0;
	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips);
	short immed = MIPS_GET_IMMED(mips);

#ifdef FASTMEM
	if(!isDelaySlot && has_next_src() && !is_j_dst(1)){
		MIPS_instr peek = peek_next_src();
		if(MIPS_GET_OPCODE(peek) == MIPS_OPCODE_LB && MIPS_GET_RS(peek) == _rs && MIPS_GET_RS(peek) != _rt){
			if(MIPS_GET_RT(peek) == _rt + 1 && (short)MIPS_GET_IMMED(peek) == immed + 1){
				mips = get_next_src();
				count++;
				while(has_next_src() && !is_j_dst(1)){
					peek = peek_next_src();
					if(MIPS_GET_OPCODE(peek) != MIPS_OPCODE_LB)
						break;
					if(MIPS_GET_RS(peek) != MIPS_GET_RS(mips))
						break;
					if(MIPS_GET_RS(peek) == MIPS_GET_RT(mips))
						break;
					if(MIPS_GET_RT(peek) != MIPS_GET_RT(mips) + 1)
						break;
					if((short)MIPS_GET_IMMED(peek) != (short)MIPS_GET_IMMED(mips) + 1)
						break;
					mips = get_next_src();
					count++;
				}
			} else if(MIPS_GET_RT(peek) == _rt - 1 && (short)MIPS_GET_IMMED(peek) == immed - 1){
				mips = get_next_src();
				count++;
				while(has_next_src() && !is_j_dst(1)){
					peek = peek_next_src();
					if(MIPS_GET_OPCODE(peek) != MIPS_OPCODE_LB)
						break;
					if(MIPS_GET_RS(peek) != MIPS_GET_RS(mips))
						break;
					if(MIPS_GET_RS(peek) == MIPS_GET_RT(mips))
						break;
					if(MIPS_GET_RT(peek) != MIPS_GET_RT(mips) - 1)
						break;
					if((short)MIPS_GET_IMMED(peek) != (short)MIPS_GET_IMMED(mips) - 1)
						break;
					mips = get_next_src();
					count++;
				}
				reverse = 1;
				_rt = MIPS_GET_RT(mips);
				immed = MIPS_GET_IMMED(mips);
			}
		}
	}
#endif

	genCallDynaMem(MEM_LB, count, reverse, _rs, _rt, immed);
	return CONVERT_SUCCESS;
#endif
}

static int LH(MIPS_instr mips){
#ifdef INTERPRET_LH
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_LH
	int count = 1;
	int reverse = 0;
	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips);
	short immed = MIPS_GET_IMMED(mips);

#ifdef FASTMEM
	if(!isDelaySlot && has_next_src() && !is_j_dst(1)){
		MIPS_instr peek = peek_next_src();
		if(MIPS_GET_OPCODE(peek) == MIPS_OPCODE_LH && MIPS_GET_RS(peek) == _rs && MIPS_GET_RS(peek) != _rt){
			if(MIPS_GET_RT(peek) == _rt + 1 && (short)MIPS_GET_IMMED(peek) == immed + 2){
				mips = get_next_src();
				count++;
				while(has_next_src() && !is_j_dst(1)){
					peek = peek_next_src();
					if(MIPS_GET_OPCODE(peek) != MIPS_OPCODE_LH)
						break;
					if(MIPS_GET_RS(peek) != MIPS_GET_RS(mips))
						break;
					if(MIPS_GET_RS(peek) == MIPS_GET_RT(mips))
						break;
					if(MIPS_GET_RT(peek) != MIPS_GET_RT(mips) + 1)
						break;
					if((short)MIPS_GET_IMMED(peek) != (short)MIPS_GET_IMMED(mips) + 2)
						break;
					mips = get_next_src();
					count++;
				}
			} else if(MIPS_GET_RT(peek) == _rt - 1 && (short)MIPS_GET_IMMED(peek) == immed - 2){
				mips = get_next_src();
				count++;
				while(has_next_src() && !is_j_dst(1)){
					peek = peek_next_src();
					if(MIPS_GET_OPCODE(peek) != MIPS_OPCODE_LH)
						break;
					if(MIPS_GET_RS(peek) != MIPS_GET_RS(mips))
						break;
					if(MIPS_GET_RS(peek) == MIPS_GET_RT(mips))
						break;
					if(MIPS_GET_RT(peek) != MIPS_GET_RT(mips) - 1)
						break;
					if((short)MIPS_GET_IMMED(peek) != (short)MIPS_GET_IMMED(mips) - 2)
						break;
					mips = get_next_src();
					count++;
				}
				reverse = 1;
				_rt = MIPS_GET_RT(mips);
				immed = MIPS_GET_IMMED(mips);
			}
		}
	}
#endif

	genCallDynaMem(MEM_LH, count, reverse, _rs, _rt, immed);
	return CONVERT_SUCCESS;
#endif
}

static int LWL(MIPS_instr mips){
#ifdef INTERPRET_LWL
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_LWL
	genCallDynaMem(MEM_LWL, 1, 0, MIPS_GET_RS(mips), MIPS_GET_RT(mips), MIPS_GET_IMMED(mips));
	return CONVERT_SUCCESS;
#endif
}

static int LW(MIPS_instr mips){
#ifdef INTERPRET_LW
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_LW
	int count = 1;
	int reverse = 0;
	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips);
	short immed = MIPS_GET_IMMED(mips);

#ifdef FASTMEM
	if(!isDelaySlot && has_next_src() && !is_j_dst(1)){
		MIPS_instr peek = peek_next_src();
		if(MIPS_GET_OPCODE(peek) == MIPS_OPCODE_LW && MIPS_GET_RS(peek) == _rs && MIPS_GET_RS(peek) != _rt){
			if(MIPS_GET_RT(peek) == _rt + 1 && (short)MIPS_GET_IMMED(peek) == immed + 4){
				mips = get_next_src();
				count++;
				while(has_next_src() && !is_j_dst(1)){
					peek = peek_next_src();
					if(MIPS_GET_OPCODE(peek) != MIPS_OPCODE_LW)
						break;
					if(MIPS_GET_RS(peek) != MIPS_GET_RS(mips))
						break;
					if(MIPS_GET_RS(peek) == MIPS_GET_RT(mips))
						break;
					if(MIPS_GET_RT(peek) != MIPS_GET_RT(mips) + 1)
						break;
					if((short)MIPS_GET_IMMED(peek) != (short)MIPS_GET_IMMED(mips) + 4)
						break;
					mips = get_next_src();
					count++;
				}
			} else if(MIPS_GET_RT(peek) == _rt - 1 && (short)MIPS_GET_IMMED(peek) == immed - 4){
				mips = get_next_src();
				count++;
				while(has_next_src() && !is_j_dst(1)){
					peek = peek_next_src();
					if(MIPS_GET_OPCODE(peek) != MIPS_OPCODE_LW)
						break;
					if(MIPS_GET_RS(peek) != MIPS_GET_RS(mips))
						break;
					if(MIPS_GET_RS(peek) == MIPS_GET_RT(mips))
						break;
					if(MIPS_GET_RT(peek) != MIPS_GET_RT(mips) - 1)
						break;
					if((short)MIPS_GET_IMMED(peek) != (short)MIPS_GET_IMMED(mips) - 4)
						break;
					mips = get_next_src();
					count++;
				}
				reverse = 1;
				_rt = MIPS_GET_RT(mips);
				immed = MIPS_GET_IMMED(mips);
			}
		}
	}
#endif

	genCallDynaMem(MEM_LW, count, reverse, _rs, _rt, immed);
	return CONVERT_SUCCESS;
#endif
}

static int LBU(MIPS_instr mips){
#ifdef INTERPRET_LBU
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_LBU
	int count = 1;
	int reverse = 0;
	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips);
	short immed = MIPS_GET_IMMED(mips);

#ifdef FASTMEM
	if(!isDelaySlot && has_next_src() && !is_j_dst(1)){
		MIPS_instr peek = peek_next_src();
		if(MIPS_GET_OPCODE(peek) == MIPS_OPCODE_LBU && MIPS_GET_RS(peek) == _rs && MIPS_GET_RS(peek) != _rt){
			if(MIPS_GET_RT(peek) == _rt + 1 && (short)MIPS_GET_IMMED(peek) == immed + 1){
				mips = get_next_src();
				count++;
				while(has_next_src() && !is_j_dst(1)){
					peek = peek_next_src();
					if(MIPS_GET_OPCODE(peek) != MIPS_OPCODE_LBU)
						break;
					if(MIPS_GET_RS(peek) != MIPS_GET_RS(mips))
						break;
					if(MIPS_GET_RS(peek) == MIPS_GET_RT(mips))
						break;
					if(MIPS_GET_RT(peek) != MIPS_GET_RT(mips) + 1)
						break;
					if((short)MIPS_GET_IMMED(peek) != (short)MIPS_GET_IMMED(mips) + 1)
						break;
					mips = get_next_src();
					count++;
				}
			} else if(MIPS_GET_RT(peek) == _rt - 1 && (short)MIPS_GET_IMMED(peek) == immed - 1){
				mips = get_next_src();
				count++;
				while(has_next_src() && !is_j_dst(1)){
					peek = peek_next_src();
					if(MIPS_GET_OPCODE(peek) != MIPS_OPCODE_LBU)
						break;
					if(MIPS_GET_RS(peek) != MIPS_GET_RS(mips))
						break;
					if(MIPS_GET_RS(peek) == MIPS_GET_RT(mips))
						break;
					if(MIPS_GET_RT(peek) != MIPS_GET_RT(mips) - 1)
						break;
					if((short)MIPS_GET_IMMED(peek) != (short)MIPS_GET_IMMED(mips) - 1)
						break;
					mips = get_next_src();
					count++;
				}
				reverse = 1;
				_rt = MIPS_GET_RT(mips);
				immed = MIPS_GET_IMMED(mips);
			}
		}
	}
#endif

	genCallDynaMem(MEM_LBU, count, reverse, _rs, _rt, immed);
	return CONVERT_SUCCESS;
#endif
}

static int LHU(MIPS_instr mips){
#ifdef INTERPRET_LHU
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_LHU
	int count = 1;
	int reverse = 0;
	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips);
	short immed = MIPS_GET_IMMED(mips);

#ifdef FASTMEM
	if(!isDelaySlot && has_next_src() && !is_j_dst(1)){
		MIPS_instr peek = peek_next_src();
		if(MIPS_GET_OPCODE(peek) == MIPS_OPCODE_LHU && MIPS_GET_RS(peek) == _rs && MIPS_GET_RS(peek) != _rt){
			if(MIPS_GET_RT(peek) == _rt + 1 && (short)MIPS_GET_IMMED(peek) == immed + 2){
				mips = get_next_src();
				count++;
				while(has_next_src() && !is_j_dst(1)){
					peek = peek_next_src();
					if(MIPS_GET_OPCODE(peek) != MIPS_OPCODE_LHU)
						break;
					if(MIPS_GET_RS(peek) != MIPS_GET_RS(mips))
						break;
					if(MIPS_GET_RS(peek) == MIPS_GET_RT(mips))
						break;
					if(MIPS_GET_RT(peek) != MIPS_GET_RT(mips) + 1)
						break;
					if((short)MIPS_GET_IMMED(peek) != (short)MIPS_GET_IMMED(mips) + 2)
						break;
					mips = get_next_src();
					count++;
				}
			} else if(MIPS_GET_RT(peek) == _rt - 1 && (short)MIPS_GET_IMMED(peek) == immed - 2){
				mips = get_next_src();
				count++;
				while(has_next_src() && !is_j_dst(1)){
					peek = peek_next_src();
					if(MIPS_GET_OPCODE(peek) != MIPS_OPCODE_LHU)
						break;
					if(MIPS_GET_RS(peek) != MIPS_GET_RS(mips))
						break;
					if(MIPS_GET_RS(peek) == MIPS_GET_RT(mips))
						break;
					if(MIPS_GET_RT(peek) != MIPS_GET_RT(mips) - 1)
						break;
					if((short)MIPS_GET_IMMED(peek) != (short)MIPS_GET_IMMED(mips) - 2)
						break;
					mips = get_next_src();
					count++;
				}
				reverse = 1;
				_rt = MIPS_GET_RT(mips);
				immed = MIPS_GET_IMMED(mips);
			}
		}
	}
#endif

	genCallDynaMem(MEM_LHU, count, reverse, _rs, _rt, immed);
	return CONVERT_SUCCESS;
#endif
}

static int LWR(MIPS_instr mips){
#ifdef INTERPRET_LWR
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_LWR
	genCallDynaMem(MEM_LWR, 1, 0, MIPS_GET_RS(mips), MIPS_GET_RT(mips), MIPS_GET_IMMED(mips));
	return CONVERT_SUCCESS;
#endif
}

static int LWU(MIPS_instr mips){
#ifdef INTERPRET_LWU
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_LWU
	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips);
	short immed = MIPS_GET_IMMED(mips);

	genCallDynaMem(MEM_LWU, 1, 0, _rs, _rt, immed);
	genNarrowCheck(MEM_LWU, _rt);
	return CONVERT_SUCCESS;
#endif
}

static int SB(MIPS_instr mips){
#ifdef INTERPRET_SB
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_SB
	int count = 1;
	int reverse = 0;
	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips);
	short immed = MIPS_GET_IMMED(mips);

#ifdef FASTMEM
	if(!isDelaySlot && has_next_src() && !is_j_dst(1)){
		MIPS_instr peek = peek_next_src();
		if(MIPS_GET_OPCODE(peek) == MIPS_OPCODE_SB && MIPS_GET_RS(peek) == _rs){
			if(MIPS_GET_RT(peek) == _rt + 1 && (short)MIPS_GET_IMMED(peek) == immed + 1){
				mips = get_next_src();
				count++;
				while(has_next_src() && !is_j_dst(1)){
					peek = peek_next_src();
					if(MIPS_GET_OPCODE(peek) != MIPS_OPCODE_SB)
						break;
					if(MIPS_GET_RS(peek) != MIPS_GET_RS(mips))
						break;
					if(MIPS_GET_RT(peek) != MIPS_GET_RT(mips) + 1)
						break;
					if((short)MIPS_GET_IMMED(peek) != (short)MIPS_GET_IMMED(mips) + 1)
						break;
					mips = get_next_src();
					count++;
				}
			} else if(MIPS_GET_RT(peek) == _rt - 1 && (short)MIPS_GET_IMMED(peek) == immed - 1){
				mips = get_next_src();
				count++;
				while(has_next_src() && !is_j_dst(1)){
					peek = peek_next_src();
					if(MIPS_GET_OPCODE(peek) != MIPS_OPCODE_SB)
						break;
					if(MIPS_GET_RS(peek) != MIPS_GET_RS(mips))
						break;
					if(MIPS_GET_RT(peek) != MIPS_GET_RT(mips) - 1)
						break;
					if((short)MIPS_GET_IMMED(peek) != (short)MIPS_GET_IMMED(mips) - 1)
						break;
					mips = get_next_src();
					count++;
				}
				reverse = 1;
				_rt = MIPS_GET_RT(mips);
				immed = MIPS_GET_IMMED(mips);
			}
		}
	}
#endif

	genCallDynaMem(MEM_SB, count, reverse, _rs, _rt, immed);
	return CONVERT_SUCCESS;
#endif
}

static int SH(MIPS_instr mips){
#ifdef INTERPRET_SH
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_SH
	int count = 1;
	int reverse = 0;
	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips);
	short immed = MIPS_GET_IMMED(mips);

#ifdef FASTMEM
	if(!isDelaySlot && has_next_src() && !is_j_dst(1)){
		MIPS_instr peek = peek_next_src();
		if(MIPS_GET_OPCODE(peek) == MIPS_OPCODE_SH && MIPS_GET_RS(peek) == _rs){
			if(MIPS_GET_RT(peek) == _rt + 1 && (short)MIPS_GET_IMMED(peek) == immed + 2){
				mips = get_next_src();
				count++;
				while(has_next_src() && !is_j_dst(1)){
					peek = peek_next_src();
					if(MIPS_GET_OPCODE(peek) != MIPS_OPCODE_SH)
						break;
					if(MIPS_GET_RS(peek) != MIPS_GET_RS(mips))
						break;
					if(MIPS_GET_RT(peek) != MIPS_GET_RT(mips) + 1)
						break;
					if((short)MIPS_GET_IMMED(peek) != (short)MIPS_GET_IMMED(mips) + 2)
						break;
					mips = get_next_src();
					count++;
				}
			} else if(MIPS_GET_RT(peek) == _rt - 1 && (short)MIPS_GET_IMMED(peek) == immed - 2){
				mips = get_next_src();
				count++;
				while(has_next_src() && !is_j_dst(1)){
					peek = peek_next_src();
					if(MIPS_GET_OPCODE(peek) != MIPS_OPCODE_SH)
						break;
					if(MIPS_GET_RS(peek) != MIPS_GET_RS(mips))
						break;
					if(MIPS_GET_RT(peek) != MIPS_GET_RT(mips) - 1)
						break;
					if((short)MIPS_GET_IMMED(peek) != (short)MIPS_GET_IMMED(mips) - 2)
						break;
					mips = get_next_src();
					count++;
				}
				reverse = 1;
				_rt = MIPS_GET_RT(mips);
				immed = MIPS_GET_IMMED(mips);
			}
		}
	}
#endif

	genCallDynaMem(MEM_SH, count, reverse, _rs, _rt, immed);
	return CONVERT_SUCCESS;
#endif
}

static int SWL(MIPS_instr mips){
#ifdef INTERPRET_SWL
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_SWL
	genCallDynaMem(MEM_SWL, 1, 0, MIPS_GET_RS(mips), MIPS_GET_RT(mips), MIPS_GET_IMMED(mips));
	return CONVERT_SUCCESS;
#endif
}

static int SW(MIPS_instr mips){
#ifdef INTERPRET_SW
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_SW
	int count = 1;
	int reverse = 0;
	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips);
	short immed = MIPS_GET_IMMED(mips);

#ifdef FASTMEM
	if(!isDelaySlot && has_next_src() && !is_j_dst(1)){
		MIPS_instr peek = peek_next_src();
		if(MIPS_GET_OPCODE(peek) == MIPS_OPCODE_SW && MIPS_GET_RS(peek) == _rs){
			if(MIPS_GET_RT(peek) == _rt + 1 && (short)MIPS_GET_IMMED(peek) == immed + 4){
				mips = get_next_src();
				count++;
				while(has_next_src() && !is_j_dst(1)){
					peek = peek_next_src();
					if(MIPS_GET_OPCODE(peek) != MIPS_OPCODE_SW)
						break;
					if(MIPS_GET_RS(peek) != MIPS_GET_RS(mips))
						break;
					if(MIPS_GET_RT(peek) != MIPS_GET_RT(mips) + 1)
						break;
					if((short)MIPS_GET_IMMED(peek) != (short)MIPS_GET_IMMED(mips) + 4)
						break;
					mips = get_next_src();
					count++;
				}
			} else if(MIPS_GET_RT(peek) == _rt - 1 && (short)MIPS_GET_IMMED(peek) == immed - 4){
				mips = get_next_src();
				count++;
				while(has_next_src() && !is_j_dst(1)){
					peek = peek_next_src();
					if(MIPS_GET_OPCODE(peek) != MIPS_OPCODE_SW)
						break;
					if(MIPS_GET_RS(peek) != MIPS_GET_RS(mips))
						break;
					if(MIPS_GET_RT(peek) != MIPS_GET_RT(mips) - 1)
						break;
					if((short)MIPS_GET_IMMED(peek) != (short)MIPS_GET_IMMED(mips) - 4)
						break;
					mips = get_next_src();
					count++;
				}
				reverse = 1;
				_rt = MIPS_GET_RT(mips);
				immed = MIPS_GET_IMMED(mips);
			}
		}
	}
#endif

	genCallDynaMem(MEM_SW, count, reverse, _rs, _rt, immed);
	return CONVERT_SUCCESS;
#endif
}

static int SDL(MIPS_instr mips){
#ifdef INTERPRET_SDL
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_SDL
	genCallDynaMem(MEM_SDL, 1, 0, MIPS_GET_RS(mips), MIPS_GET_RT(mips), MIPS_GET_IMMED(mips));
	return CONVERT_SUCCESS;
#endif
}

static int SDR(MIPS_instr mips){
#ifdef INTERPRET_SDR
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_SDR
	genCallDynaMem(MEM_SDR, 1, 0, MIPS_GET_RS(mips), MIPS_GET_RT(mips), MIPS_GET_IMMED(mips));
	return CONVERT_SUCCESS;
#endif
}

static int SWR(MIPS_instr mips){
#ifdef INTERPRET_SWR
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_SWR
	genCallDynaMem(MEM_SWR, 1, 0, MIPS_GET_RS(mips), MIPS_GET_RT(mips), MIPS_GET_IMMED(mips));
	return CONVERT_SUCCESS;
#endif
}

static int LD(MIPS_instr mips){
#ifdef INTERPRET_LD
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_LD
	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips);
	short immed = MIPS_GET_IMMED(mips);

	genCallDynaMem(MEM_LD, 1, 0, _rs, _rt, immed);
	genNarrowCheck(MEM_LD, _rt);
	return CONVERT_SUCCESS;
#endif
}

static int SD(MIPS_instr mips){
#ifdef INTERPRET_SD
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_SD
	int count = 1;
	int reverse = 0;
	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips);
	short immed = MIPS_GET_IMMED(mips);

#ifdef FASTMEM
	if(!isDelaySlot && has_next_src() && !is_j_dst(1)){
		MIPS_instr peek = peek_next_src();
		if(MIPS_GET_OPCODE(peek) == MIPS_OPCODE_SD && MIPS_GET_RS(peek) == _rs){
			if(MIPS_GET_RT(peek) == _rt + 1 && (short)MIPS_GET_IMMED(peek) == immed + 8){
				mips = get_next_src();
				count++;
				while(has_next_src() && !is_j_dst(1)){
					peek = peek_next_src();
					if(MIPS_GET_OPCODE(peek) != MIPS_OPCODE_SD)
						break;
					if(MIPS_GET_RS(peek) != MIPS_GET_RS(mips))
						break;
					if(MIPS_GET_RT(peek) != MIPS_GET_RT(mips) + 1)
						break;
					if((short)MIPS_GET_IMMED(peek) != (short)MIPS_GET_IMMED(mips) + 8)
						break;
					mips = get_next_src();
					count++;
				}
			} else if(MIPS_GET_RT(peek) == _rt - 1 && (short)MIPS_GET_IMMED(peek) == immed - 8){
				mips = get_next_src();
				count++;
				while(has_next_src() && !is_j_dst(1)){
					peek = peek_next_src();
					if(MIPS_GET_OPCODE(peek) != MIPS_OPCODE_SD)
						break;
					if(MIPS_GET_RS(peek) != MIPS_GET_RS(mips))
						break;
					if(MIPS_GET_RT(peek) != MIPS_GET_RT(mips) - 1)
						break;
					if((short)MIPS_GET_IMMED(peek) != (short)MIPS_GET_IMMED(mips) - 8)
						break;
					mips = get_next_src();
					count++;
				}
				reverse = 1;
				_rt = MIPS_GET_RT(mips);
				immed = MIPS_GET_IMMED(mips);
			}
		}
	}
#endif

	genCallDynaMem(MEM_SD, count, reverse, _rs, _rt, immed);
	return CONVERT_SUCCESS;
#endif
}

static int LWC1(MIPS_instr mips){
#ifdef INTERPRET_LWC1
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_LWC1
	int count = 1;
	int reverse = 0;
	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips);
	short immed = MIPS_GET_IMMED(mips);

#ifdef FASTMEM
	if(!isDelaySlot && has_next_src() && !is_j_dst(1)){
		MIPS_instr peek = peek_next_src();
		if(MIPS_GET_OPCODE(peek) == MIPS_OPCODE_LWC1 && MIPS_GET_RS(peek) == _rs){
			if(MIPS_GET_RT(peek) == _rt + 2 && (short)MIPS_GET_IMMED(peek) == immed + 4){
				mips = get_next_src();
				count++;
				while(has_next_src() && !is_j_dst(1)){
					peek = peek_next_src();
					if(MIPS_GET_OPCODE(peek) != MIPS_OPCODE_LWC1)
						break;
					if(MIPS_GET_RS(peek) != MIPS_GET_RS(mips))
						break;
					if(MIPS_GET_RT(peek) != MIPS_GET_RT(mips) + 2)
						break;
					if((short)MIPS_GET_IMMED(peek) != (short)MIPS_GET_IMMED(mips) + 4)
						break;
					mips = get_next_src();
					count++;
				}
			} else if(MIPS_GET_RT(peek) == _rt - 2 && (short)MIPS_GET_IMMED(peek) == immed - 4){
				mips = get_next_src();
				count++;
				while(has_next_src() && !is_j_dst(1)){
					peek = peek_next_src();
					if(MIPS_GET_OPCODE(peek) != MIPS_OPCODE_LWC1)
						break;
					if(MIPS_GET_RS(peek) != MIPS_GET_RS(mips))
						break;
					if(MIPS_GET_RT(peek) != MIPS_GET_RT(mips) - 2)
						break;
					if((short)MIPS_GET_IMMED(peek) != (short)MIPS_GET_IMMED(mips) - 4)
						break;
					mips = get_next_src();
					count++;
				}
				reverse = 1;
				_rt = MIPS_GET_RT(mips);
				immed = MIPS_GET_IMMED(mips);
			}
		}
	}
#endif

	genCallDynaMem(MEM_LWC1, count, reverse, _rs, _rt, immed);
	return CONVERT_SUCCESS;
#endif
}

static int LDC1(MIPS_instr mips){
#ifdef INTERPRET_LDC1
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_LDC1
	int count = 1;
	int reverse = 0;
	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips);
	short immed = MIPS_GET_IMMED(mips);

#ifdef FASTMEM
	if(!isDelaySlot && has_next_src() && !is_j_dst(1)){
		MIPS_instr peek = peek_next_src();
		if(MIPS_GET_OPCODE(peek) == MIPS_OPCODE_LDC1 && MIPS_GET_RS(peek) == _rs){
			if(MIPS_GET_RT(peek) == _rt + 2 && (short)MIPS_GET_IMMED(peek) == immed + 8){
				mips = get_next_src();
				count++;
				while(has_next_src() && !is_j_dst(1)){
					peek = peek_next_src();
					if(MIPS_GET_OPCODE(peek) != MIPS_OPCODE_LDC1)
						break;
					if(MIPS_GET_RS(peek) != MIPS_GET_RS(mips))
						break;
					if(MIPS_GET_RT(peek) != MIPS_GET_RT(mips) + 2)
						break;
					if((short)MIPS_GET_IMMED(peek) != (short)MIPS_GET_IMMED(mips) + 8)
						break;
					mips = get_next_src();
					count++;
				}
			} else if(MIPS_GET_RT(peek) == _rt - 2 && (short)MIPS_GET_IMMED(peek) == immed - 8){
				mips = get_next_src();
				count++;
				while(has_next_src() && !is_j_dst(1)){
					peek = peek_next_src();
					if(MIPS_GET_OPCODE(peek) != MIPS_OPCODE_LDC1)
						break;
					if(MIPS_GET_RS(peek) != MIPS_GET_RS(mips))
						break;
					if(MIPS_GET_RT(peek) != MIPS_GET_RT(mips) - 2)
						break;
					if((short)MIPS_GET_IMMED(peek) != (short)MIPS_GET_IMMED(mips) - 8)
						break;
					mips = get_next_src();
					count++;
				}
				reverse = 1;
				_rt = MIPS_GET_RT(mips);
				immed = MIPS_GET_IMMED(mips);
			}
		}
	}
#endif

	genCallDynaMem(MEM_LDC1, count, reverse, _rs, _rt, immed);
	return CONVERT_SUCCESS;
#endif
}

static int SWC1(MIPS_instr mips){
#ifdef INTERPRET_SWC1
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_SWC1
	int count = 1;
	int reverse = 0;
	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips);
	short immed = MIPS_GET_IMMED(mips);

#ifdef FASTMEM
	if(!isDelaySlot && has_next_src() && !is_j_dst(1)){
		MIPS_instr peek = peek_next_src();
		if(MIPS_GET_OPCODE(peek) == MIPS_OPCODE_SWC1 && MIPS_GET_RS(peek) == _rs){
			if(MIPS_GET_RT(peek) == _rt + 2 && (short)MIPS_GET_IMMED(peek) == immed + 4){
				mips = get_next_src();
				count++;
				while(has_next_src() && !is_j_dst(1)){
					peek = peek_next_src();
					if(MIPS_GET_OPCODE(peek) != MIPS_OPCODE_SWC1)
						break;
					if(MIPS_GET_RS(peek) != MIPS_GET_RS(mips))
						break;
					if(MIPS_GET_RT(peek) != MIPS_GET_RT(mips) + 2)
						break;
					if((short)MIPS_GET_IMMED(peek) != (short)MIPS_GET_IMMED(mips) + 4)
						break;
					mips = get_next_src();
					count++;
				}
			} else if(MIPS_GET_RT(peek) == _rt - 2 && (short)MIPS_GET_IMMED(peek) == immed - 4){
				mips = get_next_src();
				count++;
				while(has_next_src() && !is_j_dst(1)){
					peek = peek_next_src();
					if(MIPS_GET_OPCODE(peek) != MIPS_OPCODE_SWC1)
						break;
					if(MIPS_GET_RS(peek) != MIPS_GET_RS(mips))
						break;
					if(MIPS_GET_RT(peek) != MIPS_GET_RT(mips) - 2)
						break;
					if((short)MIPS_GET_IMMED(peek) != (short)MIPS_GET_IMMED(mips) - 4)
						break;
					mips = get_next_src();
					count++;
				}
				reverse = 1;
				_rt = MIPS_GET_RT(mips);
				immed = MIPS_GET_IMMED(mips);
			}
		}
	}
#endif

	genCallDynaMem(MEM_SWC1, count, reverse, _rs, _rt, immed);
	return CONVERT_SUCCESS;
#endif
}

static int SDC1(MIPS_instr mips){
#ifdef INTERPRET_SDC1
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_SDC1
	int count = 1;
	int reverse = 0;
	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips);
	short immed = MIPS_GET_IMMED(mips);

#ifdef FASTMEM
	if(!isDelaySlot && has_next_src() && !is_j_dst(1)){
		MIPS_instr peek = peek_next_src();
		if(MIPS_GET_OPCODE(peek) == MIPS_OPCODE_SDC1 && MIPS_GET_RS(peek) == _rs){
			if(MIPS_GET_RT(peek) == _rt + 2 && (short)MIPS_GET_IMMED(peek) == immed + 8){
				mips = get_next_src();
				count++;
				while(has_next_src() && !is_j_dst(1)){
					peek = peek_next_src();
					if(MIPS_GET_OPCODE(peek) != MIPS_OPCODE_SDC1)
						break;
					if(MIPS_GET_RS(peek) != MIPS_GET_RS(mips))
						break;
					if(MIPS_GET_RT(peek) != MIPS_GET_RT(mips) + 2)
						break;
					if((short)MIPS_GET_IMMED(peek) != (short)MIPS_GET_IMMED(mips) + 8)
						break;
					mips = get_next_src();
					count++;
				}
			} else if(MIPS_GET_RT(peek) == _rt - 2 && (short)MIPS_GET_IMMED(peek) == immed - 8){
				mips = get_next_src();
				count++;
				while(has_next_src() && !is_j_dst(1)){
					peek = peek_next_src();
					if(MIPS_GET_OPCODE(peek) != MIPS_OPCODE_SDC1)
						break;
					if(MIPS_GET_RS(peek) != MIPS_GET_RS(mips))
						break;
					if(MIPS_GET_RT(peek) != MIPS_GET_RT(mips) - 2)
						break;
					if((short)MIPS_GET_IMMED(peek) != (short)MIPS_GET_IMMED(mips) - 8)
						break;
					mips = get_next_src();
					count++;
				}
				reverse = 1;
				_rt = MIPS_GET_RT(mips);
				immed = MIPS_GET_IMMED(mips);
			}
		}
	}
#endif

	genCallDynaMem(MEM_SDC1, count, reverse, _rs, _rt, immed);
	return CONVERT_SUCCESS;
#endif
}

static int CACHE(MIPS_instr mips){
	return CONVERT_ERROR;
}

static int LL(MIPS_instr mips){
#ifdef INTERPRET_LL
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_LL
	genCallDynaMem(MEM_LL, 1, 0, MIPS_GET_RS(mips), MIPS_GET_RT(mips), MIPS_GET_IMMED(mips));
	return CONVERT_SUCCESS;
#endif
}

static int SC(MIPS_instr mips){
#ifdef INTERPRET_SC
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_SC
	genCallDynaMem(MEM_SC, 1, 0, MIPS_GET_RS(mips), MIPS_GET_RT(mips), MIPS_GET_IMMED(mips));
	return CONVERT_SUCCESS;
#endif
}

// -- Special Functions --

#ifdef AG_ALU_PPC
extern int SLL(MIPS_instr) __asm__("ag_convert_SLL");
extern int SRL(MIPS_instr) __asm__("ag_convert_SRL");
extern int SRA(MIPS_instr) __asm__("ag_convert_SRA");
extern int SLLV(MIPS_instr) __asm__("ag_convert_SLLV");
extern int SRLV(MIPS_instr) __asm__("ag_convert_SRLV");
extern int SRAV(MIPS_instr) __asm__("ag_convert_SRAV");
#else
static int SLL(MIPS_instr mips){
	int _rt = MIPS_GET_RT(mips), _rd = MIPS_GET_RD(mips);
	int sa = MIPS_GET_SA(mips);

	int rt = mapRegister(_rt);
	int rd = mapConstantNew(_rd, isRegisterConstant(_rt), 1);
	setRegisterConstant(_rd, (unsigned long)getRegisterConstant(_rt) << sa);

	GEN_SLWI(rd, rt, sa);
	return CONVERT_SUCCESS;
}

static int SRL(MIPS_instr mips){
	int _rt = MIPS_GET_RT(mips), _rd = MIPS_GET_RD(mips);
	int sa = MIPS_GET_SA(mips);

	int rt = mapRegister(_rt);
	int rd = mapConstantNew(_rd, isRegisterConstant(_rt), 1);
	setRegisterConstant(_rd, (unsigned long)getRegisterConstant(_rt) >> sa);

	GEN_SRWI(rd, rt, sa);
	return CONVERT_SUCCESS;
}

static int SRA(MIPS_instr mips){
	int _rt = MIPS_GET_RT(mips), _rd = MIPS_GET_RD(mips);
	int sa = MIPS_GET_SA(mips);

	int rt = mapRegister(_rt);
	int rd = mapConstantNew(_rd, isRegisterConstant(_rt), 1);
	setRegisterConstant(_rd, getRegisterConstant(_rt) >> sa);

	GEN_SRAWI(rd, rt, sa);
	return CONVERT_SUCCESS;
}

static int SLLV(MIPS_instr mips){
	int _rt = MIPS_GET_RT(mips), _rs = MIPS_GET_RS(mips), _rd = MIPS_GET_RD(mips);

	int rt = mapRegister(_rt);
	int rs = mapRegister(_rs);
	int rd = mapConstantNew(_rd, isRegisterConstant(_rt) && isRegisterConstant(_rs), 1);
	setRegisterConstant(_rd, (unsigned long)getRegisterConstant(_rt) << (getRegisterConstant(_rs) & 0x1F));

	GEN_CLRLWI(R0, rs, 27); // Mask the lower 5-bits of rs
	GEN_SLW(rd, rt, R0);
	return CONVERT_SUCCESS;
}

static int SRLV(MIPS_instr mips){
	int _rt = MIPS_GET_RT(mips), _rs = MIPS_GET_RS(mips), _rd = MIPS_GET_RD(mips);

	int rt = mapRegister(_rt);
	int rs = mapRegister(_rs);
	int rd = mapConstantNew(_rd, isRegisterConstant(_rt) && isRegisterConstant(_rs), 1);
	setRegisterConstant(_rd, (unsigned long)getRegisterConstant(_rt) >> (getRegisterConstant(_rs) & 0x1F));

	GEN_CLRLWI(R0, rs, 27); // Mask the lower 5-bits of rs
	GEN_SRW(rd, rt, R0);
	return CONVERT_SUCCESS;
}

static int SRAV(MIPS_instr mips){
	int _rt = MIPS_GET_RT(mips), _rs = MIPS_GET_RS(mips), _rd = MIPS_GET_RD(mips);

	int rt = mapRegister(_rt);
	int rs = mapRegister(_rs);
	int rd = mapConstantNew(_rd, isRegisterConstant(_rt) && isRegisterConstant(_rs), 1);
	setRegisterConstant(_rd, getRegisterConstant(_rt) >> (getRegisterConstant(_rs) & 0x1F));

	GEN_CLRLWI(R0, rs, 27); // Mask the lower 5-bits of rs
	GEN_SRAW(rd, rt, R0);
	return CONVERT_SUCCESS;
}
#endif

// JR and JALR need the address from before the delay slot. It stays in its register if the slot cannot write that.
static int slot_keeps(int reg){
	MIPS_instr slot = peek_next_src();
	return !slot || (reg && !mips_is_jump(slot) && MIPS_GET_RT(slot) != reg && MIPS_GET_RD(slot) != reg);
}
static void genJumpReg(int reg){
	if(getRegisterMapping(reg) == MAPPING_NONE){
		flushRegisters();
		genLoadLow(R3, reg);
	} else {
		int host = mapRegister(reg);
		flushRegisters();
		if(host != R3) GEN_MR(R3, host);
	}
	// Count - next_interrupt, which ag_return turns into the clock for that address
	GEN_ADDI(R4, DYNAREG_CLOCK, get_src_ticks());
	GEN_B(add_jump((unsigned long)(&ag_return), 1, 1), 0, 0);
}

static int JR(MIPS_instr mips){
	if(CANT_COMPILE_DELAY()){
		genCallInterp(mips);
		return INTERPRETED;
	}
	
	int rs = MIPS_GET_RS(mips), keep = slot_keeps(rs);
	if(!keep){
		flushRegisters();
		reset_code_addr();
		GEN_STW(mapRegister(MIPS_GET_RS(mips)), offsetof(R4300,local_gpr)+4, DYNAREG_R4300);
	}

	// Check the delay slot, and note how big it is
	PowerPC_instr* preDelay = get_curr_dst();
	check_delaySlot(3);
	int delaySlot = get_curr_dst() - preDelay;

#ifdef INTERPRET_JR
	if(keep) genJumpReg(rs);
	else flushRegisters(), genJumpTo(REG_LOCALRS, JUMPTO_REG);
#else // INTERPRET_JR
	// TODO: jr
#endif

	// Let's still recompile the delay slot in place in case its branched to
	if(delaySlot){ if(is_j_dst(0)){ unget_last_src(); delaySlotNext = 2; } }
	else nop_ignored();

#ifdef INTERPRET_JR
	return INTERPRETED;
#else // INTERPRET_JR
	return CONVER_ERROR;
#endif
}

static int JALR(MIPS_instr mips){
	if(CANT_COMPILE_DELAY()){
		genCallInterp(mips);
		return INTERPRETED;
	}

	int rs = MIPS_GET_RS(mips), keep = slot_keeps(rs) && MIPS_GET_RD(mips) != rs;
	if(!keep){
		flushRegisters();
		reset_code_addr();
		GEN_STW(mapRegister(MIPS_GET_RS(mips)), offsetof(R4300,local_gpr)+4, DYNAREG_R4300);
	}

	// Check the delay slot, and note how big it is
	PowerPC_instr* preDelay = get_curr_dst();
	check_delaySlot(3);
	int delaySlot = get_curr_dst() - preDelay;

	// Set LR to next instruction
	int rd = mapRegisterNew(MIPS_GET_RD(mips));
	// lis	lr, pc@ha(0)
	GEN_LIS(rd, extractUpper16(get_src_pc()+4));
	// la	lr, pc@l(lr)
	GEN_ADDI(rd, rd, extractLower16(get_src_pc()+4));

#ifdef INTERPRET_JALR
	if(keep) genJumpReg(rs);
	else flushRegisters(), genJumpTo(REG_LOCALRS, JUMPTO_REG);
#else // INTERPRET_JALR
	// TODO: jalr
#endif

	// Let's still recompile the delay slot in place in case its branched to
	if(delaySlot){ if(is_j_dst(0)){ unget_last_src(); delaySlotNext = 2; } }
	else nop_ignored();

#ifdef INTERPRET_JALR
	return INTERPRETED;
#else // INTERPRET_JALR
	return CONVERT_ERROR;
#endif
}

static int SYSCALL(MIPS_instr mips){
#ifdef INTERPRET_SYSCALL
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_SYSCALL
	return CONVERT_ERROR;
#endif
}

static int BREAK(MIPS_instr mips){
#ifdef INTERPRET_BREAK
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_BREAK
	return CONVERT_ERROR;
#endif
}

static int SYNC(MIPS_instr mips){
#ifdef INTERPRET_SYNC
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_SYNC
	return CONVERT_SUCCESS;
#endif
}

#if defined(AG_ALU_PPC) && !defined(INTERPRET_HILO)
_Static_assert(MIPS_REG_HI == 32 && MIPS_REG_LO == 33, "PPC HI and LO slots");
extern int MFHI(MIPS_instr) __asm__("ag_convert_MFHI");
extern int MTHI(MIPS_instr) __asm__("ag_convert_MTHI");
extern int MFLO(MIPS_instr) __asm__("ag_convert_MFLO");
extern int MTLO(MIPS_instr) __asm__("ag_convert_MTLO");
#else
static int MFHI(MIPS_instr mips){
#ifdef INTERPRET_HILO
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_HILO

	int _rd = MIPS_GET_RD(mips);

	if(isRegisterNarrow(MIPS_REG_HI)){
		int from = mapRegister(MIPS_REG_HI);
		int to = mapConstantNew(_rd, isRegisterConstant(MIPS_REG_HI), 1);
		setRegisterConstant(_rd, getRegisterConstant(MIPS_REG_HI));
		GEN_MR(to, from);
		return CONVERT_SUCCESS;
	}
	RegMapping hi = mapRegister64(MIPS_REG_HI);
	RegMapping rd = mapConstant64New(_rd, isRegisterConstant(MIPS_REG_HI));
	setRegisterConstant64(_rd, getRegisterConstant64(MIPS_REG_HI));

	// mr rd, hi
	GEN_MR(rd.lo, hi.lo);
	GEN_MR(rd.hi, hi.hi);
	return CONVERT_SUCCESS;
#endif
}

static int MTHI(MIPS_instr mips){
#ifdef INTERPRET_HILO
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_HILO

	int _rs = MIPS_GET_RS(mips);

	if(isRegisterNarrow(_rs)){
		int from = mapRegister(_rs);
		int to = mapConstantNew(MIPS_REG_HI, isRegisterConstant(_rs), 1);
		setRegisterConstant(MIPS_REG_HI, getRegisterConstant(_rs));
		GEN_MR(to, from);
		return CONVERT_SUCCESS;
	}
	RegMapping rs = mapRegister64(_rs);
	RegMapping hi = mapConstant64New(MIPS_REG_HI, isRegisterConstant(_rs));
	setRegisterConstant64(MIPS_REG_HI, getRegisterConstant64(_rs));

	// mr hi, rs
	GEN_MR(hi.lo, rs.lo);
	GEN_MR(hi.hi, rs.hi);
	return CONVERT_SUCCESS;
#endif
}

static int MFLO(MIPS_instr mips){
#ifdef INTERPRET_HILO
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_HILO

	int _rd = MIPS_GET_RD(mips);

	if(isRegisterNarrow(MIPS_REG_LO)){
		int from = mapRegister(MIPS_REG_LO);
		int to = mapConstantNew(_rd, isRegisterConstant(MIPS_REG_LO), 1);
		setRegisterConstant(_rd, getRegisterConstant(MIPS_REG_LO));
		GEN_MR(to, from);
		return CONVERT_SUCCESS;
	}
	RegMapping lo = mapRegister64(MIPS_REG_LO);
	RegMapping rd = mapConstant64New(_rd, isRegisterConstant(MIPS_REG_LO));
	setRegisterConstant64(_rd, getRegisterConstant64(MIPS_REG_LO));

	// mr rd, lo
	GEN_MR(rd.lo, lo.lo);
	GEN_MR(rd.hi, lo.hi);
	return CONVERT_SUCCESS;
#endif
}

static int MTLO(MIPS_instr mips){
#ifdef INTERPRET_HILO
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_HILO

	int _rs = MIPS_GET_RS(mips);

	if(isRegisterNarrow(_rs)){
		int from = mapRegister(_rs);
		int to = mapConstantNew(MIPS_REG_LO, isRegisterConstant(_rs), 1);
		setRegisterConstant(MIPS_REG_LO, getRegisterConstant(_rs));
		GEN_MR(to, from);
		return CONVERT_SUCCESS;
	}
	RegMapping rs = mapRegister64(_rs);
	RegMapping lo = mapConstant64New(MIPS_REG_LO, isRegisterConstant(_rs));
	setRegisterConstant64(MIPS_REG_LO, getRegisterConstant64(_rs));

	// mr lo, rs
	GEN_MR(lo.lo, rs.lo);
	GEN_MR(lo.hi, rs.hi);
	return CONVERT_SUCCESS;
#endif
}
#endif

#if defined(AG_ALU_PPC) && !defined(INTERPRET_MULT)
extern int MULT(MIPS_instr) __asm__("ag_convert_MULT");
#else
static int MULT(MIPS_instr mips){
#ifdef INTERPRET_MULT
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_MULT
	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips);

	int rs = mapRegister(_rs);
	int rt = mapRegister(_rt);
	int lo = mapConstantNew(MIPS_REG_LO, isRegisterConstant(_rs) && isRegisterConstant(_rt), 1);
	int hi = mapConstantNew(MIPS_REG_HI, isRegisterConstant(_rs) && isRegisterConstant(_rt), 1);
	setRegisterConstant(MIPS_REG_LO, ((long long)getRegisterConstant(_rs) * getRegisterConstant(_rt)));
	setRegisterConstant(MIPS_REG_HI, ((long long)getRegisterConstant(_rs) * getRegisterConstant(_rt)) >> 32);

	// Don't multiply if they're using r0
	if(_rs && _rt){
		// mullw lo, rs, rt
		GEN_MULLW(lo, rs, rt);
		// mulhw hi, rs, rt
		GEN_MULHW(hi, rs, rt);
	} else {
		// li lo, 0
		GEN_LI(lo, 0);
		// li hi, 0
		GEN_LI(hi, 0);
	}
	return CONVERT_SUCCESS;
#endif
}
#endif

#if defined(AG_ALU_PPC) && !defined(INTERPRET_MULTU)
extern int MULTU(MIPS_instr) __asm__("ag_convert_MULTU");
#else
static int MULTU(MIPS_instr mips){
#ifdef INTERPRET_MULTU
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_MULTU
	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips);

	int rs = mapRegister(_rs);
	int rt = mapRegister(_rt);
	int lo = mapConstantNew(MIPS_REG_LO, isRegisterConstant(_rs) && isRegisterConstant(_rt), 1);
	int hi = mapConstantNew(MIPS_REG_HI, isRegisterConstant(_rs) && isRegisterConstant(_rt), 1);
	setRegisterConstant(MIPS_REG_LO, ((unsigned long long)getRegisterConstant(_rs) * getRegisterConstant(_rt)));
	setRegisterConstant(MIPS_REG_HI, ((unsigned long long)getRegisterConstant(_rs) * getRegisterConstant(_rt)) >> 32);

	// Don't multiply if they're using r0
	if(_rs && _rt){
		// mullw lo, rs, rt
		GEN_MULLW(lo, rs, rt);
		// mulhwu hi, rs, rt
		GEN_MULHWU( hi, rs, rt);
	} else {
		// li lo, 0
		GEN_LI(lo, 0);
		// li hi, 0
		GEN_LI(hi, 0);
	}
	return CONVERT_SUCCESS;
#endif
}
#endif

#if defined(AG_ALU_PPC) && !defined(INTERPRET_DIV)
extern int DIV(MIPS_instr) __asm__("ag_convert_DIV");
#else
static int DIV(MIPS_instr mips){
#ifdef INTERPRET_DIV
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_DIV
	// This instruction computes the quotient and remainder
	//   and stores the results in lo and hi respectively
	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips);

	int rs = mapRegister(_rs);
	int rt = mapRegister(_rt);
	int lo = mapConstantNew(MIPS_REG_LO, isRegisterConstant(_rs) && isRegisterConstant(_rt), 1);
	int hi = mapConstantNew(MIPS_REG_HI, isRegisterConstant(_rs) && isRegisterConstant(_rt), 1);
	{
		// By zero, the N64 leaves -1, or 1 for negative numbers
		long n = getRegisterConstant(_rs), d = getRegisterConstant(_rt), q;
		q = !d ? (n < 0 ? 1 : -1) : d == -1 ? -(unsigned long)n : n / d;
		setRegisterConstant(MIPS_REG_LO, q);
		setRegisterConstant(MIPS_REG_HI, n - (unsigned long)q*d);
	}

	// divw lo, rs, rt
	GEN_DIVW(lo, rs, rt);
	// This is how you perform a mod in PPC
	// divw lo, rs, rt
	// NOTE: We already did that
	// mullw hi, lo, rt
	GEN_MULLW(hi, lo, rt);
	// subf hi, hi, rs
	GEN_SUBF(hi, hi, rs);
	GEN_CMPI(CR1, rt, 0);
	GEN_BNE(CR1, 3, 0, 0);
	GEN_RLWINM(lo, rs, 2, 30, 30);
	GEN_ADDI(lo, lo, -1);

	return CONVERT_SUCCESS;
#endif
}
#endif

#if defined(AG_ALU_PPC) && !defined(INTERPRET_DIVU)
extern int DIVU(MIPS_instr) __asm__("ag_convert_DIVU");
#else
static int DIVU(MIPS_instr mips){
#ifdef INTERPRET_DIVU
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_DIVU
	// This instruction computes the quotient and remainder
	//   and stores the results in lo and hi respectively
	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips);

	int rs = mapRegister(_rs);
	int rt = mapRegister(_rt);
	int lo = mapConstantNew(MIPS_REG_LO, isRegisterConstant(_rs) && isRegisterConstant(_rt), 1);
	int hi = mapConstantNew(MIPS_REG_HI, isRegisterConstant(_rs) && isRegisterConstant(_rt), 1);
	{
		unsigned long n = getRegisterConstant(_rs), d = getRegisterConstant(_rt), q = d ? n / d : ~0UL;
		setRegisterConstant(MIPS_REG_LO, q);
		setRegisterConstant(MIPS_REG_HI, n - q*d);
	}

	// divwu lo, rs, rt
	GEN_DIVWU(lo, rs, rt);
	// This is how you perform a mod in PPC
	// divw lo, rs, rt
	// NOTE: We already did that
	// mullw hi, lo, rt
	GEN_MULLW(hi, lo, rt);
	// subf hi, hi, rs
	GEN_SUBF(hi, hi, rs);
	GEN_CMPI(CR1, rt, 0);
	GEN_BNE(CR1, 2, 0, 0);
	GEN_LI(lo, -1);
	return CONVERT_SUCCESS;
#endif
}
#endif

#if defined(AG_ALU_PPC) && !defined(INTERPRET_DW) && !defined(INTERPRET_DSLLV)
extern int DSLLV(MIPS_instr) __asm__("ag_convert_DSLLV");
#else
static int DSLLV(MIPS_instr mips){
#if defined(INTERPRET_DW) || defined(INTERPRET_DSLLV)
	genCallInterp(mips);
	return INTERPRETED;
#else  // INTERPRET_DW || INTERPRET_DSLLV

	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips), _rd = MIPS_GET_RD(mips);

	int rs = mapRegister(_rs);
	int sa = mapRegisterTemp();
	RegMapping rt = mapRegister64(_rt);
	RegMapping rd = mapConstant64New(_rd, isRegisterConstant(_rt) && isRegisterConstant(_rs));
	setRegisterConstant64(_rd, (unsigned long long)getRegisterConstant64(_rt) << (getRegisterConstant(_rs) & 0x3F));

	GEN_CLRLWI(sa, rs, 26);
	GEN_SUBIC_(R0, sa, 32);
	GEN_BLT(CR0, 4, 0, 0);
	GEN_SLW(rd.hi, rt.lo, R0);
	GEN_LI(rd.lo, 0);
	GEN_B(6, 0, 0);
	GEN_SUBFIC(R0, sa, 32);
	GEN_SLW(rd.hi, rt.hi, sa);
	GEN_SRW(R0, rt.lo, R0);
	GEN_SLW(rd.lo, rt.lo, sa);
	GEN_OR(rd.hi, rd.hi, R0);

	unmapRegisterTemp(sa);
	return CONVERT_SUCCESS;
#endif
}
#endif

#if defined(AG_ALU_PPC) && !defined(INTERPRET_DW) && !defined(INTERPRET_DSRLV)
extern int DSRLV(MIPS_instr) __asm__("ag_convert_DSRLV");
#else
static int DSRLV(MIPS_instr mips){
#if defined(INTERPRET_DW) || defined(INTERPRET_DSRLV)
	genCallInterp(mips);
	return INTERPRETED;
#else  // INTERPRET_DW || INTERPRET_DSRLV

	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips), _rd = MIPS_GET_RD(mips);

	int rs = mapRegister(_rs);
	int sa = mapRegisterTemp();
	RegMapping rt = mapRegister64(_rt);
	RegMapping rd = mapConstant64New(_rd, isRegisterConstant(_rt) && isRegisterConstant(_rs));
	setRegisterConstant64(_rd, (unsigned long long)getRegisterConstant64(_rt) >> (getRegisterConstant(_rs) & 0x3F));

	GEN_CLRLWI(sa, rs, 26);
	GEN_SUBIC_(R0, sa, 32);
	GEN_BLT(CR0, 4, 0, 0);
	GEN_SRW(rd.lo, rt.hi, R0);
	GEN_LI(rd.hi, 0);
	GEN_B(6, 0, 0);
	GEN_SUBFIC(R0, sa, 32);
	GEN_SRW(rd.lo, rt.lo, sa);
	GEN_SLW(R0, rt.hi, R0);
	GEN_SRW(rd.hi, rt.hi, sa);
	GEN_OR(rd.lo, rd.lo, R0);
	
	unmapRegisterTemp(sa);
	return CONVERT_SUCCESS;
#endif
}
#endif

#if defined(AG_ALU_PPC) && !defined(INTERPRET_DW) && !defined(INTERPRET_DSRAV)
extern int DSRAV(MIPS_instr) __asm__("ag_convert_DSRAV");
#else
static int DSRAV(MIPS_instr mips){
#if defined(INTERPRET_DW) || defined(INTERPRET_DSRAV)
	genCallInterp(mips);
	return INTERPRETED;
#else  // INTERPRET_DW || INTERPRET_DSRAV

	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips), _rd = MIPS_GET_RD(mips);

	int rs = mapRegister(_rs);
	int sa = mapRegisterTemp();
	RegMapping rt = mapRegister64(_rt);
	RegMapping rd = mapConstant64New(_rd, isRegisterConstant(_rt) && isRegisterConstant(_rs));
	setRegisterConstant64(_rd, getRegisterConstant64(_rt) >> (getRegisterConstant(_rs) & 0x3F));

	GEN_CLRLWI(sa, rs, 26);
	GEN_SUBIC_(R0, sa, 32);
	GEN_BLT(CR0, 4, 0, 0);
	GEN_SRAW(rd.lo, rt.hi, R0);
	GEN_SRAWI(rd.hi, rt.hi, 31);
	GEN_B(6, 0, 0);
	GEN_SUBFIC(R0, sa, 32);
	GEN_SRW(rd.lo, rt.lo, sa);
	GEN_SLW(R0, rt.hi, R0);
	GEN_SRAW(rd.hi, rt.hi, sa);
	GEN_OR(rd.lo, rd.lo, R0);
	
	unmapRegisterTemp(sa);
	return CONVERT_SUCCESS;
#endif
}
#endif

static int DMULT(MIPS_instr mips){
#if defined(INTERPRET_DW) || defined(INTERPRET_DMULT)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_DW || INTERPRET_DMULT
	return CONVERT_ERROR;
#endif
}

static int DMULTU(MIPS_instr mips){
#if defined(INTERPRET_DW) || defined(INTERPRET_DMULTU)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_DW || INTERPRET_DMULTU
	return CONVERT_ERROR;
#endif
}

static int DDIV(MIPS_instr mips){
#if defined(INTERPRET_DW) || defined(INTERPRET_DDIV)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_DW || INTERPRET_DDIV
	if(MIPS_GET_RS(mips) == MIPS_GET_RT(mips) || !MIPS_GET_RS(mips) || !MIPS_GET_RT(mips) ||
	   pinnedHost(MIPS_GET_RS(mips)) || pinnedHost(MIPS_GET_RT(mips))){
		// Not in the two pairs that the library expects
		genCallInterp(mips);
		return INTERPRETED;
	}
	flushRegisters();
	ag_wide_wanted |= WIDE_BIT(MIPS_REG_HI);
	RegMapping rs = mapRegister64( MIPS_GET_RS(mips) );
	RegMapping rt = mapRegister64( MIPS_GET_RT(mips) );
	invalidateRegisters();

	GEN_CMPI(CR2, rs.hi, 0);
	GEN_CMPI(CR1, rt.hi, 0);
	GEN_BGE(CR2, 3, 0, 0);
	GEN_SUBFIC(rs.lo, rs.lo, 0); 
	GEN_SUBFZE(rs.hi, rs.hi);
	GEN_BGE(CR1, 3, 0, 0);
	GEN_SUBFIC(rt.lo, rt.lo, 0);
	GEN_SUBFZE(rt.hi, rt.hi);
	GEN_CRXOR(CR2*4+2, CR1*4+0, CR2*4+0);

	// r7 = &reg[hi]
	GEN_ADDI(R7, DYNAREG_R4300, offsetof(R4300,hi));

	// divide
	GEN_B(add_jump((unsigned long)&ag_divide, 1, 1), 0, 1);
	genTestCop1();

	RegMapping lo = mapRegister64New( MIPS_REG_LO );
	RegMapping hi = mapRegister64( MIPS_REG_HI );
	mapRegister64New( MIPS_REG_HI ); // its sign is corrected below, so it has to be stored again

	GEN_BNE(CR2, 3, 0, 0);
	GEN_SUBFIC(lo.lo, lo.lo, 0);
	GEN_SUBFZE(lo.hi, lo.hi);
	GEN_BGE(CR2, 3, 0, 0);
	GEN_SUBFIC(hi.lo, hi.lo, 0);
	GEN_SUBFZE(hi.hi, hi.hi);

	// Load old LR
	GEN_LWZ(R0, DYNAOFF_LR, R1);
	// Restore LR
	GEN_MTLR(R0);

	return CONVERT_SUCCESS;
#endif
}

static int DDIVU(MIPS_instr mips){
#if defined(INTERPRET_DW) || defined(INTERPRET_DDIVU)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_DW || INTERPRET_DDIVU
	if(MIPS_GET_RS(mips) == MIPS_GET_RT(mips) || !MIPS_GET_RS(mips) || !MIPS_GET_RT(mips) ||
	   pinnedHost(MIPS_GET_RS(mips)) || pinnedHost(MIPS_GET_RT(mips))){
		// Not in the two pairs that the library expects
		genCallInterp(mips);
		return INTERPRETED;
	}
	flushRegisters();
	ag_wide_wanted |= WIDE_BIT(MIPS_REG_HI);
	mapRegister64( MIPS_GET_RS(mips) );
	mapRegister64( MIPS_GET_RT(mips) );
	invalidateRegisters();

	// r7 = &reg[hi]
	GEN_ADDI(R7, DYNAREG_R4300, offsetof(R4300,hi));

	// divide
	GEN_B(add_jump((unsigned long)&ag_divide, 1, 1), 0, 1);
	genTestCop1();

	mapRegister64New( MIPS_REG_LO );

	// Load old LR
	GEN_LWZ(R0, DYNAOFF_LR, R1);
	// Restore LR
	GEN_MTLR(R0);

	return CONVERT_SUCCESS;
#endif
}

#if defined(AG_ALU_PPC) && !defined(INTERPRET_DW) && !defined(INTERPRET_DADDU)
extern int DADDU(MIPS_instr) __asm__("ag_convert_DADDU");
extern int DADD(MIPS_instr) __asm__("ag_convert_DADDU");
#else
static int (ADDU)(MIPS_instr mips);
static int DADDU(MIPS_instr mips){
#if defined(INTERPRET_DW) || defined(INTERPRET_DADDU)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_DW || INTERPRET_DADDU

	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips), _rd = MIPS_GET_RD(mips);

	if((!_rs || !_rt) && isRegisterNarrow(_rs | _rt)) return ADDU(mips);	// moves a register
	RegMapping rs = mapRegister64(_rs);
	RegMapping rt = mapRegister64(_rt);
	RegMapping rd = mapConstant64New(_rd, isRegisterConstant(_rs) && isRegisterConstant(_rt));
	setRegisterConstant64(_rd, getRegisterConstant64(_rs) + getRegisterConstant64(_rt));

	GEN_ADDC(rd.lo, rs.lo, rt.lo);
	GEN_ADDE(rd.hi, rs.hi, rt.hi);
	return CONVERT_SUCCESS;
#endif
}

static int DADD(MIPS_instr mips){
	return DADDU(mips);
}
#endif

#if defined(AG_ALU_PPC) && !defined(INTERPRET_DW) && !defined(INTERPRET_DSUBU)
extern int DSUBU(MIPS_instr) __asm__("ag_convert_DSUBU");
extern int DSUB(MIPS_instr) __asm__("ag_convert_DSUBU");
#else
static int DSUBU(MIPS_instr mips){
#if defined(INTERPRET_DW) || defined(INTERPRET_DSUBU)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_DW || INTERPRET_DSUBU

	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips), _rd = MIPS_GET_RD(mips);

	RegMapping rs = mapRegister64(_rs);
	RegMapping rt = mapRegister64(_rt);
	RegMapping rd = mapConstant64New(_rd, isRegisterConstant(_rs) && isRegisterConstant(_rt));
	setRegisterConstant64(_rd, getRegisterConstant64(_rs) - getRegisterConstant64(_rt));

	GEN_SUBFC(rd.lo, rt.lo, rs.lo);
	GEN_SUBFE(rd.hi, rt.hi, rs.hi);
	return CONVERT_SUCCESS;
#endif
}

static int DSUB(MIPS_instr mips){
	return DSUBU(mips);
}
#endif

#if defined(AG_ALU_PPC) && !defined(INTERPRET_DW) && !defined(INTERPRET_DSLL)
extern int DSLL(MIPS_instr) __asm__("ag_convert_DSLL");
#else
static int DSLL(MIPS_instr mips){
#if defined(INTERPRET_DW) || defined(INTERPRET_DSLL)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_DW || INTERPRET_DSLL

	int _rt = MIPS_GET_RT(mips), _rd = MIPS_GET_RD(mips);
	int sa = MIPS_GET_SA(mips);

	RegMapping rt = mapRegister64(_rt);
	RegMapping rd = mapConstant64New(_rd, isRegisterConstant(_rt));
	setRegisterConstant64(_rd, (unsigned long long)getRegisterConstant64(_rt) << sa);

	if(sa){
		// Shift MSW left by SA
		GEN_SLWI(rd.hi, rt.hi, sa);
		// Extract the bits shifted out of the LSW
		// Insert those bits into the MSW
		GEN_RLWIMI(rd.hi, rt.lo, sa, 32-sa, 31);
		// Shift LSW left by SA
		GEN_SLWI(rd.lo, rt.lo, sa);
	} else {
		// Copy over the register
		GEN_MR(rd.hi, rt.hi);
		GEN_MR(rd.lo, rt.lo);
	}
	return CONVERT_SUCCESS;
#endif
}
#endif

#if defined(AG_ALU_PPC) && !defined(INTERPRET_DW) && !defined(INTERPRET_DSRL)
extern int DSRL(MIPS_instr) __asm__("ag_convert_DSRL");
#else
static int DSRL(MIPS_instr mips){
#if defined(INTERPRET_DW) || defined(INTERPRET_DSRL)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_DW || INTERPRET_DSRL

	int _rt = MIPS_GET_RT(mips), _rd = MIPS_GET_RD(mips);
	int sa = MIPS_GET_SA(mips);

	RegMapping rt = mapRegister64(_rt);
	RegMapping rd = mapConstant64New(_rd, isRegisterConstant(_rt));
	setRegisterConstant64(_rd, (unsigned long long)getRegisterConstant64(_rt) >> sa);

	if(sa){
		// Shift LSW right by SA
		GEN_SRWI(rd.lo, rt.lo, sa);
		// Extract the bits shifted out of the MSW
		// Insert those bits into the LSW
		GEN_RLWIMI(rd.lo, rt.hi, 32-sa, 0, sa-1);
		// Shift MSW right by SA
		GEN_SRWI(rd.hi, rt.hi, sa);
	} else {
		// Copy over the register
		GEN_MR(rd.hi, rt.hi);
		GEN_MR(rd.lo, rt.lo);
	}
	return CONVERT_SUCCESS;
#endif
}
#endif

#if defined(AG_ALU_PPC) && !defined(INTERPRET_DW) && !defined(INTERPRET_DSRA)
extern int DSRA(MIPS_instr) __asm__("ag_convert_DSRA");
#else
static int DSRA(MIPS_instr mips){
#if defined(INTERPRET_DW) || defined(INTERPRET_DSRA)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_DW || INTERPRET_DSRA

	int _rt = MIPS_GET_RT(mips), _rd = MIPS_GET_RD(mips);
	int sa = MIPS_GET_SA(mips);

	RegMapping rt = mapRegister64(_rt);
	RegMapping rd = mapConstant64New(_rd, isRegisterConstant(_rt));
	setRegisterConstant64(_rd, getRegisterConstant64(_rt) << sa);

	if(sa){
		// Shift LSW right by SA
		GEN_SRWI(rd.lo, rt.lo, sa);
		// Extract the bits shifted out of the MSW
		// Insert those bits into the LSW
		GEN_RLWIMI(rd.lo, rt.hi, 32-sa, 0, sa-1);
		// Shift (arithmetically) MSW right by SA
		GEN_SRAWI(rd.hi, rt.hi, sa);
	} else {
		// Copy over the register
		GEN_MR(rd.hi, rt.hi);
		GEN_MR(rd.lo, rt.lo);
	}
	return CONVERT_SUCCESS;
#endif
}
#endif

#if defined(AG_ALU_PPC) && !defined(INTERPRET_DW) && !defined(INTERPRET_DSLL32)
extern int DSLL32(MIPS_instr) __asm__("ag_convert_DSLL32");
#else
static int DSLL32(MIPS_instr mips){
#if defined(INTERPRET_DW) || defined(INTERPRET_DSLL32)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_DW || INTERPRET_DSLL32

	RegMapping rt = mapRegister64( MIPS_GET_RT(mips) );
	RegMapping rd = mapRegister64New( MIPS_GET_RD(mips) );
	int sa = MIPS_GET_SA(mips);

	// Shift LSW into MSW and by SA
	GEN_SLWI(rd.hi, rt.lo, sa);
	// Clear out LSW
	GEN_LI(rd.lo, 0);
	return CONVERT_SUCCESS;
#endif
}
#endif

#if defined(AG_ALU_PPC) && !defined(INTERPRET_DW) && !defined(INTERPRET_DSRL32)
extern int DSRL32(MIPS_instr) __asm__("ag_convert_DSRL32");
#else
static int DSRL32(MIPS_instr mips){
#if defined(INTERPRET_DW) || defined(INTERPRET_DSRL32)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_DW || INTERPRET_DSRL32

	RegMapping rt = mapRegister64( MIPS_GET_RT(mips) );
	RegMapping rd = mapRegister64New( MIPS_GET_RD(mips) );
	int sa = MIPS_GET_SA(mips);

	// Shift MSW into LSW and by SA
	GEN_SRWI(rd.lo, rt.hi, sa);
	// Clear out MSW
	if(sa) mapRegisterNew(MIPS_GET_RD(mips));
	else GEN_LI(rd.hi, 0);
	return CONVERT_SUCCESS;
#endif
}
#endif

#if defined(AG_ALU_PPC) && !defined(INTERPRET_DW) && !defined(INTERPRET_DSRA32)
extern int DSRA32(MIPS_instr) __asm__("ag_convert_DSRA32");
#else
static int DSRA32(MIPS_instr mips){
#if defined(INTERPRET_DW) || defined(INTERPRET_DSRA32)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_DW || INTERPRET_DSRA32

	RegMapping rt = mapRegister64( MIPS_GET_RT(mips) );
	int rd = mapRegisterNew( MIPS_GET_RD(mips) );
	int sa = MIPS_GET_SA(mips);

	// Shift (arithmetically) MSW into LSW and by SA
	GEN_SRAWI(rd, rt.hi, sa);
	return CONVERT_SUCCESS;
#endif
}
#endif

#ifdef AG_ALU_PPC
extern int ADDU(MIPS_instr) __asm__("ag_convert_ADDU");
extern int ADD(MIPS_instr) __asm__("ag_convert_ADDU");
extern int SUBU(MIPS_instr) __asm__("ag_convert_SUBU");
extern int SUB(MIPS_instr) __asm__("ag_convert_SUBU");
#else
static int ADDU(MIPS_instr mips){
	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips), _rd = MIPS_GET_RD(mips);

	int rs = mapRegister(_rs);
	int rt = mapRegister(_rt);
	int rd = mapConstantNew(_rd, isRegisterConstant(_rs) && isRegisterConstant(_rt), 1);
	setRegisterConstant(_rd, getRegisterConstant(_rs) + getRegisterConstant(_rt));

	GEN_ADD(rd, rs, rt);
	return CONVERT_SUCCESS;
}

static int ADD(MIPS_instr mips){
	return ADDU(mips);
}

static int SUBU(MIPS_instr mips){
	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips), _rd = MIPS_GET_RD(mips);

	int rs = mapRegister(_rs);
	int rt = mapRegister(_rt);
	int rd = mapConstantNew(_rd, isRegisterConstant(_rs) && isRegisterConstant(_rt), 1);
	setRegisterConstant(_rd, getRegisterConstant(_rs) - getRegisterConstant(_rt));

	GEN_SUB(rd, rs, rt);
	return CONVERT_SUCCESS;
}

static int SUB(MIPS_instr mips){
	return SUBU(mips);
}
#endif

#if defined(AG_ALU_PPC)
extern int AND(MIPS_instr) __asm__("ag_convert_AND");
extern int OR(MIPS_instr) __asm__("ag_convert_OR");
extern int XOR(MIPS_instr) __asm__("ag_convert_XOR");
extern int NOR(MIPS_instr) __asm__("ag_convert_NOR");
#else
static int AND(MIPS_instr mips){
	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips), _rd = MIPS_GET_RD(mips);

	if(isRegisterNarrow(_rs) && isRegisterNarrow(_rt)){
		int rs = mapRegister(_rs);
		int rt = mapRegister(_rt);
		int rd = mapConstantNew(_rd, isRegisterConstant(_rs) && isRegisterConstant(_rt), 1);
		setRegisterConstant(_rd, getRegisterConstant(_rs) & getRegisterConstant(_rt));
		GEN_AND(rd, rs, rt);
		return CONVERT_SUCCESS;
	}
	RegMapping rs = mapRegister64(_rs);
	RegMapping rt = mapRegister64(_rt);
	RegMapping rd = mapConstant64New(_rd, isRegisterConstant(_rs) && isRegisterConstant(_rt));
	setRegisterConstant64(_rd, getRegisterConstant64(_rs) & getRegisterConstant64(_rt));

	GEN_AND(rd.hi, rs.hi, rt.hi);
	GEN_AND(rd.lo, rs.lo, rt.lo);
	return CONVERT_SUCCESS;
}

static int OR(MIPS_instr mips){
	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips), _rd = MIPS_GET_RD(mips);

	if(isRegisterNarrow(_rs) && isRegisterNarrow(_rt)){
		int rs = mapRegister(_rs);
		int rt = mapRegister(_rt);
		int rd = mapConstantNew(_rd, isRegisterConstant(_rs) && isRegisterConstant(_rt), 1);
		setRegisterConstant(_rd, getRegisterConstant(_rs) | getRegisterConstant(_rt));
		GEN_OR(rd, rs, rt);
		return CONVERT_SUCCESS;
	}
	RegMapping rs = mapRegister64(_rs);
	RegMapping rt = mapRegister64(_rt);
	RegMapping rd = mapConstant64New(_rd, isRegisterConstant(_rs) && isRegisterConstant(_rt));
	setRegisterConstant64(_rd, getRegisterConstant64(_rs) | getRegisterConstant64(_rt));

	GEN_OR(rd.hi, rs.hi, rt.hi);
	GEN_OR(rd.lo, rs.lo, rt.lo);
	return CONVERT_SUCCESS;
}

static int XOR(MIPS_instr mips){
	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips), _rd = MIPS_GET_RD(mips);

	if(isRegisterNarrow(_rs) && isRegisterNarrow(_rt)){
		int rs = mapRegister(_rs);
		int rt = mapRegister(_rt);
		int rd = mapConstantNew(_rd, isRegisterConstant(_rs) && isRegisterConstant(_rt), 1);
		setRegisterConstant(_rd, getRegisterConstant(_rs) ^ getRegisterConstant(_rt));
		GEN_XOR(rd, rs, rt);
		return CONVERT_SUCCESS;
	}
	RegMapping rs = mapRegister64(_rs);
	RegMapping rt = mapRegister64(_rt);
	RegMapping rd = mapConstant64New(_rd, isRegisterConstant(_rs) && isRegisterConstant(_rt));
	setRegisterConstant64(_rd, getRegisterConstant64(_rs) ^ getRegisterConstant64(_rt));

	GEN_XOR(rd.hi, rs.hi, rt.hi);
	GEN_XOR(rd.lo, rs.lo, rt.lo);
	return CONVERT_SUCCESS;
}

static int NOR(MIPS_instr mips){
	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips), _rd = MIPS_GET_RD(mips);

	if(isRegisterNarrow(_rs) && isRegisterNarrow(_rt)){
		int rs = mapRegister(_rs);
		int rt = mapRegister(_rt);
		int rd = mapConstantNew(_rd, isRegisterConstant(_rs) && isRegisterConstant(_rt), 1);
		setRegisterConstant(_rd, ~(getRegisterConstant(_rs) | getRegisterConstant(_rt)));
		GEN_NOR(rd, rs, rt);
		return CONVERT_SUCCESS;
	}
	RegMapping rs = mapRegister64(_rs);
	RegMapping rt = mapRegister64(_rt);
	RegMapping rd = mapConstant64New(_rd, isRegisterConstant(_rs) && isRegisterConstant(_rt));
	setRegisterConstant64(_rd, ~(getRegisterConstant64(_rs) | getRegisterConstant64(_rt)));

	GEN_NOR(rd.hi, rs.hi, rt.hi);
	GEN_NOR(rd.lo, rs.lo, rt.lo);
	return CONVERT_SUCCESS;
}
#endif

#if defined(AG_ALU_PPC) && !defined(INTERPRET_SLT)
extern int SLT(MIPS_instr) __asm__("ag_convert_SLT");
#else
static int SLT(MIPS_instr mips){
#ifdef INTERPRET_SLT
	genCallInterp(mips);
	return INTERPRETED;
#else
	// FIXME: Do I need to worry about 64-bit values?
	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips), _rd = MIPS_GET_RD(mips);

	int sa = mapRegisterTemp();
	int rs = mapRegister(_rs);
	int rt = mapRegister(_rt);
	int rd = mapConstantNew(_rd, isRegisterConstant(_rs) && isRegisterConstant(_rt), 1);
	setRegisterConstant(_rd, getRegisterConstant(_rs) < getRegisterConstant(_rt));
	
	GEN_CMP(CR0, rs, rt);
	GEN_MFCR(sa);
	GEN_RLWINM(rd, sa, 1, 31, 31);
	
	unmapRegisterTemp(sa);
	return CONVERT_SUCCESS;
#endif
}
#endif

#if defined(AG_ALU_PPC) && !defined(INTERPRET_SLTU)
extern int SLTU(MIPS_instr) __asm__("ag_convert_SLTU");
#else
static int SLTU(MIPS_instr mips){
#ifdef INTERPRET_SLTU
	genCallInterp(mips);
	return INTERPRETED;
#else
	// FIXME: Do I need to worry about 64-bit values?
	int _rs = MIPS_GET_RS(mips), _rt = MIPS_GET_RT(mips), _rd = MIPS_GET_RD(mips);

	int rs = mapRegister(_rs);
	int rt = mapRegister(_rt);
	int rd = mapConstantNew(_rd, isRegisterConstant(_rs) && isRegisterConstant(_rt), 1);
	setRegisterConstant(_rd, (unsigned long)getRegisterConstant(_rs) < getRegisterConstant(_rt));

	GEN_NOT(R0, rs);
	GEN_ADDC(R0, R0, rt);
	GEN_ADDZE(rd, DYNAREG_ZERO);
	
	return CONVERT_SUCCESS;
#endif
}
#endif

static int TEQ(MIPS_instr mips){
#ifdef INTERPRET_TRAPS
	genCallInterp(mips);
	return INTERPRETED;
#else
	return CONVERT_ERROR;
#endif
}

static int (*gen_special[64])(MIPS_instr) =
{
   SLL , NI   , SRL , SRA , SLLV   , NI    , SRLV  , SRAV  ,
   JR  , JALR , NI  , NI  , SYSCALL, BREAK , NI    , SYNC  ,
   MFHI, MTHI , MFLO, MTLO, DSLLV  , NI    , DSRLV , DSRAV ,
   MULT, MULTU, DIV , DIVU, DMULT  , DMULTU, DDIV  , DDIVU ,
   ADD , ADDU , SUB , SUBU, AND    , OR    , XOR   , NOR   ,
   NI  , NI   , SLT , SLTU, DADD   , DADDU , DSUB  , DSUBU ,
   NI  , NI   , NI  , NI  , TEQ    , NI    , NI    , NI    ,
   DSLL, NI   , DSRL, DSRA, DSLL32 , NI    , DSRL32, DSRA32
};

static int SPECIAL(MIPS_instr mips){
	return gen_special[MIPS_GET_FUNC(mips)](mips);
}

// -- RegImmed Instructions --

// Since the RegImmed instructions are very similar:
//   BLTZ, BGEZ, BLTZL, BGEZL, BLZAL, BGEZAL, BLTZALL, BGEZALL
//   It's less work to handle them all in one function
static int REGIMM(MIPS_instr mips){
	int which = MIPS_GET_RT(mips);
	int cond   = which & 1; // t = GE, f = LT
	int likely = which & 2;
	int link   = which & 16;

	if(MIPS_GET_IMMED(mips) == 0xffff || CANT_COMPILE_DELAY()){
		// REGIMM_IDLE || virtual delay
		genCallInterp(mips);
		return INTERPRETED;
	}

	genCmpi64(CR4, MIPS_GET_RA(mips), 0);

	return branch(MIPS_GET_IMMED(mips), cond ? GE : LT, link, likely);
}

// -- COP0 Instructions --

static int TLBR(MIPS_instr mips){
#ifdef INTERPRET_TLBR
	genCallInterp(mips);
	return INTERPRETED;
#else
	return CONVERT_ERROR;
#endif
}

static int TLBWI(MIPS_instr mips){
#ifdef INTERPRET_TLBWI
	genCallInterp(mips);
	return INTERPRETED;
#else
	return CONVERT_ERROR;
#endif
}

static int TLBWR(MIPS_instr mips){
#ifdef INTERPRET_TLBWR
	genCallInterp(mips);
	return INTERPRETED;
#else
	return CONVERT_ERROR;
#endif
}

static int TLBP(MIPS_instr mips){
#ifdef INTERPRET_TLBP
	genCallInterp(mips);
	return INTERPRETED;
#else
	return CONVERT_ERROR;
#endif
}

static int ERET(MIPS_instr mips){
#ifdef INTERPRET_ERET
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_ERET

	flushRegisters();

	// The rest is in guest_clock.S, as it may move the next interrupt
	genClockCarry(0);
	GEN_LIS(R3, extractUpper16(get_src_pc()+4));
	GEN_ADDI(R3, R3, extractLower16(get_src_pc()+4));
	GEN_B(add_jump((unsigned long)(&ag_clock_eret), 1, 1), 0, 1);
	// Restore the LR
	GEN_LWZ(R0, DYNAOFF_LR, R1);
	GEN_MTLR(R0);
	// Return to trampoline with EPC
	GEN_BLR(0);
	return CONVERT_SUCCESS;
#endif
}

static int (*gen_tlb[64])(MIPS_instr) =
{
   NI  , TLBR, TLBWI, NI, NI, NI, TLBWR, NI,
   TLBP, NI  , NI   , NI, NI, NI, NI   , NI,
   NI  , NI  , NI   , NI, NI, NI, NI   , NI,
   ERET, NI  , NI   , NI, NI, NI, NI   , NI,
   NI  , NI  , NI   , NI, NI, NI, NI   , NI,
   NI  , NI  , NI   , NI, NI, NI, NI   , NI,
   NI  , NI  , NI   , NI, NI, NI, NI   , NI,
   NI  , NI  , NI   , NI, NI, NI, NI   , NI
};

static int MFC0(MIPS_instr mips){
#ifdef INTERPRET_MFC0
	genCallInterp(mips);
	return INTERPRETED;
#else
	int rt = mapRegisterNew(MIPS_GET_RT(mips));
	if(MIPS_GET_RD(mips) == 9){
		// Count = clock + next_interrupt + the ticks up to here
		GEN_LWZ(R0, offsetof(R4300,next_interrupt), DYNAREG_R4300);
		GEN_ADDI(rt, DYNAREG_CLOCK, get_src_ticks() - count_per_op);
		GEN_ADD(rt, rt, R0);
		return CONVERT_SUCCESS;
	}
	// *rt = r4300.reg_cop0[rd]
	GEN_LWZ(rt, (MIPS_GET_RD(mips)*4)+offsetof(R4300,reg_cop0), DYNAREG_R4300);
	return CONVERT_SUCCESS;
#endif
}

static int MTC0(MIPS_instr mips){
#ifdef INTERPRET_MTC0
	genCallInterp(mips);
	return INTERPRETED;
#else
	
	int rt = MIPS_GET_RT(mips), rrt;
	int rd = MIPS_GET_RD(mips);
	
	switch(rd){
	case 0: // Index
		rrt = mapRegister(rt);
		// r0 = rt & 0x8000003F
		GEN_RLWINM(R0, rrt, 0, 26, 0);
		// r4300.reg_cop0[rd] = r0
		GEN_STW(R0, (rd*4)+offsetof(R4300,reg_cop0), DYNAREG_R4300);
		return CONVERT_SUCCESS;
	
	case 2: // EntryLo0
	case 3: // EntryLo1
		rrt = mapRegister(rt);
		// r0 = rt & 0x3FFFFFFF
		GEN_RLWINM(R0, rrt, 0, 2, 31);
		// r4300.reg_cop0[rd] = r0
		GEN_STW(R0, (rd*4)+offsetof(R4300,reg_cop0), DYNAREG_R4300);
		return CONVERT_SUCCESS;
	
	case 4: // Context
		rrt = mapRegister(rt);
		// r0 = r4300.reg_cop0[rd]
		GEN_LWZ(R0, (rd*4)+offsetof(R4300,reg_cop0), DYNAREG_R4300);
		// r0 = (rt & 0xFF800000) | (r0 & 0x007FFFFF)
		GEN_RLWIMI(R0, rrt, 0, 0, 8);
		// r4300.reg_cop0[rd] = r0
		GEN_STW(R0, (rd*4)+offsetof(R4300,reg_cop0), DYNAREG_R4300);
		return CONVERT_SUCCESS;
	
	case 5: // PageMask
		rrt = mapRegister(rt);
		// r0 = rt & 0x01FFE000
		GEN_RLWINM(R0, rrt, 0, 7, 18);
		// r4300.reg_cop0[rd] = r0
		GEN_STW(R0, (rd*4)+offsetof(R4300,reg_cop0), DYNAREG_R4300);
		return CONVERT_SUCCESS;
	
	case 6: // Wired
		rrt = mapRegister(rt);
		// r0 = 31
		GEN_LI(R0, 31);
		// r4300.reg_cop0[rd] = rt
		GEN_STW(rrt, (rd*4)+offsetof(R4300,reg_cop0), DYNAREG_R4300);
		// r4300.reg_cop0[1] = r0
		GEN_STW(R0, (1*4)+offsetof(R4300,reg_cop0), DYNAREG_R4300);
		return CONVERT_SUCCESS;
	
	case 10: // EntryHi
		rrt = mapRegister(rt);
		// r0 = rt & 0xFFFFE0FF
		GEN_RLWINM(R0, rrt, 0, 24, 18);
		// r4300.reg_cop0[rd] = r0
		GEN_STW(R0, (rd*4)+offsetof(R4300,reg_cop0), DYNAREG_R4300);
		return CONVERT_SUCCESS;
	
	case 13: // Cause
	case 14: // EPC
	case 16: // Config
	case 18: // WatchLo
	case 19: // WatchHi
		rrt = mapRegister(rt);
		// r4300.reg_cop0[rd] = rt
		GEN_STW(rrt, (rd*4)+offsetof(R4300,reg_cop0), DYNAREG_R4300);
		return CONVERT_SUCCESS;
	
	case 28: // TagLo
		rrt = mapRegister(rt);
		// r0 = rt & 0x0FFFFFC0
		GEN_RLWINM(R0, rrt, 0, 4, 25);
		// r4300.reg_cop0[rd] = r0
		GEN_STW(R0, (rd*4)+offsetof(R4300,reg_cop0), DYNAREG_R4300);
		return CONVERT_SUCCESS;
	
	case 29: // TagHi
		// r4300.reg_cop0[rd] = 0
		GEN_STW(DYNAREG_ZERO, (rd*4)+offsetof(R4300,reg_cop0), DYNAREG_R4300);
		return CONVERT_SUCCESS;
	
	case 1: // Random
	case 8: // BadVAddr
	case 15: // PRevID
	case 27: // CacheErr
		// Do nothing
		return CONVERT_SUCCESS;
	case 12: { // Status
		RegCacheState preCall;
		snapshotRegisters(&preCall);
		emitFlushOf(&preCall);

		// r3 = pc
		GEN_LIS(R3, extractUpper16(get_src_pc()));
		// r5 = new status value
		genLoadLow(R5, rt);
		// r4 = old Status
		GEN_LWZ(R4, (12*4)+offsetof(R4300,reg_cop0), DYNAREG_R4300);
		GEN_ADDI(R3, R3, extractLower16(get_src_pc()));
		// Status = newStatus (in r4300.reg_cop0)
		GEN_STW(R5, (12*4)+offsetof(R4300,reg_cop0), DYNAREG_R4300);
		// isDelaySlot
		GEN_LI(R6, isDelaySlot);
		genClockCarry(1);
		GEN_B(add_jump((unsigned long)(&ag_clock_status), 1, 1), 0, 1);
		// It may have switched the floating-point unit off
		FP_need_check = 1;
		// Load the old LR
		GEN_LWZ(R0, DYNAOFF_LR, R1);
		// Check if the PC changed
		GEN_CMPI(CR5, R3, 0);
		// Restore the LR
		GEN_MTLR(R0);
		// If dyna_cop0_status returned a new PC, return to
		// the trampoline with it. We're leaving this function for good, so
		// there's no need to reload the register cache first.
		GEN_BNELR(CR5, 0);
		genClockCarryBack(1);

		// An MTC0 to Status may have changed FR, so pick up DYNAREG_FPRODD again
		GEN_LIS(DYNAREG_FPRODD, extractUpper16((unsigned int)&fpr_odd_base));
		GEN_LWZ(DYNAREG_FPRODD, extractLower16((unsigned int)&fpr_odd_base), DYNAREG_FPRODD);

		// No interrupt, the call clobbered the volatiles.
		emitReloadOf(&preCall);

		if(mips_is_jump(mips)) delaySlotNext = 2;
		return CONVERT_SUCCESS;
	}
	case 9: // Count
	case 11: // Compare

	default:
		genCallInterp(mips);
		return INTERPRETED;
	}
	
#endif
}

static int TLB(MIPS_instr mips){
#ifdef INTERPRET_TLB
	genCallInterp(mips);
	return INTERPRETED;
#else
	return gen_tlb[mips&0x3f](mips);
#endif
}

static int (*gen_cop0[32])(MIPS_instr) =
{
   MFC0, NI, NI, NI, MTC0, NI, NI, NI,
   NI  , NI, NI, NI, NI  , NI, NI, NI,
   TLB , NI, NI, NI, NI  , NI, NI, NI,
   NI  , NI, NI, NI, NI  , NI, NI, NI
};

static int COP0(MIPS_instr mips){
#ifdef INTERPRET_COP0
	genCallInterp(mips);
	return INTERPRETED;
#else
	return gen_cop0[MIPS_GET_RS(mips)](mips);
#endif
}

// -- COP1 Instructions --

static int MFC1(MIPS_instr mips){
#if defined(INTERPRET_FP) || defined(INTERPRET_MFC1)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP

	genCheckFP();

	int fs = MIPS_GET_FS(mips);
	int rt = mapRegisterNew( MIPS_GET_RT(mips) );
	flushFPR(fs);

	// rt = &FPR fs (see fprOffset)
	genFprAddress(rt, fs, 0);
	// rt = *rt
	GEN_LWZ(rt, 0, rt);

	return CONVERT_SUCCESS;
#endif
}

static int DMFC1(MIPS_instr mips){
#if defined(INTERPRET_FP) || defined(INTERPRET_DMFC1)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP

	genCheckFP();

	int fs = MIPS_GET_FS(mips);
	RegMapping rt = mapRegister64New( MIPS_GET_RT(mips) );
	int addr = mapRegisterTemp();
	flushFPR(fs);

	// addr = &FPR fs (see fprOffset)
	genFprAddress(addr, fs, 1);
	// rt[r4300.hi] = *addr
	GEN_LWZ(rt.hi, 0, addr);
	// rt[r4300.lo] = *(addr+4)
	GEN_LWZ(rt.lo, 4, addr);

	unmapRegisterTemp(addr);

	return CONVERT_SUCCESS;
#endif
}

static int CFC1(MIPS_instr mips){
#if defined(INTERPRET_FP) || defined(INTERPRET_CFC1)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_CFC1

	genCheckFP();

	if(MIPS_GET_FS(mips) == 31){
		int rt = mapRegisterNew( MIPS_GET_RT(mips) );

		GEN_LWZ(rt, offsetof(R4300,fcr31), DYNAREG_R4300);
	} else if(MIPS_GET_FS(mips) == 0){
		int rt = mapRegisterNew( MIPS_GET_RT(mips) );

		GEN_LI(rt, 0x511);
	}

	return CONVERT_SUCCESS;
#endif
}

static int MTC1(MIPS_instr mips){
#if defined(INTERPRET_FP) || defined(INTERPRET_MTC1)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP

	genCheckFP();

	int rt = mapRegister( MIPS_GET_RT(mips) );
	int fs = MIPS_GET_FS(mips);
	int addr = mapRegisterTemp();
	invalidateFPR(fs);

	// addr = &FPR fs (see fprOffset)
	genFprAddress(addr, fs, 0);
	// *addr = rt
	GEN_STW(rt, 0, addr);

	unmapRegisterTemp(addr);

	return CONVERT_SUCCESS;
#endif
}

static int DMTC1(MIPS_instr mips){
#if defined(INTERPRET_FP) || defined(INTERPRET_DMTC1)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP

	genCheckFP();

	RegMapping rt = mapRegister64( MIPS_GET_RT(mips) );
	int fs = MIPS_GET_FS(mips);
	int addr = mapRegisterTemp();
	invalidateFPR(fs);

	genFprAddress(addr, fs, 1);
	GEN_STW(rt.hi, 0, addr);
	GEN_STW(rt.lo, 4, addr);

	unmapRegisterTemp(addr);

	return CONVERT_SUCCESS;
#endif
}

static int CTC1(MIPS_instr mips){
#if defined(INTERPRET_FP) || defined(INTERPRET_CTC1)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_CTC1

	genCheckFP();

	if(MIPS_GET_FS(mips) == 31){
		int rt = mapRegister( MIPS_GET_RT(mips) );
		GEN_STW(rt, offsetof(R4300,fcr31), DYNAREG_R4300);
	}
	return CONVERT_SUCCESS;
#endif
}

static int BC(MIPS_instr mips){
#if defined(INTERPRET_BC)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_BC

	if(CANT_COMPILE_DELAY()){
		genCallInterp(mips);
		return INTERPRETED;
	}

	genCheckFP();

	int cond   = mips & 0x00010000;
	int likely = mips & 0x00020000;
	
	switch(known_compare()){
		case 1: return branch(MIPS_GET_IMMED(mips), cond?EQ:NE, 0, likely);
		case 2: return branch(MIPS_GET_IMMED(mips), cond?LT:GE, 0, likely);
	}
	GEN_LWZ(R0, offsetof(R4300,fcr31), DYNAREG_R4300);
	GEN_RLWINM(R0, R0, 9, 31, 31);
	GEN_CMPI(CR4, R0, 0);
	
	return branch(MIPS_GET_IMMED(mips), cond?NE:EQ, 0, likely);
#endif
}

// -- Floating Point Arithmetic --
#ifdef AG_ALU_PPC
// Keep lazy exception handling and delay-slot bookkeeping in one place.
void ag_genCheckFP(void){ genCheckFP(); }
#endif
#if defined(AG_ALU_PPC) && !defined(INTERPRET_FP) && !defined(INTERPRET_FP_ADD)
extern int ADD_FP(MIPS_instr, int) __asm__("ag_convert_ADD_FP");
#else
static int ADD_FP(MIPS_instr mips, int dbl){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_ADD)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_ADD

	genCheckFP();

	int fs = mapFPR( MIPS_GET_FS(mips), dbl );
	int ft = mapFPR( MIPS_GET_FT(mips), dbl );
	int fd = mapFPRNew( MIPS_GET_FD(mips), dbl );

	GEN_FADD(fd, fs, ft, dbl);
	return CONVERT_SUCCESS;
#endif
}
#endif

#if defined(AG_ALU_PPC) && !defined(INTERPRET_FP) && !defined(INTERPRET_FP_SUB)
extern int SUB_FP(MIPS_instr, int) __asm__("ag_convert_SUB_FP");
#else
static int SUB_FP(MIPS_instr mips, int dbl){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_SUB)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_SUB

	genCheckFP();

	int fs = mapFPR( MIPS_GET_FS(mips), dbl );
	int ft = mapFPR( MIPS_GET_FT(mips), dbl );
	int fd = mapFPRNew( MIPS_GET_FD(mips), dbl );

	GEN_FSUB(fd, fs, ft, dbl);
	return CONVERT_SUCCESS;
#endif
}
#endif

#if defined(AG_ALU_PPC) && !defined(INTERPRET_FP) && !defined(INTERPRET_FP_MUL)
extern int MUL_FP(MIPS_instr, int) __asm__("ag_convert_MUL_FP");
#else
static int MUL_FP(MIPS_instr mips, int dbl){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_MUL)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_MUL

	genCheckFP();

	int fs = mapFPR( MIPS_GET_FS(mips), dbl );
	int ft = mapFPR( MIPS_GET_FT(mips), dbl );
	int fd = mapFPRNew( MIPS_GET_FD(mips), dbl );

	GEN_FMUL(fd, fs, ft, dbl);
	return CONVERT_SUCCESS;
#endif
}
#endif

#if defined(AG_ALU_PPC) && !defined(INTERPRET_FP) && !defined(INTERPRET_FP_DIV)
extern int DIV_FP(MIPS_instr, int) __asm__("ag_convert_DIV_FP");
#else
static int DIV_FP(MIPS_instr mips, int dbl){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_DIV)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_DIV

	genCheckFP();

	int fs = mapFPR( MIPS_GET_FS(mips), dbl );
	int ft = mapFPR( MIPS_GET_FT(mips), dbl );
	int fd = mapFPRNew( MIPS_GET_FD(mips), dbl );

	GEN_FDIV(fd, fs, ft, dbl);
	return CONVERT_SUCCESS;
#endif
}
#endif

static int SQRT_FP(MIPS_instr mips, int dbl){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_SQRT)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_SQRT

	genCheckFP();

	if(!dbl){
		// arithmetic.S takes and returns f0, and keeps all guest registers
		int fs = mapFPR( MIPS_GET_FS(mips), 0 );
		int fd = mapFPRNew( MIPS_GET_FD(mips), 0 );
		GEN_FMR(F0, fs);
		GEN_B(add_jump((unsigned long)&ag_sqrtf, 1, 1), 0, 1);
		GEN_FMR(fd, F0);
		GEN_LWZ(R0, DYNAOFF_LR, R1);
		GEN_MTLR(R0);
		return CONVERT_SUCCESS;
	}

	flushRegisters();
	mapFPR( MIPS_GET_FS(mips), dbl ); // maps to f1 (FP argument)
	invalidateRegisters();

	// call sqrt
	GEN_B(add_jump((unsigned long)&sqrt, 1, 1), 0, 1);
	GEN_CRXOR(CR7*4+2, CR7*4+2, CR7*4+2);	// The unit is on, as this was checked before

	mapFPRNew( MIPS_GET_FD(mips), dbl ); // maps to f1 (FP return)

	// Load old LR
	GEN_LWZ(R0, DYNAOFF_LR, R1);
	// Restore LR
	GEN_MTLR(R0);
	return CONVERT_SUCCESS;
#endif
}

#if defined(AG_ALU_PPC) && !defined(INTERPRET_FP) && !defined(INTERPRET_FP_ABS)
extern int ABS_FP(MIPS_instr, int) __asm__("ag_convert_ABS_FP");
#else
static int ABS_FP(MIPS_instr mips, int dbl){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_ABS)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_ABS

	genCheckFP();

	int fs = mapFPR( MIPS_GET_FS(mips), dbl );
	int fd = mapFPRNew( MIPS_GET_FD(mips), dbl );

	GEN_FABS(fd, fs);
	return CONVERT_SUCCESS;
#endif
}
#endif

#if defined(AG_ALU_PPC) && !defined(INTERPRET_FP) && !defined(INTERPRET_FP_MOV)
extern int MOV_FP(MIPS_instr, int) __asm__("ag_convert_MOV_FP");
#else
static int MOV_FP(MIPS_instr mips, int dbl){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_MOV)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_MOV

	genCheckFP();

	int fs = mapFPR( MIPS_GET_FS(mips), dbl );
	int fd = mapFPRNew( MIPS_GET_FD(mips), dbl );

	GEN_FMR(fd, fs);
	return CONVERT_SUCCESS;
#endif
}
#endif

#if defined(AG_ALU_PPC) && !defined(INTERPRET_FP) && !defined(INTERPRET_FP_NEG)
extern int NEG_FP(MIPS_instr, int) __asm__("ag_convert_NEG_FP");
#else
static int NEG_FP(MIPS_instr mips, int dbl){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_NEG)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_NEG

	genCheckFP();

	int fs = mapFPR( MIPS_GET_FS(mips), dbl );
	int fd = mapFPRNew( MIPS_GET_FD(mips), dbl );

	GEN_FNEG(fd, fs);
	return CONVERT_SUCCESS;
#endif
}
#endif

// -- Floating Point Rounding/Conversion --
#define PPC_ROUNDING_NEAREST 0
#define PPC_ROUNDING_TRUNC   1
#define PPC_ROUNDING_CEIL    2
#define PPC_ROUNDING_FLOOR   3
static void set_rounding(int rounding_mode){
	GEN_MTFSFI(R7, rounding_mode);
}

static void set_rounding_reg(int fs){
	GEN_MTFSF(1, fs);
}

static int ROUND_L_FP(MIPS_instr mips, int dbl){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_ROUND_L)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_ROUND_L
	
	genCheckFP();

	flushRegisters();
	int fd = MIPS_GET_FD(mips);
	mapFPR( MIPS_GET_FS(mips), dbl );
	invalidateFPR( MIPS_GET_FS(mips) );

	// round, halves to the even neighbor
	GEN_B(add_jump(dbl ? (unsigned long)(&rint) : (unsigned long)(&rintf), 1, 1), 0, 1);
	GEN_CRXOR(CR7*4+2, CR7*4+2, CR7*4+2);	// The unit is on, as this was checked before
	// convert
	GEN_B(add_jump(dbl ? (unsigned long)(&__fixdfdi) : (unsigned long)(&__fixsfdi), 1, 1), 0, 1);
	GEN_CRXOR(CR7*4+2, CR7*4+2, CR7*4+2);	// The unit is on, as this was checked before
	//TODO Tehpola check if we should use tmp register?
	int addr = 5; // Use r5 for the addr (to not clobber r3/r4)
	// addr = &FPR fd (see fprOffset)
	genFprAddress(addr, fd, 1);
	// Load old LR
	GEN_LWZ(R0, DYNAOFF_LR, R1);
	// stw r3, 0(addr)
	GEN_STW(R3, 0, addr);
	// Restore LR
	GEN_MTLR(R0);
	// stw r4, 4(addr)
	GEN_STW(R4, 4, addr);
	return CONVERT_SUCCESS;
#endif
}

static int TRUNC_L_FP(MIPS_instr mips, int dbl){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_TRUNC_L)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_TRUNC_L

	genCheckFP();

	flushRegisters();
	int fd = MIPS_GET_FD(mips);
	mapFPR( MIPS_GET_FS(mips), dbl );
	invalidateFPR( MIPS_GET_FS(mips) );

	// convert
	GEN_B(add_jump(dbl ? (unsigned long)(&__fixdfdi) : (unsigned long)(&__fixsfdi), 1, 1), 0, 1);
	GEN_CRXOR(CR7*4+2, CR7*4+2, CR7*4+2);	// The unit is on, as this was checked before
	// TODO Tehpola again
	int addr = 5; // Use r5 for the addr (to not clobber r3/r4)
	// addr = &FPR fd (see fprOffset)
	genFprAddress(addr, fd, 1);
	// Load old LR
	GEN_LWZ(R0, DYNAOFF_LR, R1);
	// stw r3, 0(addr)
	GEN_STW(R3, 0, addr);
	// Restore LR
	GEN_MTLR(R0);
	// stw r4, 4(addr)
	GEN_STW(R4, 4, addr);
	return CONVERT_SUCCESS;
#endif
}

static int CEIL_L_FP(MIPS_instr mips, int dbl){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_CEIL_L)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_CEIL_L

	genCheckFP();

	flushRegisters();
	int fd = MIPS_GET_FD(mips);
	mapFPR( MIPS_GET_FS(mips), dbl );
	invalidateFPR( MIPS_GET_FS(mips) );

	// ceil
	GEN_B(add_jump(dbl ? (unsigned long)(&ceil) : (unsigned long)(&ceilf), 1, 1), 0, 1);
	GEN_CRXOR(CR7*4+2, CR7*4+2, CR7*4+2);	// The unit is on, as this was checked before
	// convert
	GEN_B(add_jump(dbl ? (unsigned long)(&__fixdfdi) : (unsigned long)(&__fixsfdi), 1, 1), 0, 1);
	GEN_CRXOR(CR7*4+2, CR7*4+2, CR7*4+2);	// The unit is on, as this was checked before
	//TODO tehpola again
	int addr = 5; // Use r5 for the addr (to not clobber r3/r4)
	// addr = &FPR fd (see fprOffset)
	genFprAddress(addr, fd, 1);
	// Load old LR
	GEN_LWZ(R0, DYNAOFF_LR, R1);
	// stw r3, 0(addr)
	GEN_STW(R3, 0, addr);
	// Restore LR
	GEN_MTLR(R0);
	// stw r4, 4(addr)
	GEN_STW(R4, 4, addr);
	return CONVERT_SUCCESS;
#endif
}

static int FLOOR_L_FP(MIPS_instr mips, int dbl){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_FLOOR_L)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_FLOOR_L

	genCheckFP();

	flushRegisters();
	int fd = MIPS_GET_FD(mips);
	mapFPR( MIPS_GET_FS(mips), dbl );
	invalidateFPR( MIPS_GET_FS(mips) );

	// round
	GEN_B(add_jump(dbl ? (unsigned long)(&floor) : (unsigned long)(&floorf), 1, 1), 0, 1);
	GEN_CRXOR(CR7*4+2, CR7*4+2, CR7*4+2);	// The unit is on, as this was checked before
	// convert
	GEN_B(add_jump(dbl ? (unsigned long)(&__fixdfdi) : (unsigned long)(&__fixsfdi), 1, 1), 0, 1);
	GEN_CRXOR(CR7*4+2, CR7*4+2, CR7*4+2);	// The unit is on, as this was checked before
	//TODO tehpola again
	int addr = 5; // Use r5 for the addr (to not clobber r3/r4)
	// addr = &FPR fd (see fprOffset)
	genFprAddress(addr, fd, 1);
	// Load old LR
	GEN_LWZ(R0, DYNAOFF_LR, R1);
	// stw r3, 0(addr)
	GEN_STW(R3, 0, addr);
	// Restore LR
	GEN_MTLR(R0);
	// stw r4, 4(addr)
	GEN_STW(R4, 4, addr);
	return CONVERT_SUCCESS;
#endif
}

static int ROUND_W_FP(MIPS_instr mips, int dbl){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_ROUND_W)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_ROUND_W

	genCheckFP();

	int fd = MIPS_GET_FD(mips);
	int fs = mapFPR( MIPS_GET_FS(mips), dbl );
	invalidateFPR(fd);

	// fctiw f0, fs
	GEN_FCTIW(F0, fs);
	// r0 = &FPR fd (see fprOffset)
	genFprAddress(R0, fd, 0);
	// stfiwx f0, 0, r0
	GEN_STFIWX(F0, 0, R0);

	return CONVERT_SUCCESS;
#endif
}

static int TRUNC_W_FP(MIPS_instr mips, int dbl){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_TRUNC_W)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_TRUNC_W

	genCheckFP();

	int fd = MIPS_GET_FD(mips);
	int fs = mapFPR( MIPS_GET_FS(mips), dbl );
	invalidateFPR(fd);

	// fctiwz f0, fs
	GEN_FCTIWZ(F0, fs);
	// r0 = &FPR fd (see fprOffset)
	genFprAddress(R0, fd, 0);
	// stfiwx f0, 0, r0
	GEN_STFIWX(F0, 0, R0);
	
	return CONVERT_SUCCESS;
#endif
}

static int CEIL_W_FP(MIPS_instr mips, int dbl){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_CEIL_W)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_CEIL_W

	genCheckFP();

	set_rounding(PPC_ROUNDING_CEIL);

	int fd = MIPS_GET_FD(mips);
	int fs = mapFPR( MIPS_GET_FS(mips), dbl );
	invalidateFPR(fd);

	// fctiw f0, fs
	GEN_FCTIW(F0, fs);
	// r0 = &FPR fd (see fprOffset)
	genFprAddress(R0, fd, 0);
	// stfiwx f0, 0, r0
	GEN_STFIWX(F0, 0, R0);

	set_rounding(PPC_ROUNDING_NEAREST);
	return CONVERT_SUCCESS;
#endif
}

static int FLOOR_W_FP(MIPS_instr mips, int dbl){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_FLOOR_W)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_FLOOR_W

	genCheckFP();

	set_rounding(PPC_ROUNDING_FLOOR);

	int fd = MIPS_GET_FD(mips);
	int fs = mapFPR( MIPS_GET_FS(mips), dbl );
	invalidateFPR(fd);

	// fctiw f0, fs
	GEN_FCTIW(F0, fs);
	// r0 = &FPR fd (see fprOffset)
	genFprAddress(R0, fd, 0);
	// stfiwx f0, 0, r0
	GEN_STFIWX(F0, 0, R0);
	
	set_rounding(PPC_ROUNDING_NEAREST);
	return CONVERT_SUCCESS;
#endif
}

static int CVT_S_FP(MIPS_instr mips, int dbl){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_CVT_S)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_CVT_S

	genCheckFP();

	int fs = mapFPR( MIPS_GET_FS(mips), dbl );
	int fd = mapFPRNew( MIPS_GET_FD(mips), 0 );

	GEN_FRSP(fd, fs);
	return CONVERT_SUCCESS;
#endif
}

static int CVT_D_FP(MIPS_instr mips, int dbl){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_CVT_D)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_CVT_D

	genCheckFP();

	int fs = mapFPR( MIPS_GET_FS(mips), dbl );
	int fd = mapFPRNew( MIPS_GET_FD(mips), 1 );

	GEN_FMR(fd, fs);
	return CONVERT_SUCCESS;
#endif
}

static int CVT_W_FP(MIPS_instr mips, int dbl){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_CVT_W)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_CVT_W

	genCheckFP();

	// Set rounding mode according to r4300.fcr31
	GEN_LFD(F0, -4+offsetof(R4300,fcr31), DYNAREG_R4300);

	// FIXME: Here I have the potential to disable IEEE mode
	//          and enable inexact exceptions
	set_rounding_reg(F0);

	int fd = MIPS_GET_FD(mips);
	int fs = mapFPR( MIPS_GET_FS(mips), dbl );
	invalidateFPR(fd);
	int addr = mapRegisterTemp();

	// fctiw f0, fs
	GEN_FCTIW(F0, fs);
	// addr = &FPR fd (see fprOffset)
	genFprAddress(addr, fd, 0);
	// stfiwx f0, 0, addr
	GEN_STFIWX(F0, 0, addr);

	unmapRegisterTemp(addr);
	
	set_rounding(PPC_ROUNDING_NEAREST);
	return CONVERT_SUCCESS;
#endif
}

static int CVT_L_FP(MIPS_instr mips, int dbl){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_CVT_L)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_CVT_L

	genCheckFP();

	flushRegisters();
	int fd = MIPS_GET_FD(mips);
	mapFPR( MIPS_GET_FS(mips), dbl );
	invalidateFPR( MIPS_GET_FS(mips) );

	// FIXME: I'm fairly certain this will always trunc
	// convert
	GEN_B(add_jump(dbl ? (unsigned long)(&__fixdfdi) : (unsigned long)(&__fixsfdi), 1, 1), 0, 1);
	GEN_CRXOR(CR7*4+2, CR7*4+2, CR7*4+2);	// The unit is on, as this was checked before
	// TODO Tehpola again
	int addr = 5; // Use r5 for the addr (to not clobber r3/r4)
	// addr = &FPR fd (see fprOffset)
	genFprAddress(addr, fd, 1);
	// Load old LR
	GEN_LWZ(R0, DYNAOFF_LR, R1);
	// stw r3, 0(addr)
	GEN_STW(R3, 0, addr);
	// Restore LR
	GEN_MTLR(R0);
	// stw r4, 4(addr)
	GEN_STW(R4, 4, addr);
	return CONVERT_SUCCESS;
#endif
}

// -- Floating Point Comparisons --
// The result also stays in cr4 for a branch, see known_compare(). In a delay slot that field
// holds the condition of the branch.
#define FCC_CR (isDelaySlot ? CR1 : CR4)
#define FCC_SH(bit) ((FCC_CR*4 + (bit) - 8) & 31)
static int C_F_FP(MIPS_instr mips, int dbl){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_C_F)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_C_F

	genCheckFP();

	// lwz r0, 0(&fcr31)
	GEN_LWZ(R0, offsetof(R4300,fcr31), DYNAREG_R4300);
	// and r0, r0, 0xff7fffff (clear cond)
	GEN_RLWINM(R0, R0, 0, 9, 7);
	// stw r0, 0(&fcr31)
	GEN_STW(R0, offsetof(R4300,fcr31), DYNAREG_R4300);
	return CONVERT_SUCCESS;
#endif
}

static int C_UN_FP(MIPS_instr mips, int dbl){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_C_UN)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_C_UN

	genCheckFP();

	int fs = mapFPR( MIPS_GET_FS(mips), dbl );
	int ft = mapFPR( MIPS_GET_FT(mips), dbl );
	int sa = mapRegisterTemp();
	
	GEN_FCMPU(FCC_CR, fs, ft);
	GEN_LWZ(R0, offsetof(R4300,fcr31), DYNAREG_R4300);
	GEN_MFCR(sa);
	GEN_RLWIMI(R0, sa, FCC_SH(3), 8, 8);
	GEN_STW(R0, offsetof(R4300,fcr31), DYNAREG_R4300);
	
	unmapRegisterTemp(sa);
	return CONVERT_SUCCESS;
#endif
}

static int C_EQ_FP(MIPS_instr mips, int dbl){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_C_EQ)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_C_EQ

	genCheckFP();

	int fs = mapFPR( MIPS_GET_FS(mips), dbl );
	int ft = mapFPR( MIPS_GET_FT(mips), dbl );
	int sa = mapRegisterTemp();

	GEN_FCMPU(FCC_CR, fs, ft);
	GEN_LWZ(R0, offsetof(R4300,fcr31), DYNAREG_R4300);
	GEN_MFCR(sa);
	GEN_RLWIMI(R0, sa, FCC_SH(2), 8, 8);
	GEN_STW(R0, 0+offsetof(R4300,fcr31), DYNAREG_R4300);
	unmapRegisterTemp(sa);

	return CONVERT_SUCCESS;
#endif
}

static int C_UEQ_FP(MIPS_instr mips, int dbl){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_C_UEQ)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_C_UEQ

	genCheckFP();

	int fs = mapFPR( MIPS_GET_FS(mips), dbl );
	int ft = mapFPR( MIPS_GET_FT(mips), dbl );
	int sa = mapRegisterTemp();
	
	GEN_FCMPU(FCC_CR, fs, ft);
	GEN_LWZ(R0, offsetof(R4300,fcr31), DYNAREG_R4300);
	GEN_CROR(FCC_CR*4+2, FCC_CR*4+3, FCC_CR*4+2);
	GEN_MFCR(sa);
	GEN_RLWIMI(R0, sa, FCC_SH(2), 8, 8);
	GEN_STW(R0, offsetof(R4300,fcr31), DYNAREG_R4300);
	unmapRegisterTemp(sa);
	
	return CONVERT_SUCCESS;
#endif
}

static int C_OLT_FP(MIPS_instr mips, int dbl){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_C_OLT)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_C_OLT

	genCheckFP();

	int fs = mapFPR( MIPS_GET_FS(mips), dbl );
	int ft = mapFPR( MIPS_GET_FT(mips), dbl );
	int sa = mapRegisterTemp();
	
	GEN_FCMPU(FCC_CR, fs, ft);
	GEN_LWZ(R0, offsetof(R4300,fcr31), DYNAREG_R4300);
	GEN_MFCR(sa);
	GEN_RLWIMI(R0, sa, FCC_SH(0), 8, 8);
	GEN_STW(R0, offsetof(R4300,fcr31), DYNAREG_R4300);
	unmapRegisterTemp(sa);
	
	return CONVERT_SUCCESS;
#endif
}

static int C_ULT_FP(MIPS_instr mips, int dbl){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_C_ULT)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_C_ULT

	genCheckFP();

	int fs = mapFPR( MIPS_GET_FS(mips), dbl );
	int ft = mapFPR( MIPS_GET_FT(mips), dbl );
	int sa = mapRegisterTemp();
	
	GEN_FCMPU(FCC_CR, fs, ft);
	GEN_LWZ(R0, offsetof(R4300,fcr31), DYNAREG_R4300);
	GEN_CROR(FCC_CR*4+0, FCC_CR*4+3, FCC_CR*4+0);
	GEN_MFCR(sa);
	GEN_RLWIMI(R0, sa, FCC_SH(0), 8, 8);
	GEN_STW(R0, offsetof(R4300,fcr31), DYNAREG_R4300);
	unmapRegisterTemp(sa);
	
	return CONVERT_SUCCESS;
#endif
}

static int C_OLE_FP(MIPS_instr mips, int dbl){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_C_OLE)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_C_OLE

	genCheckFP();

	int fs = mapFPR( MIPS_GET_FS(mips), dbl );
	int ft = mapFPR( MIPS_GET_FT(mips), dbl );
	int sa = mapRegisterTemp();
	
	GEN_FCMPU(FCC_CR, fs, ft);
	GEN_LWZ(R0, offsetof(R4300,fcr31), DYNAREG_R4300);
	GEN_CRNOR(FCC_CR*4+2, FCC_CR*4+3, FCC_CR*4+1);
	GEN_MFCR(sa);
	GEN_RLWIMI(R0, sa, FCC_SH(2), 8, 8);
	GEN_STW(R0, offsetof(R4300,fcr31), DYNAREG_R4300);
	unmapRegisterTemp(sa);
	
	return CONVERT_SUCCESS;
#endif
}

static int C_ULE_FP(MIPS_instr mips, int dbl){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_C_ULE)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_C_ULE

	genCheckFP();

	int fs = mapFPR( MIPS_GET_FS(mips), dbl );
	int ft = mapFPR( MIPS_GET_FT(mips), dbl );
	int sa = mapRegisterTemp();
	
	GEN_FCMPU(FCC_CR, fs, ft);
	GEN_LWZ(R0, offsetof(R4300,fcr31), DYNAREG_R4300);
	GEN_CRORC(FCC_CR*4+2, FCC_CR*4+3, FCC_CR*4+1);
	GEN_MFCR(sa);
	GEN_RLWIMI(R0, sa, FCC_SH(2), 8, 8);
	GEN_STW(R0, offsetof(R4300,fcr31), DYNAREG_R4300);
	unmapRegisterTemp(sa);
	
	return CONVERT_SUCCESS;
#endif
}

static int C_SF_FP(MIPS_instr mips, int dbl){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_C_SF)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_C_SF

	genCheckFP();

	// lwz r0, 0(&fcr31)
	GEN_LWZ(R0, offsetof(R4300,fcr31), DYNAREG_R4300);
	// and r0, r0, 0xff7fffff (clear cond)
	GEN_RLWINM(R0, R0, 0, 9, 7);
	// stw r0, 0(&fcr31)
	GEN_STW(R0, offsetof(R4300,fcr31), DYNAREG_R4300);
	return CONVERT_SUCCESS;
#endif
}

static int C_NGLE_FP(MIPS_instr mips, int dbl){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_C_NGLE)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_C_NGLE

	genCheckFP();

	// lwz r0, 0(&fcr31)
	GEN_LWZ(R0, offsetof(R4300,fcr31), DYNAREG_R4300);
	// and r0, r0, 0xff7fffff (clear cond)
	GEN_RLWINM(R0, R0, 0, 9, 7);
	// stw r0, 0(&fcr31)
	GEN_STW(R0, offsetof(R4300,fcr31), DYNAREG_R4300);
	return CONVERT_SUCCESS;
#endif
}

static int C_SEQ_FP(MIPS_instr mips, int dbl){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_C_SEQ)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_C_SEQ

	genCheckFP();

	int fs = mapFPR( MIPS_GET_FS(mips), dbl );
	int ft = mapFPR( MIPS_GET_FT(mips), dbl );
	int sa = mapRegisterTemp();
	
	GEN_FCMPU(FCC_CR, fs, ft);
	GEN_LWZ(R0, offsetof(R4300,fcr31), DYNAREG_R4300);
	GEN_MFCR(sa);
	GEN_RLWIMI(R0, sa, FCC_SH(2), 8, 8);
	GEN_STW(R0, offsetof(R4300,fcr31), DYNAREG_R4300);
	unmapRegisterTemp(sa);
	return CONVERT_SUCCESS;
#endif
}

static int C_NGL_FP(MIPS_instr mips, int dbl){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_C_NGL)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_C_NGL

	genCheckFP();

	int fs = mapFPR( MIPS_GET_FS(mips), dbl );
	int ft = mapFPR( MIPS_GET_FT(mips), dbl );
	int sa = mapRegisterTemp();

	GEN_FCMPU(FCC_CR, fs, ft);
	GEN_LWZ(R0, offsetof(R4300,fcr31), DYNAREG_R4300);
	GEN_MFCR(sa);
	GEN_RLWIMI(R0, sa, FCC_SH(2), 8, 8);
	GEN_STW(R0, offsetof(R4300,fcr31), DYNAREG_R4300);
	unmapRegisterTemp(sa);
	return CONVERT_SUCCESS;
#endif
}

static int C_LT_FP(MIPS_instr mips, int dbl){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_C_LT)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_C_LT

	genCheckFP();

	int fs = mapFPR( MIPS_GET_FS(mips), dbl );
	int ft = mapFPR( MIPS_GET_FT(mips), dbl );
	int sa = mapRegisterTemp();
	
	GEN_FCMPU(FCC_CR, fs, ft);
	GEN_LWZ(R0, offsetof(R4300,fcr31), DYNAREG_R4300);
	GEN_MFCR(sa);
	GEN_RLWIMI(R0, sa, FCC_SH(0), 8, 8);
	GEN_STW(R0, offsetof(R4300,fcr31), DYNAREG_R4300);
	unmapRegisterTemp(sa);
	return CONVERT_SUCCESS;
#endif
}

static int C_NGE_FP(MIPS_instr mips, int dbl){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_C_NGE)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_C_NGE

	genCheckFP();

	int fs = mapFPR( MIPS_GET_FS(mips), dbl );
	int ft = mapFPR( MIPS_GET_FT(mips), dbl );
	int sa = mapRegisterTemp();

	GEN_FCMPU(FCC_CR, fs, ft);
	GEN_LWZ(R0, offsetof(R4300,fcr31), DYNAREG_R4300);
	GEN_MFCR(sa);
	GEN_RLWIMI(R0, sa, FCC_SH(0), 8, 8);
	GEN_STW(R0, offsetof(R4300,fcr31), DYNAREG_R4300);
	unmapRegisterTemp(sa);
	return CONVERT_SUCCESS;
#endif
}

static int C_LE_FP(MIPS_instr mips, int dbl){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_C_LE)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_C_LE

	genCheckFP();

	int fs = mapFPR( MIPS_GET_FS(mips), dbl );
	int ft = mapFPR( MIPS_GET_FT(mips), dbl );
	int sa = mapRegisterTemp();
	
	GEN_FCMPU(FCC_CR, fs, ft);
	GEN_LWZ(R0, offsetof(R4300,fcr31), DYNAREG_R4300);
	GEN_CRNOR(FCC_CR*4+2, FCC_CR*4+3, FCC_CR*4+1);
	GEN_MFCR(sa);
	GEN_RLWIMI(R0, sa, FCC_SH(2), 8, 8);
	GEN_STW(R0, offsetof(R4300,fcr31), DYNAREG_R4300);
	unmapRegisterTemp(sa);
	return CONVERT_SUCCESS;
#endif
}

static int C_NGT_FP(MIPS_instr mips, int dbl){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_C_NGT)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_C_NGT

	genCheckFP();

	int fs = mapFPR( MIPS_GET_FS(mips), dbl );
	int ft = mapFPR( MIPS_GET_FT(mips), dbl );
	int sa = mapRegisterTemp();

	GEN_FCMPU(FCC_CR, fs, ft);
	GEN_LWZ(R0, offsetof(R4300,fcr31), DYNAREG_R4300);
	GEN_CRNOR(FCC_CR*4+2, FCC_CR*4+3, FCC_CR*4+1);
	GEN_MFCR(sa);
	GEN_RLWIMI(R0, sa, FCC_SH(2), 8, 8);
	GEN_STW(R0, offsetof(R4300,fcr31), DYNAREG_R4300);
	unmapRegisterTemp(sa);
	return CONVERT_SUCCESS;
#endif
}

static int (*gen_cop1_fp[64])(MIPS_instr, int) =
{
   ADD_FP    ,SUB_FP    ,MUL_FP   ,DIV_FP    ,SQRT_FP   ,ABS_FP    ,MOV_FP   ,NEG_FP    ,
   ROUND_L_FP,TRUNC_L_FP,CEIL_L_FP,FLOOR_L_FP,ROUND_W_FP,TRUNC_W_FP,CEIL_W_FP,FLOOR_W_FP,
   NI_COP   ,NI_COP   ,NI_COP  ,NI_COP   ,NI_COP   ,NI_COP   ,NI_COP  ,NI_COP   ,
   NI_COP   ,NI_COP   ,NI_COP  ,NI_COP   ,NI_COP   ,NI_COP   ,NI_COP  ,NI_COP   ,
   CVT_S_FP  ,CVT_D_FP  ,NI_COP  ,NI_COP   ,CVT_W_FP  ,CVT_L_FP  ,NI_COP  ,NI_COP   ,
   NI_COP   ,NI_COP   ,NI_COP  ,NI_COP   ,NI_COP   ,NI_COP   ,NI_COP  ,NI_COP   ,
   C_F_FP    ,C_UN_FP   ,C_EQ_FP  ,C_UEQ_FP  ,C_OLT_FP  ,C_ULT_FP  ,C_OLE_FP ,C_ULE_FP  ,
   C_SF_FP   ,C_NGLE_FP ,C_SEQ_FP ,C_NGL_FP  ,C_LT_FP   ,C_NGE_FP  ,C_LE_FP  ,C_NGT_FP
};

static int S(MIPS_instr mips){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_S)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_S
	return gen_cop1_fp[ MIPS_GET_FUNC(mips) ](mips, 0);
#endif
}

static int D(MIPS_instr mips){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_D)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_D
	return gen_cop1_fp[ MIPS_GET_FUNC(mips) ](mips, 1);
#endif
}

static const float two16 = 0x1p16;

static int CVT_FP_W(MIPS_instr mips, int dbl){
	r4300.two16 = two16;
	genCheckFP();

	int fs = MIPS_GET_FS(mips);
	flushFPR(fs);
	int fd = mapFPRNew( MIPS_GET_FD(mips), dbl );
	int r2 = mapRegisterTemp();
	int tmp = mapFPRTemp();

	// Get the integer value into a GPR
	// r2 = &FPR fs (see fprOffset)
	genFprAddress(r2, fs, 0);
	GEN_LFS(F0, offsetof(R4300,two16), DYNAREG_R4300);

	GEN_PSQ_L(fd, 0, r2, QR7);
	GEN_PSQ_L(tmp, 2, r2, QR5);
	GEN_FMADD(fd, fd, F0, tmp, dbl);

	unmapFPRTemp(tmp);
	unmapRegisterTemp(r2);
	return CONVERT_SUCCESS;
}

static int W(MIPS_instr mips){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_W)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_W

	int func = MIPS_GET_FUNC(mips);

	if(func == MIPS_FUNC_CVT_S_) return CVT_FP_W(mips, 0);
	if(func == MIPS_FUNC_CVT_D_) return CVT_FP_W(mips, 1);
	else return CONVERT_ERROR;
#endif
}

static int CVT_FP_L(MIPS_instr mips, int dbl){
	r4300.two16 = two16;
	genCheckFP();

	int fs = MIPS_GET_FS(mips);
	flushFPR(fs);
	mapFPRNew( MIPS_GET_FD(mips), dbl ); // f1
	int fd = mapFPRNew( MIPS_GET_FD(mips), dbl );
	int r2 = mapRegisterTemp();
	int tmp = mapFPRTemp();

	// Get the long value into GPRs
	// r2 = &FPR fs (see fprOffset)
	genFprAddress(r2, fs, 1);
	GEN_LFS(F0, offsetof(R4300,two16), DYNAREG_R4300);
	GEN_PSQ_L(fd, 0, r2, QR7);
	GEN_PSQ_L(tmp, 2, r2, QR5);
	GEN_FMADD(fd, fd, F0, tmp, dbl);
	GEN_PSQ_L(tmp, 4, r2, QR5);
	GEN_FMADD(fd, fd, F0, tmp, dbl);
	GEN_PSQ_L(tmp, 6, r2, QR5);
	GEN_FMADD(fd, fd, F0, tmp, dbl);
	
	unmapRegisterTemp(r2);
	unmapFPRTemp(tmp);
	
	return CONVERT_SUCCESS;
}

static int L(MIPS_instr mips){
#if defined(INTERPRET_FP) || defined(INTERPRET_FP_L)
	genCallInterp(mips);
	return INTERPRETED;
#else // INTERPRET_FP || INTERPRET_FP_L

	int func = MIPS_GET_FUNC(mips);

	if(func == MIPS_FUNC_CVT_S_) return CVT_FP_L(mips, 0);
	if(func == MIPS_FUNC_CVT_D_) return CVT_FP_L(mips, 1);
	else return CONVERT_ERROR;
#endif
}

static int (*gen_cop1[32])(MIPS_instr) =
{
   MFC1, DMFC1, CFC1, NI, MTC1, DMTC1, CTC1, NI,
   BC  , NI   , NI  , NI, NI  , NI   , NI  , NI,
   S   , D    , NI  , NI, W   , L    , NI  , NI,
   NI  , NI   , NI  , NI, NI  , NI   , NI  , NI
};

static int COP1(MIPS_instr mips){
	return gen_cop1[MIPS_GET_RS(mips)](mips);
}

static int (*gen_ops[64])(MIPS_instr) =
{
   SPECIAL, REGIMM, J   , JAL  , BEQ , BNE , BLEZ , BGTZ ,
   ADDI   , ADDIU , SLTI, SLTIU, ANDI, ORI , XORI , LUI  ,
   COP0   , COP1  , NI  , NI   , BEQL, BNEL, BLEZL, BGTZL,
   DADDI  , DADDIU, LDL , LDR  , NI  , NI  , NI   , NI   ,
   LB     , LH    , LWL , LW   , LBU , LHU , LWR  , LWU  ,
   SB     , SH    , SWL , SW   , SDL , SDR , SWR  , CACHE,
   LL     , LWC1  , NI  , NI   , NI  , LDC1, NI   , LD   ,
   SC     , SWC1  , NI  , NI   , NI  , SDC1, NI   , SD
};



static void genCallInterp(MIPS_instr mips){
	ag_want_interpreted(mips);
	flushRegisters();
	reset_code_addr();
	// Pass in whether this instruction is in the delay slot
	GEN_LI(R5, isDelaySlot);
	// Load our argument into r3 (mips)
	GEN_LIS(R3, extractUpper16(mips));
	// Load the current PC as the second arg
	GEN_LIS(R4, extractUpper16(get_src_pc()));
	// Load the lower halves of mips and PC
	GEN_ADDI(R3, R3, extractLower16(mips));
	GEN_ADDI(R4, R4, extractLower16(get_src_pc()));
	// Branch to decodeNInterpret
	genClockCarry(1);
	GEN_B(add_jump((unsigned long)(&ag_clock_interpret), 1, 1), 0, 1);
	// Load the old LR
	GEN_LWZ(R0, DYNAOFF_LR, R1);
	// Check if the PC changed
	GEN_CMPI(CR5, R3, 0);
	// Restore the LR 
	GEN_MTLR(R0);
	// if decodeNInterpret returned an address
	//   jumpTo it
	GEN_BNELR(CR5, 0);
	genClockCarryBack(1);
	// An interpreted MTC0 to Status may have changed FR, so pick up DYNAREG_FPRODD again
	if(MIPS_GET_OPCODE(mips) == MIPS_OPCODE_COP0 && MIPS_GET_RS(mips) == 4 && MIPS_GET_RD(mips) == 12){
		GEN_LIS(DYNAREG_FPRODD, extractUpper16((unsigned int)&fpr_odd_base));
		GEN_LWZ(DYNAREG_FPRODD, extractLower16((unsigned int)&fpr_odd_base), DYNAREG_FPRODD);
	}

	if(mips_is_jump(mips)) delaySlotNext = 2;
}

static void genJumpTo(unsigned int loc, unsigned int type){

	if(type == JUMPTO_REG){
		// Load the register as the return value
		GEN_LWZ(R3, (loc*8+4)+offsetof(R4300,gpr), DYNAREG_R4300);
		// Count - next_interrupt, which ag_return turns into the clock for that address
		GEN_ADDI(R4, DYNAREG_CLOCK, get_src_ticks());
		GEN_B(add_jump((unsigned long)(&ag_return), 1, 1), 0, 0);
	} else {
		// Calculate the destination address
		loc <<= 2;
		if(type == JUMPTO_OFF) loc += get_src_pc();
		else loc |= get_src_pc() & 0xf0000000;
		GEN_ADDI(DYNAREG_CLOCK, DYNAREG_CLOCK, (int)get_src_ticks() - clock_ticks(loc));
		// Room for RecompCache_Link: make the destination the LRU and branch there
		set_next_dst(PPC_NOP);
		set_next_dst(PPC_NOP);
		GEN_BGE(CR0, 2, 0, 0);
		set_next_dst(PPC_NOP);
		// Until then, tell the trampoline what to link
		GEN_LIS(DYNAREG_FUNC, (unsigned int)current_func >> 16);
		GEN_ORI(DYNAREG_FUNC, DYNAREG_FUNC, (unsigned int)current_func);
		// Load the address as the return value
		GEN_LIS(R3, extractUpper16(loc));
		GEN_ADDI(R3, R3, extractLower16(loc));
		// Since we could be linking, return on interrupt
		GEN_BGELR(CR0, 0);
		GEN_BLR(1);
	}
}


// Compares Count after the instruction read last with the next interrupt, in cr0
static void genCheckCount(void){
	GEN_ADDIC_(R0, DYNAREG_CLOCK, get_src_ticks());
}

// What the clock has to gain when the address of an instruction is given to other code: nothing,
// or a page when it was counted on into the next one. back is how many instructions it is before
// the one after the one read last.
static int clock_carry(int back){
	return (int)(get_src_ticks() - back*count_per_op) - clock_ticks(get_src_pc() + 4 - back*4);
}
void genClockCarry(int back){
	int carry = clock_carry(back);
	if(carry) GEN_ADDI(DYNAREG_CLOCK, DYNAREG_CLOCK, carry);
}

// After a call that came back to this function
static void genClockCarryBack(int back){
	int carry = clock_carry(back);
	if(carry) GEN_ADDI(DYNAREG_CLOCK, DYNAREG_CLOCK, -carry);
}

// Return to the trampoline for the interrupt found by genCheckCount, or go on here
static void genInterruptExit(const RegCacheState* live){
	unsigned int pc = get_src_pc()+4;
	int due = add_jump_far(0, 0);
	GEN_BGE(CR0, due, 0, 0);
	PowerPC_instr* go_on = get_curr_dst();
	begin_rare(due);
	emitFlushOf(live);
	genClockCarry(0);
	GEN_LIS(R3, extractUpper16(pc));
	GEN_ADDI(R3, R3, extractLower16(pc));
	GEN_BLR(0);
	// An interrupt comes back here, and then everything is as it was. Load the registers again.
	if(add_resume_point()){
		int k;
		emitReloadOf(live);
		for(k = 1; k < 4; k++){
			const int owner = pointerState.owner[k], ptr = DYNAREG_PTR + k;
			if(live->regMap[owner].constant != 2*k) continue;
			genLoadLow(ptr, owner);
			if(k < 3){
				GEN_XORIS(ptr, ptr, 0x8000);
				GEN_CMPL(CR1 + k, ptr, DYNAREG_RAMSIZE);
			} else {
				GEN_RLWINM(ptr, ptr, 0, 8, 31);
			}
			GEN_ADD(ptr, ptr, DYNAREG_RDRAM);
		}
		int back = add_jump_far(1, go_on);
		GEN_B(back, 0, 0);
	}
	end_rare();
}

// Check whether we need to take a FP unavailable exception
// count is how many source instructions were swallowed: the exception belongs to the first
static void genCheckFPRun(int count){
	if(FP_need_check || isDelaySlot){
		// Registers are only written back on the way out, as with the memory fast path
		const unsigned int pc = get_src_pc() - 4*(count-1);
		RegCacheState live;
		snapshotRegisters(&live);
		// beq cr7, unusable
		//   CR7 holds the result of comparing CU1 in Status with zero, see guest_clock.S
		int unusable = add_jump_far(0, 0);
		GEN_BEQ(CR7, unusable, 0, 0);
		begin_rare(unusable);
		emitFlushOf(&live);
		genClockCarry(count);
		// Load the current PC as arg 1 (upper half)
		GEN_LIS(R3, extractUpper16(pc));
		// Pass in whether this instruction is in the delay slot as arg 2
		GEN_LI(R4, isDelaySlot);
		// Current PC (lower half)
		GEN_ADDI(R3, R3, extractLower16(pc));
		// Call dyna_check_cop1_unusable
		GEN_B(add_jump((unsigned long)(&ag_clock_cop1), 1, 1), 0, 1);
		// Load the old LR
		GEN_LWZ(R0, DYNAOFF_LR, R1);
		// Restore the LR
		GEN_MTLR(R0);
		// Return to trampoline
		GEN_BLR(0);
		end_rare();
		// Don't check for the rest of this mapping
		// Unless this instruction is in a delay slot
		FP_need_check = isDelaySlot;
	}
}
static void genCheckFP(void){ genCheckFPRun(1); }

// Call dyna_mem for the guest address in R3, with the register cache written back
static void genSlowAccess(memType type, int count, int reverse, int _rt){
	if(type == MEM_SD || type == MEM_SDL || type == MEM_SDR) genStoreUpper(count, _rt);
	GEN_LI(R4, _rt);
	GEN_LI(R5, count);
	// Pass PC as arg 5 (upper half)
	GEN_LIS(R7, (get_src_pc()+4)>>16);
	// type passed as arg 4
	GEN_LI(R6, type);
	// Lower half of PC
	GEN_ORI(R7, R7, get_src_pc()+4);
	// isDelaySlot as arg 6
	GEN_LI(R8, isDelaySlot);
	// reverse as arg 7
	GEN_LI(R9, reverse);
	// call dyna_mem
	genClockCarry(0);
	GEN_B(add_jump((unsigned long)&ag_clock_mem, 1, 1), 0, 1);
	// Load old LR
	GEN_LWZ(R0, DYNAOFF_LR, R1);
	// Check whether we need to take an interrupt
	GEN_CMPI(CR5, R3, 0);
	// Restore LR
	GEN_MTLR(R0);
	// If so, return to trampoline
	GEN_BNELR(CR5, 0);
	genClockCarryBack(0);
}

#ifdef FASTMEM
// -- Host pointers --
// When a register points into RDRAM and is used as a base more than once, its host address stays
// in DYNAREG_PTR+k, and each access is one instruction with the guest's displacement. For k = 1
// and 2, CR1+k says "less" if the register really is in RDRAM. That is checked once, and every
// access branches on it. Pointer 3 is for the registers that are not checked. The displacement
// can reach 32 KB past either end, so RDRAM has that much room around it (n64.c).

static int pickPointer(void){
	int k;
	for(k = 1; k < 3; k++)
		if(getRegisterPointer(pointerState.owner[k]) != k) return k;
	k = 3 - pointerState.used;
	setRegisterPointer(pointerState.owner[k], 0);
	return k;
}

// LB, LH, LW, LBU, LHU, LWU, SB, SH, SW, LWC1, LDC1, LD, SWC1, SDC1 and SD, by opcode - 32
#define POINTER_OPS 0xA2A20BBBu

// Whether the code goes straight on to another access through this register
static int isBaseUsedAgain(int base){
	int i;
	MIPS_instr w;
	for(i = 0; i < 16 && peek_src(i, &w); i++){
		const unsigned int op = w >> 26;
		if(op >= 32 && MIPS_GET_RS(w) == base && (POINTER_OPS >> (op-32) & 1)) return 1;
		// What is known stays known where a branch isn't taken
		if(mips_is_jump(w)){
			if((op & 0x3c) == 4 || (op & 0x3c) == 20) continue;
			return 0;
		}
		// Close enough to what an instruction writes. A wrong guess only costs time.
		if((op ? op < 40 && MIPS_GET_RT(w) == base : MIPS_GET_RD(w) == base)) return 0;
	}
	return 0;
}

// Loads and stores that can use a host address, with (k) or without a pointer that stays.
static void genHostAccess(memType type, int count, int reverse, int _rs, int _rt, int immed, int size,
                          int k, int isNew, int isChecked, int isUnsafe, int tlbTier){
	const int cr = k ? CR1 + k : CR0;
	RegCacheState before, after;
	int i, ptr = DYNAREG_PTR + k, rd = 0, tmp = 0, rs = 0, bytes = 0, slow = 0;
	PowerPC_instr* access;

	if(!k){ ptr = mapRegisterTemp(); isNew = 1; }
	if(isUnsafe || tlbTier) tmp = mapRegisterTemp();
	if(isUnsafe || tlbTier) rd = mapRegisterTemp();
	if(isUnsafe || tlbTier || isNew) rs = mapRegister(_rs);
	if(k){
		if(isNew){
			if(k == 3 && getRegisterPointer(pointerState.owner[3]) == 3) setRegisterPointer(pointerState.owner[3], 0);
			pointerState.owner[k] = _rs;
			setRegisterPointer(_rs, k);
		}
		if(k < 3) pointerState.used = k;
	}
	if(isNew){
		if(isChecked){
			// Below ram_size in KSEG0. KSEG1 takes the long way, games rarely use it for RDRAM.
			GEN_XORIS(ptr, rs, 0x8000);
			GEN_CMPL(cr, ptr, DYNAREG_RAMSIZE);
		} else {
			GEN_RLWINM(ptr, rs, 0, 8, 31);
		}
		GEN_ADD(ptr, ptr, DYNAREG_RDRAM);
	}
	if(isChecked){
		snapshotRegisters(&before);
		slow = add_jump_far(0, 0);
		GEN_BGE(cr, slow, 0, 0);
	}
	access = get_curr_dst();
	// A run of registers may take the one of the base
	const int at = immed || count > 1 ? rd : rs;
	if(isUnsafe && at == rd) GEN_ADDI(rd, rs, immed);

	for(i = 0; i < count; i++){
		const int off = immed + bytes;
		RegMapping pair;
		int rt;
		switch(type){
			case MEM_LW:   rt = mapRegisterNew(_rt + i); GEN_LWZ(rt, off, ptr); bytes += 4; break;
			case MEM_LWU:  rt = mapRegisterNewUnsigned(_rt + i); GEN_LWZ(rt, off, ptr); bytes += 4; break;
			case MEM_LH:   rt = mapRegisterNew(_rt + i); GEN_LHA(rt, off, ptr); bytes += 2; break;
			case MEM_LHU:  rt = mapRegisterNew(_rt + i); GEN_LHZ(rt, off, ptr); bytes += 2; break;
			case MEM_LB:   rt = mapRegisterNew(_rt + i); GEN_LBZ(rt, off, ptr); GEN_EXTSB(rt, rt); bytes += 1; break;
			case MEM_LBU:  rt = mapRegisterNew(_rt + i); GEN_LBZ(rt, off, ptr); bytes += 1; break;
			case MEM_LD:
				pair = mapRegister64New(_rt + i);
				GEN_LWZ(pair.hi, off, ptr); GEN_LWZ(pair.lo, off+4, ptr); bytes += 8; break;
			case MEM_LWC1: rt = mapFPRNew(_rt + i*2, 0); GEN_LFS(rt, off, ptr); bytes += 4; break;
			case MEM_LDC1: rt = mapFPRNew(_rt + i*2, 1); GEN_LFD(rt, off, ptr); bytes += 8; break;
			case MEM_SW:   rt = mapRegister(_rt + i); GEN_STW(rt, off, ptr); bytes += 4; break;
			case MEM_SH:   rt = mapRegister(_rt + i); GEN_STH(rt, off, ptr); bytes += 2; break;
			case MEM_SB:   rt = mapRegister(_rt + i); GEN_STB(rt, off, ptr); bytes += 1; break;
			case MEM_SD:
				pair = mapRegister64(_rt + i);
				GEN_STW(pair.hi, off, ptr); GEN_STW(pair.lo, off+4, ptr); bytes += 8; break;
			case MEM_SWC1: rt = mapFPR(_rt + i*2, 0); GEN_STFS(rt, off, ptr); bytes += 4; break;
			case MEM_SDC1: rt = mapFPR(_rt + i*2, 1); GEN_STFD(rt, off, ptr); bytes += 8; break;
			default: break;
		}
	}
	if(isUnsafe) genCheckMemoryRange(at, tmp, bytes);

	if(isChecked){
		PowerPC_instr* past = get_curr_dst();
		snapshotRegisters(&after);
		begin_rare(slow);
		if(isNew){
			// KSEG1 after all?
			GEN_RLWINM(ptr, rs, 0, 3, 1);
			GEN_XORIS(ptr, ptr, 0x8000);
			GEN_CMPL(cr, ptr, DYNAREG_RAMSIZE);
			GEN_ADD(ptr, ptr, DYNAREG_RDRAM);
			int again = add_jump_far(0, access);
			GEN_BLT(cr, again, 0, 0);
		}
		if(tlbTier){
			// Look the page up in tlb_LUT_r. If it maps into rdram, load from there. Else go on
			// to dyna_mem. The pointer is made again for each access then, as cr stays as it is.
			const unsigned int lut = (unsigned int)tlb_r;
			GEN_ADDI(rd, rs, immed);
			if(count > 1){
				// The whole burst has to stay inside the page
				GEN_RLWINM(R0, rd, 0, 20, 31);
				GEN_CMPLI(CR0, R0, 0x1000 - count*size);
				GEN_BGT(CR0, 13, 0, 0);
			}
			GEN_RLWINM(tmp, rd, 12, 20, 29);			// the upper 10 bits * 4
			GEN_ADDIS(tmp, tmp, (lut + 0x8000) >> 16);
			GEN_LWZ(tmp, (short)(lut & 0xFFFF), tmp);	// tlb_r[page >> 10]
			GEN_RLWINM(R0, rd, 22, 20, 29);				// (page & 1023) * 4
			GEN_LWZX(tmp, tmp, R0);
			// 0x80000000 | paddr when mapped, 0 when not, so one check covers both
			GEN_XORIS(tmp, tmp, 0x8000);
			GEN_CMPL(CR0, tmp, DYNAREG_RAMSIZE);
			GEN_BGE(CR0, 5, 0, 0);
			GEN_RLWIMI(tmp, rd, 0, 20, 31);				// the offset in the page
			GEN_ADDI(ptr, tmp, -immed);
			GEN_ADD(ptr, ptr, DYNAREG_RDRAM);
			int found = add_jump_far(1, access);
			GEN_B(found, 0, 0);
		}
		emitFlushOf(&before);
		// The guest register is in memory now, wherever it was
		genLoadLow(R3, _rs);
		GEN_ADDI(R3, R3, immed);
		genSlowAccess(type, count, reverse, _rt);
		emitReloadOf(&after);
		int back = add_jump_far(1, past);
		GEN_B(back, 0, 0);
		end_rare();
	}
	if(isUnsafe || tlbTier){ unmapRegisterTemp(rd); unmapRegisterTemp(tmp); }
	if(!k) unmapRegisterTemp(ptr);
}
#endif

static void genCallDynaMem(memType type, int count, int reverse, int _rs, int _rt, short immed){
	int isPhysical = 1, isVirtual = 1, isUnsafe = 1;
	int isConstant = isRegisterConstant(_rs);
	int constant = getRegisterConstant(_rs) + immed;
	int i;
	
	// k0, k1, gp and sp. Compilers use s8 like any other register.
	if(_rs >= MIPS_REG_K0 && _rs != 30){
		isUnsafe = 0;
		if(!isConstant){
			isConstant = 2;
			constant = r4300.gpr[_rs];	// This feels broken.
		}
	}

#ifdef FASTMEM	
	if(isConstant){
		if(((unsigned int)constant & 0xC0000000) == 0x80000000 && ((unsigned int)constant & 0x1FFFFFFF) < ram_size)
			isVirtual = 0;
		else
			isPhysical = 0;
		
		uint32_t phys = constant & 0x1FFFFFFF;
		if (type >= MEM_SW && phys >= 0x03F00000 && phys <= 0x04900000) {
			isUnsafe = 0;
		}
	}
	// A guessed base (isConstant == 2) is only what the register held at recompile time, so a
	// guess outside rdram doesn't mean the access will be. Keep the checked fast path for those.
	if(isConstant == 2 && !isPhysical)
		isPhysical = 1;
#endif

#ifdef FASTMEM_TLB_TIER
	int tlbTier = dynarec_tlb_tier &&
	              (type == MEM_LW || type == MEM_LHU || type == MEM_LBU || type == MEM_LWC1);
	// A constant TLB mapped address has no fast path at all, so give it the checked one. The
	// range check always misses and the tier serves it. isConstant is dropped so the fast path
	// loads through rd, which the tier rewrites, rather than straight from the constant.
	if(tlbTier && isConstant == 1 && !isPhysical && (constant & 0xC0000000) != 0x80000000){
		isPhysical = 1;
		isConstant = 0;
	}
#endif
	
	if(type == MEM_LDL || type == MEM_LDR || type == MEM_SDL || type == MEM_SDR){
		isPhysical = 0;
		isVirtual = 1;
	}
	
	if(type < MEM_SW || type > MEM_SD)
		isUnsafe = 0;

	if(type == MEM_LWC1 || type == MEM_LDC1 || type == MEM_SWC1 || type == MEM_SDC1)
		genCheckFPRun(count);

#ifdef FASTMEM
	// By type, LW to SDR: log2 of the size, or 9 without a host pointer
	static const unsigned char sizes[] = { 2,1,0,3,2,1,0,2,3, 9,9,9,9,9, 2,1,0,3,2,3, 9,9,9,9,9 };
	if(isPhysical && (isVirtual || isConstant == 2) && isConstant != 1 && sizes[type] < 9 &&
	   immed + (count << sizes[type]) <= 32767 && immed > -32768){
		int k = getRegisterPointer(_rs), isNew = 0;
		if(k == 3 && isVirtual) k = 0;
		else if(!k && isBaseUsedAgain(_rs)){
			k = isVirtual ? pickPointer() : 3;
			isNew = 1;
		}
#ifndef FASTMEM_TLB_TIER
		const int tlbTier = 0;
#endif
		genHostAccess(type, count, reverse, _rs, _rt, immed, 1 << sizes[type], k, isNew, isVirtual,
		              isUnsafe, tlbTier && isVirtual);
		return;
	}
#endif

#if defined(FASTMEM_HOT_NOFLUSH) && defined(FASTMEM)
	// Keep the register cache live across the rdram fast path
	int hotNoFlush = isPhysical && isVirtual &&
	                 (type == MEM_LW  || type == MEM_LWU ||
	                  type == MEM_LH  || type == MEM_LHU ||
	                  type == MEM_LB  || type == MEM_LBU ||
	                  type == MEM_LD  || type == MEM_LL  ||
	                  type == MEM_LWC1 || type == MEM_LDC1 ||
	                  type == MEM_SW  || type == MEM_SH  ||
	                  type == MEM_SB  || type == MEM_SD  ||
	                  type == MEM_SWC1 || type == MEM_SDC1);
	RegCacheState hot_split, hot_out;
#else
	const int hotNoFlush = 0;
#endif

	if(isVirtual && !hotNoFlush){
		flushRegisters();
		reset_code_addr_burst(count);
	}

	int rd = mapRegisterTemp();
	int tmp = mapRegisterTemp();
	int rs = mapRegister(_rs);
	
	// addr = rs + immed
	GEN_ADDI(rd, rs, immed);

#if defined(FASTMEM_HOT_NOFLUSH) && defined(FASTMEM)
	// Snapshot the cache
	if(hotNoFlush) snapshotRegisters(&hot_split);
#endif

#ifdef FASTMEM
	int to_slow_id;
	PowerPC_instr* ts_preCall;
	if(isPhysical && isVirtual){
		// If base in physical memory
		GEN_XORIS(R0, rs, 0x8000);
		GEN_ANDIS(R0, R0, 0xDFFF & ~(ram_mask >> 16));
		to_slow_id = add_jump_special(0);
		GEN_BNE(CR0, to_slow_id, 0, 0);
		ts_preCall = get_curr_dst();
	}

	if(isPhysical){
		switch(type){
			case MEM_LW:
			{
				if(isConstant==1 && (((constant) & 0x7FFFFC) + (count*4) < 32767)) {
					// Save an instruction for lowmem stuff if we can.
					for(i = 0; i < count; i++){
						unsigned int phys = (i*4) + (constant & 0x7FFFFC);
						int rt = mapRegisterNew(_rt + i);
						GEN_LWZ(rt, phys, DYNAREG_RDRAM);
					}
				}
				else {
					for(i = 0; i < count; i++){
						int rt = mapRegisterNew(_rt + i);
						if(i == 0){
							GEN_RLWINM(tmp, rd, 0, 8, 29);
							GEN_LWZUX(rt, tmp, DYNAREG_RDRAM);
						} else {
							GEN_LWZ(rt, i*4, tmp);
						}
					}
				}
				break;
			}
			case MEM_LWU:
			{
				if(isConstant==1 && (((constant) & 0x7FFFFC) + (count*4) < 32767)) {
					for(i = 0; i < count; i++){
						unsigned int phys = (i*4) + (constant & 0x7FFFFC);
						int rt = mapRegisterNewUnsigned(_rt + i);
						GEN_LWZ(rt, phys, DYNAREG_RDRAM);
					}
				}
				else {
					for(i = 0; i < count; i++){
						int rt = mapRegisterNewUnsigned(_rt + i);
						if(i == 0){
							GEN_RLWINM(tmp, rd, 0, 8, 29);
							GEN_LWZUX(rt, tmp, DYNAREG_RDRAM);
						} else {
							GEN_LWZ(rt, i*4, tmp);
						}
					}
				}
				break;
			}
			case MEM_LH:
			{
				if(isConstant==1 && (((constant) & 0x7FFFFE) + (count*2) < 32767)) {
					for(i = 0; i < count; i++){
						unsigned int phys = (i*2) + (constant & 0x7FFFFE);
						int rt = mapRegisterNew(_rt + i);
						GEN_LHA(rt, phys, DYNAREG_RDRAM);
					}
				}
				else {
					for(i = 0; i < count; i++){
						int rt = mapRegisterNew(_rt + i);
						if(i == 0){
							GEN_RLWINM(tmp, rd, 0, 8, 30);
							GEN_LHAUX(rt, tmp, DYNAREG_RDRAM);
						} else {
							GEN_LHA(rt, i*2, tmp);
						}
					}
				}
				break;
			}
			case MEM_LHU:
			{
				if(isConstant==1 && (((constant) & 0x7FFFFE) + (count*2) < 32767)) {
					for(i = 0; i < count; i++){
						unsigned int phys = (i*2) + (constant & 0x7FFFFE);
						int rt = mapRegisterNew(_rt + i);
						GEN_LHZ(rt, phys, DYNAREG_RDRAM);
					}
				}
				else {
					for(i = 0; i < count; i++){
						int rt = mapRegisterNew(_rt + i);
						if(i == 0){
							GEN_RLWINM(tmp, rd, 0, 8, 30);
							GEN_LHZUX(rt, tmp, DYNAREG_RDRAM);
						} else {
							GEN_LHZ(rt, i*2, tmp);
						}
					}
				}
				break;
			}
			case MEM_LB:
			{
				if(isConstant==1 && (((constant) & 0x7FFFFF) + (count) < 32767)) {
					for(i = 0; i < count; i++){
						unsigned int phys = (i) + (constant & 0x7FFFFF);
						int rt = mapRegisterNew(_rt + i);
						GEN_LBZ(rt, phys, DYNAREG_RDRAM);
						GEN_EXTSB(rt, rt);
					}
				}
				else {
					for(i = 0; i < count; i++){
						int rt = mapRegisterNew(_rt + i);
						if(i == 0){
							GEN_RLWINM(tmp, rd, 0, 8, 31);
							GEN_LBZUX(rt, tmp, DYNAREG_RDRAM);
						} else {
							GEN_LBZ(rt, i, tmp);
						}
						GEN_EXTSB(rt, rt);
					}
				}
				break;
			}
			case MEM_LBU:
			{
				if(isConstant==1 && (((constant) & 0x7FFFFF) + (count) < 32767)) {
					for(i = 0; i < count; i++){
						unsigned int phys = (i) + (constant & 0x7FFFFF);
						int rt = mapRegisterNew(_rt + i);
						GEN_LBZ(rt, phys, DYNAREG_RDRAM);
					}
				}
				else {
					for(i = 0; i < count; i++){
						int rt = mapRegisterNew(_rt + i);
						if(i == 0){
							GEN_RLWINM(tmp, rd, 0, 8, 31);
							GEN_LBZUX(rt, tmp, DYNAREG_RDRAM);
						} else {
							GEN_LBZ(rt, i, tmp);
						}
					}
				}
				break;
			}
			case MEM_LD:
			{
				if(isConstant==1 && (((constant) & 0x7FFFF8) + (count*8) < 32767)) {
					for(i = 0; i < count; i++){
						unsigned int phys = (i*8) + (constant & 0x7FFFF8);
						RegMapping rt = mapRegister64New(_rt + i);
						GEN_LWZ(rt.hi, phys, DYNAREG_RDRAM);
						GEN_LWZ(rt.lo, phys+4, DYNAREG_RDRAM);
					}
				}
				else {
					for(i = 0; i < count; i++){
						RegMapping rt = mapRegister64New(_rt + i);
						if(i == 0){
							GEN_RLWINM(tmp, rd, 0, 8, 28);
							GEN_LWZUX(rt.hi, tmp, DYNAREG_RDRAM);
						} else {
							GEN_LWZ(rt.hi, i*8, tmp);
						}
						GEN_LWZ(rt.lo, i*8+4, tmp);
					}
				}
				break;
			}
			case MEM_LWC1:
			{
				for(i = 0; i < count; i++){
					int rt = mapFPRNew(_rt + i*2, 0);
					if(i == 0){
						GEN_RLWINM(tmp, rd, 0, 8, 29);
						GEN_LFSUX(rt, tmp, DYNAREG_RDRAM);
					} else {
						GEN_LFS(rt, i*4, tmp);
					}
				}
				break;
			}
			case MEM_LDC1:
			{
				for(i = 0; i < count; i++){
					int rt = mapFPRNew(_rt + i*2, 1);
					if(i == 0){
						GEN_RLWINM(tmp, rd, 0, 8, 28);
						GEN_LFDUX(rt, tmp, DYNAREG_RDRAM);
					} else {
						GEN_LFD(rt, i*8, tmp);
					}
				}
				break;
			}
			case MEM_LL:
			{
				int rt = mapRegisterNew(_rt);
				GEN_RLWINM(tmp, rd, 0, 8, 29);
				GEN_LI(R0, 1);
				GEN_LWZUX(rt, tmp, DYNAREG_RDRAM);
				GEN_STW(R0, offsetof(R4300,llbit), DYNAREG_R4300);
				break;
			}
			case MEM_LWL:
			{
				int rt = mapRegister(_rt);
				int word = mapRegisterTemp();
				int mask = mapRegisterTemp();
				GEN_RLWINM(tmp, rd, 0, 8, 29);
				GEN_CLRLSLWI(R0, rd, 30, 3);
				GEN_LWZUX(word, tmp, DYNAREG_RDRAM);
				GEN_LI(mask, ~0);
				GEN_SLW(mask, mask, R0);
				GEN_ANDC(rt, rt, mask);
				GEN_SLW(word, word, R0);
				GEN_OR(rt, word, rt);
				mapRegisterNew(_rt);
				unmapRegisterTemp(word);
				unmapRegisterTemp(mask);
				break;
			}
			case MEM_LWR:
			{
				int rt = mapRegister(_rt);
				int word = mapRegisterTemp();
				int mask = mapRegisterTemp();
				GEN_NOT(R0, rd);
				GEN_RLWINM(tmp, rd, 0, 8, 29);
				GEN_CLRLSLWI(R0, R0, 30, 3);
				GEN_LWZUX(word, tmp, DYNAREG_RDRAM);
				GEN_LI(mask, ~0);
				GEN_SRW(mask, mask, R0);
				GEN_ANDC(rt, rt, mask);
				GEN_SRW(word, word, R0);
				GEN_OR(rt, word, rt);
				mapRegisterNew(_rt);				
				unmapRegisterTemp(word);
				unmapRegisterTemp(mask);
				break;
			}
			case MEM_LDL:
				break;
			case MEM_LDR:
				break;
			case MEM_SW:
			{
				if(isConstant==1 && (((constant) & 0x7FFFFC) + (count*4) < 32767)) {
					for(i = 0; i < count; i++){
						unsigned int phys = (i*4) + (constant & 0x7FFFFC);
						int rt = mapRegister(_rt + i);
						GEN_STW(rt, phys, DYNAREG_RDRAM);
					}
				}
				else {
					for(i = 0; i < count; i++){
						int rt = mapRegister(_rt + i);
						if(i == 0){
							GEN_RLWINM(tmp, rd, 0, 8, 29);
							GEN_STWUX(rt, tmp, DYNAREG_RDRAM);
						} else {
							GEN_STW(rt, i*4, tmp);
						}
					}
				}
				if(isUnsafe) check_memory_range(count*4);
				break;
			}
			case MEM_SH:
			{
				if(isConstant==1 && (((constant) & 0x7FFFFE) + (count*2) < 32767)) {
					for(i = 0; i < count; i++){
						unsigned int phys = (i*2) + (constant & 0x7FFFFE);
						int rt = mapRegister(_rt + i);
						GEN_STH(rt, phys, DYNAREG_RDRAM);
					}
				}
				else {
					for(i = 0; i < count; i++){
						int rt = mapRegister(_rt + i);
						if(i == 0){
							GEN_RLWINM(tmp, rd, 0, 8, 30);
							GEN_STHUX(rt, tmp, DYNAREG_RDRAM);
						} else {
							GEN_STH(rt, i*2, tmp);
						}
					}
				}
				if(isUnsafe) check_memory_range(count*2);
				break;
			}
			case MEM_SB:
			{
				if(isConstant==1 && (((constant) & 0x7FFFFF) + (count) < 32767)) {
					for(i = 0; i < count; i++){
						unsigned int phys = i + (constant & 0x7FFFFF);
						int rt = mapRegister(_rt + i);
						GEN_STB(rt, phys, DYNAREG_RDRAM);
					}
				}
				else {
					for(i = 0; i < count; i++){
						int rt = mapRegister(_rt + i);
						if(i == 0){
							GEN_RLWINM(tmp, rd, 0, 8, 31);
							GEN_STBUX(rt, tmp, DYNAREG_RDRAM);
						} else {
							GEN_STB(rt, i, tmp);
						}
					}
				}
				if(isUnsafe) check_memory_range(count*1);
				break;
			}
			case MEM_SD:
			{
				for(i = 0; i < count; i++){
					RegMapping rt = mapRegister64(_rt + i);
					if(i == 0){
						GEN_RLWINM(tmp, rd, 0, 8, 28);
						GEN_STWUX(rt.hi, tmp, DYNAREG_RDRAM);
					} else {
						GEN_STW(rt.hi, i*8, tmp);
					}
					GEN_STW(rt.lo, i*8+4, tmp);
				}
				if(isUnsafe) check_memory_range(count*8);
				break;
			}
			case MEM_SWC1:
			{
				for(i = 0; i < count; i++){
					int rt = mapFPR(_rt + i*2, 0);
					if(i == 0){
						GEN_RLWINM(tmp, rd, 0, 8, 29);
						GEN_STFSUX(rt, tmp, DYNAREG_RDRAM);
					} else {
						GEN_STFS(rt, i*4, tmp);
					}
				}
				if(isUnsafe) check_memory_range(count*4);
				break;
			}
			case MEM_SDC1:
			{
				for(i = 0; i < count; i++){
					int rt = mapFPR(_rt + i*2, 1);
					if(i == 0){
						GEN_RLWINM(tmp, rd, 0, 8, 28);
						GEN_STFDUX(rt, tmp, DYNAREG_RDRAM);
					} else {
						GEN_STFD(rt, i*8, tmp);
					}
				}
				if(isUnsafe) check_memory_range(count*8);
				break;
			}
			case MEM_SC:
			{
				int rt = mapRegister(_rt);
				GEN_LWZ(R0, offsetof(R4300,llbit), DYNAREG_R4300);
				GEN_CMPLI(CR1, R0, 0);
				GEN_BEQ(CR1, 3, 0, 0);	// to the mfcr, so that rt becomes 0
				GEN_RLWINM(tmp, rd, 0, 8, 29);
				GEN_STWUX(rt, tmp, DYNAREG_RDRAM);
				if(isUnsafe) check_memory_range(4);
				GEN_MFCR(tmp);
				GEN_RLWINM(mapRegisterNew(_rt), tmp, 31, 31, 31);
				GEN_STW(DYNAREG_ZERO, offsetof(R4300,llbit), DYNAREG_R4300);
				break;
			}
			case MEM_SWL:
			{
				int rt = mapRegister(_rt);
				int word = mapRegisterTemp();
				int mask = mapRegisterTemp();
				GEN_RLWINM(tmp, rd, 0, 8, 29);
				GEN_CLRLSLWI(R0, rd, 30, 3);
				GEN_LWZUX(word, tmp, DYNAREG_RDRAM);
				GEN_LI(mask, ~0);
				GEN_SRW(mask, mask, R0);
				GEN_ANDC(word, word, mask);
				GEN_SRW(R0, rt, R0);
				GEN_OR(R0, word, R0);
				GEN_STW(R0, 0, tmp);
				if(isUnsafe) check_memory_range(4);
				unmapRegisterTemp(word);
				unmapRegisterTemp(mask);
				break;
			}
			case MEM_SWR:
			{
				int rt = mapRegister(_rt);
				int word = mapRegisterTemp();
				int mask = mapRegisterTemp();
				GEN_NOT(R0, rd);
				GEN_RLWINM(tmp, rd, 0, 8, 29);
				GEN_CLRLSLWI(R0, R0, 30, 3);
				GEN_LWZUX(word, tmp, DYNAREG_RDRAM);
				GEN_LI(mask, ~0);
				GEN_SLW(mask, mask, R0);
				GEN_ANDC(word, word, mask);
				GEN_SLW(R0, rt, R0);
				GEN_OR(R0, word, R0);
				GEN_STW(R0, 0, tmp);
				if(isUnsafe) check_memory_range(4);
				unmapRegisterTemp(word);
				unmapRegisterTemp(mask);
				break;
			}
			case MEM_SDL:
				break;
			case MEM_SDR:
				break;
		}
	}

	int not_fastmem_id = 0;
	PowerPC_instr* preCall = 0;
	if(isPhysical && isVirtual){
#ifdef FASTMEM_HOT_NOFLUSH
		if(hotNoFlush) snapshotRegisters(&hot_out);
		else
#endif
			flushRegisters();
		// Skip over else
		not_fastmem_id = add_jump_special(1);
		GEN_B(not_fastmem_id, 0, 0);
		preCall = get_curr_dst();

		int ts_callSize = get_curr_dst() - ts_preCall;
		set_jump_special(to_slow_id, ts_callSize+1);

#ifdef FASTMEM_TLB_TIER
		if(tlbTier){
			// Look the page up in tlb_LUT_r. If it maps into rdram, rebuild rd as a KSEG0 address
			// and branch back into the fast path load above, which then joins as normal.
			// Otherwise fall through to dyna_mem. Only tmp, R0 and CR0 are clobbered, and rd only
			// on a hit, so the slow path still gets the original address.
			const int size = (type == MEM_LHU) ? 2 : (type == MEM_LBU) ? 1 : 4;
			const unsigned int lut = (unsigned int)tlb_r;
			if(count > 1){
				// The whole burst has to stay inside the page
				GEN_RLWINM(R0, rd, 0, 20, 31);
				GEN_CMPLI(CR0, R0, 0x1000 - count*size);
				GEN_BGT(CR0, 11, 0, 0);
			}
			GEN_RLWINM(tmp, rd, 12, 20, 29);			// the upper 10 bits * 4
			GEN_ADDIS(tmp, tmp, (lut + 0x8000) >> 16);
			GEN_LWZ(tmp, (short)(lut & 0xFFFF), tmp);	// tlb_r[page >> 10]
			GEN_RLWINM(R0, rd, 22, 20, 29);				// (page & 1023) * 4
			GEN_LWZX(tmp, tmp, R0);
			// 0x80000000 | paddr when mapped, 0 when not, so one check covers both
			GEN_XORIS(R0, tmp, 0x8000);
			GEN_ANDIS(R0, R0, 0xFFFF & ~(ram_mask >> 16));
			GEN_BNE(CR0, 3, 0, 0);
			GEN_RLWIMI(rd, tmp, 0, 0, 19);			// physical page, keep the page offset
			GEN_B(ts_preCall - get_curr_dst(), 0, 0);
		}
#endif
	}
#endif // FASTMEM

	if(isVirtual){
#if defined(FASTMEM_HOT_NOFLUSH) && defined(FASTMEM)
		if(hotNoFlush){
			// Write the snapshot
			emitFlushOf(&hot_split);
			// Without the flush, we need to put r3 back potentially
			GEN_OR(R3, rd, rd);
		} else
#endif
			invalidateRegisters();
		genSlowAccess(type, count, reverse, _rt);
#if defined(FASTMEM_HOT_NOFLUSH) && defined(FASTMEM)
		if(hotNoFlush){
			// No interrupt
			emitReloadOf(&hot_out);
		}
#endif
	}

#ifdef FASTMEM
	if(isPhysical && isVirtual){
		int callSize = get_curr_dst() - preCall;
		set_jump_special(not_fastmem_id, callSize+1);
	}
#endif
	unmapRegisterTemp(rd);
	unmapRegisterTemp(tmp);
}

static int mips_is_jump(MIPS_instr instr){
	int opcode = MIPS_GET_OPCODE(instr);
	int format = MIPS_GET_RS    (instr);
	int func   = MIPS_GET_FUNC  (instr);
	return (opcode == MIPS_OPCODE_J     ||
                opcode == MIPS_OPCODE_JAL   ||
                opcode == MIPS_OPCODE_BEQ   ||
                opcode == MIPS_OPCODE_BNE   ||
                opcode == MIPS_OPCODE_BLEZ  ||
                opcode == MIPS_OPCODE_BGTZ  ||
                opcode == MIPS_OPCODE_BEQL  ||
                opcode == MIPS_OPCODE_BNEL  ||
                opcode == MIPS_OPCODE_BLEZL ||
                opcode == MIPS_OPCODE_BGTZL ||
                opcode == MIPS_OPCODE_B     ||
                (opcode == MIPS_OPCODE_R    &&
                 (func  == MIPS_FUNC_JR     ||
                  func  == MIPS_FUNC_JALR)) ||
                (opcode == MIPS_OPCODE_COP1 &&
                 format == MIPS_FRMT_BC)    );
}
#endif

// -- Registers with more than 32 bits, see ag_wide_regs --
// After a load of 64 bits, or of 32 without the sign. If the register needs more than its lower
// half then, leave the function right behind the load and have everything translated again.
void genNarrowCheck(int type, int reg){
	const int dbl = type == MEM_LD;
	RegMapping m = { DYNAREG_ZERO, 0 };
	RegCacheState live;
	int rare;

	if(!reg || ag_wide_regs & WIDE_BIT(reg)) return;
	if(type == MEM_LDL || type == MEM_LDR){
		ag_wide_wanted |= WIDE_BIT(reg);
		return;
	}
	if(getRegisterMapping(reg) == MAPPING_NONE){
		// C code loaded it
		if(dbl){
			m = mapRegister64New(reg);
			GEN_LWZ(m.hi, (reg*8)+offsetof(R4300,gpr), DYNAREG_R4300);
		} else m.lo = mapRegisterNewUnsigned(reg);
		if(m.lo < FIRST_PIN) genLoadLow(m.lo, reg);
	} else if(dbl) m = mapRegister64(reg);
	else m.lo = mapRegister(reg);
	// The branch comes first. The register counts as wide, and is found out when it is stored.
	if(isDelaySlot) return;

	if(dbl){
		GEN_SRAWI(R0, m.lo, 31);
		GEN_CMP(CR0, R0, m.hi);
		rare = add_jump_far(0, 0);
		GEN_BNE(CR0, rare, 0, 0);
	} else {
		GEN_CMPI(CR0, m.lo, 0);
		rare = add_jump_far(0, 0);
		GEN_BLT(CR0, rare, 0, 0);
	}
	mapRegisterNew(reg);
	snapshotRegisters(&live);
	begin_rare(rare);
	emitFlushOf(&live);
	GEN_STW(m.hi, (reg*8)+offsetof(R4300,gpr), DYNAREG_R4300);
	genClockCarry(0);
	GEN_LIS(R3, extractUpper16(get_src_pc()+4));
	GEN_LI(R4, reg);
	GEN_ADDI(R3, R3, extractLower16(get_src_pc()+4));
	GEN_B(add_jump((unsigned long)(&ag_widen), 1, 1), 0, 0);
	end_rare();
}

// Before C code stores 64 bits of registers from memory
void genStoreUpper(int count, int reg){
	for(; count--; reg++){
		if(!reg || ag_wide_regs & WIDE_BIT(reg)) continue;
		genLoadLow(R0, reg);
		GEN_SRAWI(R0, R0, 31);
		GEN_STW(R0, (reg*8)+offsetof(R4300,gpr), DYNAREG_R4300);
	}
}

// ag_clock_interpret finds registers that need more, but cannot leave from a delay slot
void ag_want_interpreted(MIPS_instr mips){
	if(isDelaySlot && MIPS_GET_OPCODE(mips) == MIPS_OPCODE_R && (MIPS_GET_FUNC(mips) & 0x3C) == 0x1C)
		ag_wide_wanted |= WIDE_BIT(MIPS_REG_HI);
}
