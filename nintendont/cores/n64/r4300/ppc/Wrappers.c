/**
 * Wii64 - Wrappers.c
 * Copyright (C) 2008, 2009, 2010 Mike Slegeir
 * 
 * Interface between emulator code and recompiled code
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
 * See the GNU General Public Licence for more details.
 *
**/

#include <stdlib.h>
#include "../../gui/DEBUG.h"
#include "../Invalid_Code.h"
#include "../../gc_memory/memory.h"
#include "../../main/ROM-Cache.h"
#include "../interupt.h"
#include "../exception.h"
#include "../r4300.h"
#include "../Recomp-Cache.h"
#include "Recompile.h"
#include "Wrappers.h"
#include "Register-Cache.h"

extern unsigned long instructionCount;
extern void (*interp_ops[64])(void);
extern unsigned long update_invalid_addr(unsigned long addr);
unsigned int dyna_check_cop1_unusable(unsigned int, int);
unsigned int dyna_mem(unsigned int, unsigned int, int, memType, unsigned int, int, int);

#if defined(__powerpc__) && !defined(AFTERGLOW_PORTABLE) && !defined(PROFILE) && !defined(COMPARE_CORE)
_Static_assert(sizeof(PowerPC_block) == 12 &&
               __builtin_offsetof(PowerPC_block, mips_code) == 0 &&
               __builtin_offsetof(PowerPC_block, start_address) == 4 &&
               __builtin_offsetof(PowerPC_func, code_addr) == 28 &&
               __builtin_offsetof(PowerPC_func, lru) == 12 &&
               __builtin_offsetof(R4300, nextLRU) == 2768 &&
               DYNAREG_FPRODD == 27 && DYNAREG_R4300 == 28 &&
               DYNAREG_RDRAM == 29 && DYNAREG_FUNC == 30 &&
               DYNAREG_ZERO == 31 && DYNAOFF_LR == 12,
               "Broadway dispatcher ABI");
#else
static PowerPC_instr* link_branch = NULL;
static PowerPC_func* last_func;

/* Recompiled code stack frame:
 *  $sp+12  |
 *  $sp+8   | old cr
 *  $sp+4   | old lr
 *  $sp	    | old sp
 */

inline u32 dyna_run(PowerPC_func* func, PowerPC_instr *code){
	
	PowerPC_instr* return_addr;

	register void* r3  __asm__("r3");
	register void* r28 __asm__("r28") = &r4300;
	register void* r29 __asm__("r29") = rdram;
	register void* r30 __asm__("r30") = func;
	register void* r31 __asm__("r31") = NULL;
	register unsigned int r27 __asm__("r27") = fpr_odd_base;
	// What the clock register holds, see guest_clock.S
	register unsigned int clock __asm__("r17") = Count - r4300.next_interrupt - ((r4300.last_pc & 0xfff) >> 2) * count_per_op;

	end_section(TRAMP_SECTION);
	ag_unpinned = ag_wide_regs;

	__asm__ volatile(
        "mtctr  %6        \n"
        "lis    14, ram_size@ha \n"
        "lwz    14, ram_size@l(14) \n"
        "lwz    15, 2768(28) \n"
        "lwz    0, 344(28) \n"	// Status, see guest_clock.S
        "rlwinm 0, 0, 0, 2, 2 \n"
        "cmpwi  7, 0, 0   \n"
        "lwz    19, 52(28) \n"	// The registers in pins.inc
        "lwz    20, 44(28) \n"
        "lwz    21, 28(28) \n"
        "lwz    22, 260(28) \n"
        "lwz    26, 244(28) \n"
        "bl     1f        \n"
        "mflr   %3        \n"
        "bl     ag_pins_out \n"
        "lwz    %2, 12(1) \n"
        "addi   1, 1, 8   \n"
        "b      2f        \n"
        "1:               \n"
		"stwu   1, -8(1)  \n"
        "mflr   0         \n"
        "stw    0, 12(1)  \n"
		"bctr             \n"
        "2:               \n"
        : "=r" (r3), "=r" (r30), "=r" (return_addr), "=r" (link_branch), "+r" (r27), "+r" (clock)
		: "r" (code), "r" (r28), "r" (r29), "r" (r30), "r" (r31)
        : "r0", "r2", "r4", "r5", "r6", "r7", "r8", "r9", "r10", "r11", "r12", "r14", "r15", "r19", "r20", "r21", "r22", "r26", "r23", "r24", "r25",
		  "fr0", "fr1", "fr2", "fr3", "fr4", "fr5", "fr6", "fr7", "fr8", "fr9", "fr10", "fr11", "fr12", "fr13",
          "lr", "ctr", "cr0", "cr1", "cr2", "cr3", "cr4", "cr5", "cr6", "cr7", "ca");

	last_func = r30;
	link_branch = link_branch == return_addr ? NULL : link_branch - 1;

	// Unless C code changed the PC and left Count right, bring it up to date for the new PC
	if(!r4300.noCheckInterrupt){
		r4300.last_pc = (u32)r3;
		Count = clock + r4300.next_interrupt + ((r4300.last_pc & 0xfff) >> 2) * count_per_op;
	}

	return (u32)r3;
}

void dynarec(unsigned int address){
	ag_registers_in();
	link_branch = NULL;	/* it was somewhere else a moment ago */
	while(!r4300.stop){
		//print_gecko("PC: %08X cop0[9]: %08X\r\n",address,r4300.reg_cop0[9]);
#ifdef PROFILE
		refresh_stat();
		
		start_section(TRAMP_SECTION);
#endif
		unsigned long paddr = update_invalid_addr(address);
		/*
		sprintf(txtbuffer, "trampolining to 0x%08x\n", address);
		DEBUG_print(txtbuffer, DBG_USBGECKO);
		*/
		if(!paddr){ 
			link_branch = NULL;
			address = r4300.pc;
			paddr = update_invalid_addr(address);
		}
		
		if(!block_at(address>>12)){
			block_set(address>>12, calloc(1, sizeof(PowerPC_block)));
			if(!block_at(address>>12)) {
				release(1);
				block_set(address>>12, calloc(1, sizeof(PowerPC_block)));
			}
			block_at(address>>12)->start_address = address & ~0xFFF;
			init_block(block_at(address>>12));
		} else if(invalid_code_get(address>>12)){
			invalidate_block(block_at(address>>12), 0);
		}

		PowerPC_func* func = find_func(&block_at(address>>12)->funcs, address);

		PowerPC_instr* code = func ? func->code_addr[(address-func->start_addr)>>2] : NULL;
		// Some entries are only for going on after an interrupt
		if((unsigned int)code & 1){
			if(ag_resume_pc == address){
				ag_resume_pc = 0;
				code = (PowerPC_instr*)((unsigned int)code & ~1);
			} else code = NULL;
		}

		if(!code){
			block_at(address>>12)->mips_code = (MIPS_instr*)fast_mem_access(paddr & ~0xFFF);
#ifdef PROFILE
			start_section(COMPILER_SECTION);
#endif
			//print_gecko("Recompile %08X\r\n",address);
			func = recompile_block(block_at(address>>12), address);
			code = func->code_addr[(address-func->start_addr)>>2];
#ifdef PROFILE
			end_section(COMPILER_SECTION);
#endif
		} else {
#ifdef USE_RECOMP_CACHE
			RecompCache_Update(func);
#endif
		}

		// Create a link if possible
		if(link_branch && !func_was_freed(last_func))
			RecompCache_Link(last_func, link_branch, func, code);
		clear_freed_funcs();

		r4300.pc = address = dyna_run(func, code);
		
		if(!r4300.noCheckInterrupt){
			// Check for interrupts
			if(cp0_cycle_count >= 0){
				link_branch = NULL;
				ag_resume_pc = address;
				gen_interupt();
				address = r4300.pc;
			}
		}
		r4300.noCheckInterrupt = 0;
	}
	r4300.pc = address;
	ag_upper_halves();
}
#endif

// Everything has to be translated again. The dispatcher does that page by page, and the code
// that is running now returns to it before anything else.
void ag_widen_regs(unsigned int regs){
	ag_wide_regs |= regs;
	memset(invalid_code, 1, 0x100000);
#if !defined(AFTERGLOW_PORTABLE) && !defined(PROFILE) && !defined(COMPARE_CORE)
	ag_forget_entries();
#endif
}

unsigned int ag_widen(unsigned int pc, int reg){
	ag_widen_regs(WIDE_BIT(reg));
	return pc;
}

void ag_registers_in(void){
	const unsigned int regs = ag_find_wide();
	if(regs) ag_widen_regs(regs);
}

int ag_widen_wanted(void){
	const unsigned int regs = ag_wide_wanted & ~ag_wide_regs;
	ag_wide_wanted = 0;
	if(!regs) return 0;
	// The bits say that the upper halves in memory are right
	ag_upper_halves();
	ag_widen_regs(regs);
	return 1;
}

#if defined(__powerpc__) && !defined(AFTERGLOW_PORTABLE) && !defined(PROFILE) && !defined(COMPARE_CORE)
_Static_assert(__builtin_offsetof(R4300, pc) == 0 &&
               __builtin_offsetof(R4300, last_pc) == 4 &&
               __builtin_offsetof(R4300, reg_cop0) == 296 &&
               __builtin_offsetof(R4300, next_interrupt) == 944 &&
               __builtin_offsetof(R4300, delay_slot) == 952 &&
               __builtin_offsetof(R4300, noCheckInterrupt) == 2772 &&
               __builtin_offsetof(PowerPC_block, funcs) == 8 &&
               INTR_UNSAFE_R4300 == 1, "Broadway dynarec state layout");
#else
unsigned int dyna_cop0_status(unsigned int pc, unsigned int oldStatus,
                              unsigned int newStatus, int isDelaySlot) {
	r4300.pc = pc;
	r4300.delay_slot = isDelaySlot;

	newStatus &= ~0x080000;
	if ((newStatus & 0x04000000) != (oldStatus & 0x04000000)) {
	  set_fpr_pointers(newStatus);
	}
	Status = newStatus;
	r4300.pc+=4;
	update_count();
	check_interupt();
	interrupt_unsafe_state |= INTR_UNSAFE_R4300;
	if (cp0_cycle_count >= 0)  {
		gen_interupt();
	}
	interrupt_unsafe_state &= ~INTR_UNSAFE_R4300;
	r4300.delay_slot = 0;

	if(r4300.pc != pc + 4) r4300.noCheckInterrupt = 1;

	return r4300.pc != pc + 4 ? r4300.pc : 0;
}

unsigned int decodeNInterpret(MIPS_instr mips, unsigned int pc,
                              int isDelaySlot){
	r4300.delay_slot = isDelaySlot; // Make sure we set r4300.delay_slot properly
	r4300.pc = pc;
#ifdef PROFILE
	start_section(INTERP_SECTION);
#endif
	prefetch_opcode(mips);
	interp_ops[MIPS_GET_OPCODE(mips)]();
#ifdef PROFILE
	end_section(INTERP_SECTION);
#endif
	r4300.delay_slot = 0;

	if(r4300.pc != pc + 4) r4300.noCheckInterrupt = 1;

	return r4300.pc != pc + 4 ? r4300.pc : 0;
}

#ifdef COMPARE_CORE
int dyna_update_count(unsigned int pc, int isDelaySlot){
#else
int dyna_update_count(unsigned int pc){
#endif
	Count += ((pc - r4300.last_pc) >> 2) * count_per_op;
	r4300.last_pc = pc;

#ifdef COMPARE_CORE
	if(isDelaySlot){
		r4300.pc = pc;
		compare_core();
	}
#endif

	return cp0_cycle_count;
}

unsigned int dyna_check_cop1_unusable(unsigned int pc, int isDelaySlot){
	// Set state so it can be recovered after exception
	r4300.delay_slot = isDelaySlot;
	r4300.pc = pc;
	// Take a FP unavailable exception
	Cause = (11 << 2) | 0x10000000;
	exception_general();
	// Reset state
	r4300.delay_slot = 0;
	r4300.noCheckInterrupt = 1;
	// Return the address to trampoline to
	return r4300.pc;
}

void invalidate_func(unsigned int addr){
	if(!invalid_code_get(addr>>12)){
		PowerPC_func* func = find_func(&block_at(addr>>12)->funcs, addr);
		if(func)
			RecompCache_Free(func->start_addr);
	}
}

void invalidate_func_range(unsigned int addr, unsigned int bytes){
	unsigned int i;
	for(i = 0; i < bytes; i += 4) invalidate_func(addr + i);
}

#endif

#if defined(__powerpc__) && !defined(AFTERGLOW_PORTABLE) && !defined(PROFILE) && !defined(COMPARE_CORE)
_Static_assert(__builtin_offsetof(R4300, gpr) == 8 &&
               __builtin_offsetof(R4300, fpr_double) == 680 &&
               __builtin_offsetof(R4300, fpr_single) == 808 &&
               __builtin_offsetof(R4300, stop) == 960 &&
               __builtin_offsetof(R4300, llbit) == 964, "Broadway memory state layout");
_Static_assert(MEM_LW == 0 && MEM_LH == 1 && MEM_LB == 2 &&
               MEM_LD == 3 && MEM_LWU == 4 && MEM_LHU == 5 &&
               MEM_LBU == 6 && MEM_LWC1 == 7 && MEM_LDC1 == 8 &&
               MEM_LL == 9 && MEM_LWL == 10 && MEM_LWR == 11 &&
               MEM_LDL == 12 && MEM_LDR == 13 && MEM_SW == 14 &&
               MEM_SH == 15 && MEM_SB == 16 && MEM_SD == 17 &&
               MEM_SWC1 == 18 && MEM_SDC1 == 19 && MEM_SC == 20 &&
               MEM_SWL == 21 && MEM_SWR == 22 && MEM_SDL == 23 &&
               MEM_SDR == 24 && MEM_READ_WORD == 0 && MEM_READ_BYTE == 1 &&
               MEM_READ_HALF == 2 && MEM_READ_LONG == 3 && MEM_WRITE_WORD == 4 &&
               MEM_WRITE_BYTE == 5 && MEM_WRITE_HALF == 6 && MEM_WRITE_LONG == 7,
               "Broadway memory dispatch table");
#else
unsigned int dyna_mem(unsigned int addr, unsigned int value, int count,
                      memType type, unsigned int pc, int isDelaySlot,
                      int reverse){
	int i;
	const int istart = reverse ? count - 1 : 0;
	const int iend   = reverse ? -1        : count;
	const int istep  = reverse ? -1        : 1;

	//start_section(DYNAMEM_SECTION);
	r4300.pc = pc;
	r4300.delay_slot = isDelaySlot;
	
	uint32_t phys = addr & 0x1FFFFFFF;
	int needsCheck = 1;
	if (type >= MEM_SW && phys >= 0x03F00000 && phys <= 0x04900000) {
		needsCheck = 0;
	}

	switch(type){
		case MEM_LW:
			for(i = istart; i != iend; i += istep){
				address = addr + i*4;
				read_word_in_memory();
				if(!address) break;
				r4300.gpr[value + i] = (signed long)word;
			}
			break;
		case MEM_LWU:
			for(i = istart; i != iend; i += istep){
				address = addr + i*4;
				read_word_in_memory();
				if(!address) break;
				r4300.gpr[value + i] = word;
			}
			break;
		case MEM_LH:
			for(i = istart; i != iend; i += istep){
				address = addr + i*2;
				read_hword_in_memory();
				if(!address) break;
				r4300.gpr[value + i] = (signed short)hword;
			}
			break;
		case MEM_LHU:
			for(i = istart; i != iend; i += istep){
				address = addr + i*2;
				read_hword_in_memory();
				if(!address) break;
				r4300.gpr[value + i] = hword;
			}
			break;
		case MEM_LB:
			for(i = istart; i != iend; i += istep){
				address = addr + i;
				read_byte_in_memory();
				if(!address) break;
				r4300.gpr[value + i] = (signed char)byte;
			}
			break;
		case MEM_LBU:
			for(i = istart; i != iend; i += istep){
				address = addr + i;
				read_byte_in_memory();
				if(!address) break;
				r4300.gpr[value + i] = byte;
			}
			break;
		case MEM_LD:
			for(i = istart; i != iend; i += istep){
				address = addr + i*8;
				read_dword_in_memory();
				if(!address) break;
				r4300.gpr[value + i] = dword;
			}
			break;
		case MEM_LWC1:
			for(i = istart; i != iend; i += istep){
				address = addr + i*4;
				read_word_in_memory();
				if(!address) break;
				*((long*)r4300.fpr_single[value + i*2]) = word;
			}
			break;
		case MEM_LDC1:
			for(i = istart; i != iend; i += istep){
				address = addr + i*8;
				read_dword_in_memory();
				if(!address) break;
				*((long long*)r4300.fpr_double[value + i*2]) = dword;
			}
			break;
		case MEM_LL:
			address = addr;
			read_word_in_memory();
			if(!address) break;
			r4300.gpr[value] = (signed long)word;
			r4300.llbit = 1;
			break;
		case MEM_LWL:
			address = addr & ~3;
			read_word_in_memory();
			if(!address) break;
			if((addr & 3) == 0){
				r4300.gpr[value] = (signed long)word;
			} else {
				u32 shift = (addr & 3) * 8;
				u32 mask = 0xFFFFFFFF << shift;
				r4300.gpr[value] = (r4300.gpr[value] & ~mask) | ((word << shift) & mask);
			}
			break;
		case MEM_LWR:
			address = addr & ~3;
			read_word_in_memory();
			if(!address) break;
			if((~addr & 3) == 0){
				r4300.gpr[value] = (signed long)word;
			} else {
				u32 shift = (~addr & 3) * 8;
				u32 mask = 0xFFFFFFFF >> shift;
				r4300.gpr[value] = (r4300.gpr[value] & ~mask) | ((word >> shift) & mask);
			}
			break;
		case MEM_LDL:
			address = addr & ~7;
			read_dword_in_memory();
			if(!address) break;
			if((addr & 7) == 0){
				r4300.gpr[value] = dword;
			} else {
				u32 shift = (addr & 7) * 8;
				u64 mask = 0xFFFFFFFFFFFFFFFFLL << shift;
				r4300.gpr[value] = (r4300.gpr[value] & ~mask) | ((dword << shift) & mask);
			}
			break;
		case MEM_LDR:
			address = addr & ~7;
			read_dword_in_memory();
			if(!address) break;
			if((~addr & 7) == 0){
				r4300.gpr[value] = dword;
			} else {
				u32 shift = (~addr & 7) * 8;
				u64 mask = 0xFFFFFFFFFFFFFFFFLL >> shift;
				r4300.gpr[value] = (r4300.gpr[value] & ~mask) | ((dword >> shift) & mask);
			}
			break;
		case MEM_SW:
			for(i = istart; i != iend; i += istep){
				address = addr + i*4;
				word = r4300.gpr[value + i];
				write_word_in_memory();
			}
			if(needsCheck) invalidate_func_range(addr, count*4);
			break;
		case MEM_SH:
			for(i = istart; i != iend; i += istep){
				address = addr + i*2;
				hword = r4300.gpr[value + i];
				write_hword_in_memory();
			}
			if(needsCheck) invalidate_func_range(addr, count*2);
			break;
		case MEM_SB:
			for(i = istart; i != iend; i += istep){
				address = addr + i;
				byte = r4300.gpr[value + i];
				write_byte_in_memory();
			}
			if(needsCheck) invalidate_func_range(addr, count*1);
			break;
		case MEM_SD:
			for(i = istart; i != iend; i += istep){
				address = addr + i*8;
				dword = r4300.gpr[value + i];
				write_dword_in_memory();
			}
			if(needsCheck) invalidate_func_range(addr, count*8);
			break;
		case MEM_SWC1:
			for(i = istart; i != iend; i += istep){
				address = addr + i*4;
				word = *((long*)r4300.fpr_single[value + i*2]);
				write_word_in_memory();
			}
			if(needsCheck) invalidate_func_range(addr, count*4);
			break;
		case MEM_SDC1:
			for(i = istart; i != iend; i += istep){
				address = addr + i*8;
				dword = *((long long*)r4300.fpr_double[value + i*2]);
				write_dword_in_memory();
			}
			if(needsCheck) invalidate_func_range(addr, count*8);
			break;
		case MEM_SC:
			if(r4300.llbit){
				address = addr;
				word = r4300.gpr[value];
				write_word_in_memory();
				invalidate_func(addr);
			}
			r4300.gpr[value] = !!r4300.llbit;
			r4300.llbit = 0;
			break;
		case MEM_SWL:
			address = addr & ~3;
			read_word_in_memory();
			if((addr & 3) == 0){
				word = r4300.gpr[value];
			} else {
				u32 shift = (addr & 3) * 8;
				u32 mask = 0xFFFFFFFF >> shift;
				word = (word & ~mask) | ((r4300.gpr[value] >> shift) & mask);
			}
			write_word_in_memory();
			if(needsCheck) invalidate_func(addr);
			break;
		case MEM_SWR:
			address = addr & ~3;
			read_word_in_memory();
			if((~addr & 3) == 0){
				word = r4300.gpr[value];
			} else {
				u32 shift = (~addr & 3) * 8;
				u32 mask = 0xFFFFFFFF << shift;
				word = (word & ~mask) | ((r4300.gpr[value] << shift) & mask);
			}
			write_word_in_memory();
			if(needsCheck) invalidate_func(addr);
			break;
		case MEM_SDL:
			address = addr & ~7;
			read_dword_in_memory();
			if((addr & 7) == 0){
				dword = r4300.gpr[value];
			} else {
				u32 shift = (addr & 7) * 8;
				u64 mask = 0xFFFFFFFFFFFFFFFFLL >> shift;
				dword = (dword & ~mask) | ((r4300.gpr[value] >> shift) & mask);
			}
			write_dword_in_memory();
			if(needsCheck) invalidate_func(addr);
			break;
		case MEM_SDR:
			address = addr & ~7;
			read_dword_in_memory();
			if((~addr & 7) == 0){
				dword = r4300.gpr[value];
			} else {
				u32 shift = (~addr & 7) * 8;
				u64 mask = 0xFFFFFFFFFFFFFFFFLL << shift;
				dword = (dword & ~mask) | ((r4300.gpr[value] << shift) & mask);
			}
			write_dword_in_memory();
			if(needsCheck) invalidate_func(addr);
			break;
		default:
			r4300.stop = 1;
			break;
	}
	r4300.delay_slot = 0;

	if(r4300.pc != pc) r4300.noCheckInterrupt = 1;
	//end_section(DYNAMEM_SECTION);
	return r4300.pc != pc ? r4300.pc : 0;
}
#endif
