/**
 * Wii64 - Wrappers.h
 * Copyright (C) 2007, 2008, 2009, 2010 Mike Slegeir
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

#ifndef WRAPPERS_H
#define WRAPPERS_H

#include "Recompile.h"
#include "../r4300.h"

#define DYNAREG_R4300   28
#define DYNAREG_RDRAM   29
#define DYNAREG_FUNC    30
#define DYNAREG_ZERO    31
// Base for odd single FPRs, so they work in either Status FR mode (see fprOffset)
#define DYNAREG_FPRODD  27
// What DYNAREG_FPRODD holds: &r4300.fpr_data, or 12 less with FR clear. Kept by set_fpr_pointers.
extern unsigned int fpr_odd_base;
// Count - next_interrupt - ((pc & 0xfff) >> 2) * count_per_op, see guest_clock.S
#define DYNAREG_CLOCK   17
// Host pointers into RDRAM, see genHostAccess. C functions keep them.
#define DYNAREG_PTR     22	// pointer k is 22+k
#define DYNAREG_RAMSIZE 14
// r19 to r22 and r26 hold guest registers, see pins.inc
// What jumps between functions store as the LRU stamp of the destination
#define DYNAREG_LRU     15

#define DYNAOFF_LR     12

#define REG_LOCALRS    34


typedef enum { MEM_LW,   MEM_LH,   MEM_LB,   MEM_LD,
               MEM_LWU,  MEM_LHU,  MEM_LBU,
               MEM_LWC1, MEM_LDC1, MEM_LL,
               MEM_LWL,  MEM_LWR,  MEM_LDL,  MEM_LDR,
               MEM_SW,   MEM_SH,   MEM_SB,   MEM_SD,
               MEM_SWC1, MEM_SDC1, MEM_SC,
               MEM_SWL,  MEM_SWR,  MEM_SDL,  MEM_SDR } memType;

void dynarec(unsigned int address);
unsigned int decodeNInterpret(MIPS_instr, unsigned int, int);
unsigned int dyna_cop0_status(unsigned int, unsigned int, unsigned int, int);
#ifdef COMPARE_CORE
int dyna_update_count(unsigned int pc, int isDelaySlot);
#else
int dyna_update_count(unsigned int pc);
#endif
unsigned int dyna_check_cop1_unusable(unsigned int pc, int isDelaySlot);
void invalidate_func(unsigned int addr);
void invalidate_func_range(unsigned int addr, unsigned int bytes);
// For emitted code only, see store_watch.S and guest_clock.S
void ag_store_watch(void);
void ag_clock_mem(void);
void ag_clock_interpret(void);
void ag_clock_status(void);
void ag_clock_cop1(void);
void ag_clock_eret(void);
void ag_return(void);
unsigned int dyna_mem(unsigned int addr, unsigned int value, int count,
                      memType type, unsigned int pc, int isDelaySlot,
                      int reverse);

// A register needs more than 32 bits, see ag_wide_regs. Returns pc.
unsigned int ag_widen(unsigned int pc, int reg);

//cop0 macros
#define Index r4300.reg_cop0[0]
#define Random r4300.reg_cop0[1]
#define EntryLo0 r4300.reg_cop0[2]
#define EntryLo1 r4300.reg_cop0[3]
#define Context r4300.reg_cop0[4]
#define PageMask r4300.reg_cop0[5]
#define Wired r4300.reg_cop0[6]
#define BadVAddr r4300.reg_cop0[8]
#define Count r4300.reg_cop0[9]
#define EntryHi r4300.reg_cop0[10]
#define Compare r4300.reg_cop0[11]
#define Status r4300.reg_cop0[12]
#define Cause r4300.reg_cop0[13]
#define EPC r4300.reg_cop0[14]
#define PRevID r4300.reg_cop0[15]
#define Config r4300.reg_cop0[16]
#define LLAddr r4300.reg_cop0[17]
#define WatchLo r4300.reg_cop0[18]
#define WatchHi r4300.reg_cop0[19]
#define XContext r4300.reg_cop0[20]
#define PErr r4300.reg_cop0[26]
#define CacheErr r4300.reg_cop0[27]
#define TagLo r4300.reg_cop0[28]
#define TagHi r4300.reg_cop0[29]
#define ErrorEPC r4300.reg_cop0[30]

// Where the last ERET went, for entries that are only valid then. See add_resume_point().
extern unsigned int ag_resume_pc;
extern unsigned int ag_unpinned;        // See ag_pins_out in guest_clock.S

// See ag_wide_regs in Register-Cache.h. The first two are in guest_clock.S.
void ag_upper_halves(void);             // Write the ones that are out of date
unsigned int ag_find_wide(void);        // Registers that need more than 32 bits and have no bit yet
void ag_widen_regs(unsigned int regs);  // Give them their bits
void ag_registers_in(void);             // Before translated code runs
int  ag_widen_wanted(void);             // Whether a function has to be translated again

#endif

