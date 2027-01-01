/**
 * Wii64 - Register-Cache.c
 * Copyright (C) 2009, 2010 Mike Slegeir
 * 
 * Handle mappings from MIPS to PPC registers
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

#include <string.h>
#include "Register-Cache.h"
#include "PowerPC.h"
#include "Wrappers.h"
#include <string.h>

#if defined(__powerpc__) && defined(_BIG_ENDIAN) && !defined(AFTERGLOW_PORTABLE)
#define AG_REGISTER_POOL 1
_Static_assert(sizeof(RegState) == 32 && offsetof(RegState, map.lo) == 4 &&
               offsetof(RegState, dirty) == 12 && offsetof(RegState, lru) == 16 &&
               offsetof(RegState, constant) == 20 && sizeof(FPRState) == 16 &&
               offsetof(FPRState, dbl) == 4 && offsetof(FPRState, dirty) == 8 &&
               offsetof(FPRState, lru) == 12, "Broadway register pool layout");
extern void ag_clear_constants(RegState *);
extern void ag_reset_registers(RegState *, FPRState *, int);
struct AGGPRCache {
	RegState slots[34];
	int next;
	char available[32];
};
struct AGGPRCache ag_gpr_cache;
_Static_assert(offsetof(struct AGGPRCache, next) == 1088 &&
               offsetof(struct AGGPRCache, available) == 1092 &&
               offsetof(RegState, value) == 24 && offsetof(RegState, sign) == 8 &&
               MAPPING_NONE == 0 && MAPPING_32 == 1 && MAPPING_64 == 2,
               "Broadway GPR pool layout");
#endif

unsigned int ag_wide_regs, ag_wide_wanted;
// The same list as in pins.inc: a0, a1, v0, ra and sp
const unsigned char ag_pins[34] = { [4] = 20, [5] = 19, [2] = 21, [31] = 22, [29] = 26 };

// -- GPR mappings --
static char availableRegsDefault[32] = {
	0, /* r0 is mostly used for saving/restoring lr: used as a temp */
	0, /* sp: leave alone! */
	0, /* gp: leave alone! */
	1,1,1,1,1,1,1,1, /* Volatile argument registers */
	1,1, /* Volatile registers */
	/* Non-volatile registers: using might be too costly */
	0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0
	};
#ifdef AG_REGISTER_POOL
// Leave struct return conventions to the C compiler. The assembly uses the
// ordinary big-endian integer pair return for both 64-bit mapping modes.
extern unsigned long long ag_map64(int reg, int write);
static inline RegMapping pair(unsigned long long m){
	return (RegMapping){(int)(m >> 32), (int)m};
}
RegMapping mapRegister64(int gpr){ return pair(ag_map64(gpr, 0)); }
RegMapping mapRegister64New(int gpr){ return pair(ag_map64(gpr, 1)); }
RegMapping mapConstant64New(int gpr, int constant){
	RegMapping m = mapRegister64New(gpr);
	ag_gpr_cache.slots[gpr].constant = constant;
	return m;
}
void clearRegisterConstants(void){ ag_clear_constants(ag_gpr_cache.slots); }
#else
static RegState regMap[34];
static int nextLRUVal;
static char availableRegs[32];

char* getVolatileAvailableRegs() {
	return &availableRegs[3];
}

static inline int isNarrow(const RegState* r, int gpr){
	return r->map.lo >= 0 && r->dirty ? r->sign : !(ag_wide_regs & WIDE_BIT(gpr));
}

// The store for a dirty register
static void genStoreGPR(const RegState* r, int gpr){
	// Store the LSW
	if(r->map.lo < FIRST_PIN) GEN_STW(r->map.lo, (gpr*8+4)+offsetof(R4300,gpr), DYNAREG_R4300);

	if(!(ag_wide_regs & WIDE_BIT(gpr))){
		if(r->sign) return;
		ag_wide_wanted |= WIDE_BIT(gpr);
	}
	if(r->map.hi >= 0){
		// Simply store the mapped MSW
		GEN_STW(r->map.hi, (gpr*8)+offsetof(R4300,gpr), DYNAREG_R4300);
	} else if(r->sign){
		// Sign extend to 64-bits
		GEN_SRAWI(R0, r->map.lo, 31);
		// Store the MSW
		GEN_STW(R0, (gpr*8)+offsetof(R4300,gpr), DYNAREG_R4300);
	} else {
		GEN_STW(DYNAREG_ZERO, (gpr*8)+offsetof(R4300,gpr), DYNAREG_R4300);
	}
}
static void _flushRegister(int gpr){ genStoreGPR(&regMap[gpr], gpr); }
// Find an available HW reg or -1 for none
static int getAvailableHWReg(void){
	int i;
	// Iterate over the HW registers and find one that's available. Pinned ones never are.
	for(i=0; i<FIRST_PIN; ++i){
		if(availableRegs[i]){
			availableRegs[i] = 0;
			return i;
		}
	}
	return -1;
}

static RegMapping flushLRURegister(void){
	int i, lru_i = 0, lru_v = 0x7fffffff;
	for(i=1; i<34; ++i){
		// A pinned register can only give its upper half
		if(regMap[i].map.lo >= 0 && (regMap[i].map.lo < FIRST_PIN || regMap[i].map.hi >= 0) && regMap[i].lru < lru_v){
			lru_i = i; lru_v = regMap[i].lru;
		}
	}
	RegMapping map = regMap[lru_i].map;
	// Flush the register if its dirty
	if(regMap[lru_i].dirty) _flushRegister(lru_i);
	if(map.lo >= FIRST_PIN){
		regMap[lru_i].map.hi = -1;
		regMap[lru_i].dirty = 0;
		return (RegMapping){ -1, map.hi };
	}
	// Mark unmapped. A constant stays known, r4300.gpr now holds it.
	regMap[lru_i].map.hi = regMap[lru_i].map.lo = -1;
	return map;
}

int mapRegisterNew_Impl(int gpr, int sign){
	if(!gpr) return 0; // Discard any writes to r0
	regMap[gpr].lru = nextLRUVal++;
	regMap[gpr].sign = sign;
	regMap[gpr].dirty = 1; // Since we're writing to this reg, its dirty
	regMap[gpr].constant = 0; // This is a dynamic or unknowable value
	
	// If its already been mapped, just return that value
	if(regMap[gpr].map.lo >= 0){
		// If the hi value is mapped, free the mapping
		if(regMap[gpr].map.hi >= 0){
			availableRegs[regMap[gpr].map.hi] = 1;
			regMap[gpr].map.hi = -1;
		}
		return regMap[gpr].map.lo;
	}
	if(pinnedHost(gpr)) return regMap[gpr].map.lo = pinnedHost(gpr);
	
	// Try to find any already available register
	int available = getAvailableHWReg();
	if(available >= 0) return regMap[gpr].map.lo = available;
	// We didn't find an available register, so flush one
	RegMapping lru = flushLRURegister();
	if(lru.hi >= 0) availableRegs[lru.hi] = 1;
	
	return regMap[gpr].map.lo = lru.lo;
}

int mapRegisterNew(int reg){
	return mapRegisterNew_Impl(reg, 1);
}

int mapRegisterNewUnsigned(int reg){
	return mapRegisterNew_Impl(reg, 0);
}

RegMapping mapRegister64New(int gpr){
	if(!gpr) return (RegMapping){ 0, 0 };
	regMap[gpr].lru = nextLRUVal++;
	regMap[gpr].sign = 0;
	regMap[gpr].dirty = 1; // Since we're writing to this reg, its dirty
	regMap[gpr].constant = 0; // This is a dynamic or unknowable value
	if(regMap[gpr].map.lo < 0 && pinnedHost(gpr)) regMap[gpr].map.lo = pinnedHost(gpr);
	
	// If its already been mapped, just return that value
	if(regMap[gpr].map.lo >= 0){
		// If the hi value is not mapped, find a mapping
		if(regMap[gpr].map.hi < 0){
			// Try to find any already available register
			int available = getAvailableHWReg();
			if(available >= 0) regMap[gpr].map.hi = available;
			else {
				// We didn't find an available register, so flush one
				RegMapping lru = flushLRURegister();
				if(lru.hi >= 0) availableRegs[lru.hi] = 1;
				regMap[gpr].map.hi = lru.lo;
			}
		}
		// Return the mapping
		return regMap[gpr].map;
	}
	
	// Try to find any already available registers
	regMap[gpr].map.hi = getAvailableHWReg();
	regMap[gpr].map.lo = getAvailableHWReg();
	// If there weren't enough registers, we'll have to flush
	if(regMap[gpr].map.lo < 0){
		// We didn't find any available registers, so flush one
		RegMapping lru = flushLRURegister();
		if(lru.hi >= 0) availableRegs[lru.hi] = 1;
		regMap[gpr].map.lo = lru.lo;
	}
	if(regMap[gpr].map.hi < 0){
		// We didn't find an available register, so flush one
		RegMapping lru = flushLRURegister();
		if(lru.hi >= 0) availableRegs[lru.hi] = 1;
		regMap[gpr].map.hi = lru.lo;
	}
	// Return the mapping
	return regMap[gpr].map;
}

int mapRegister(int reg){
	if(!reg) return DYNAREG_ZERO; // Return r0 mapped to r31
	regMap[reg].lru = nextLRUVal++;
	// If its already been mapped, just return that value
	if(regMap[reg].map.lo >= 0){
		// Note: We don't want to free any 64-bit mapping that may exist
		//       because this may be a read-after-64-bit-write
		return regMap[reg].map.lo;
	}
	regMap[reg].dirty = 0; // If it hasn't previously been mapped, its clean
	if(pinnedHost(reg)) return regMap[reg].map.lo = pinnedHost(reg);
	// A constant that was flushed stays known, the load below reads that value
	// Iterate over the HW registers and find one that's available
	int available = getAvailableHWReg();
	if(available >= 0){
		GEN_LWZ(available, (reg*8+4)+offsetof(R4300,gpr), DYNAREG_R4300);
		return regMap[reg].map.lo = available;
	}
	// We didn't find an available register, so flush one
	RegMapping lru = flushLRURegister();
	if(lru.hi >= 0) availableRegs[lru.hi] = 1;
	// And load the registers value to the register we flushed
	GEN_LWZ(lru.lo, (reg*8+4)+offsetof(R4300,gpr), DYNAREG_R4300);
	return regMap[reg].map.lo = lru.lo;
}

RegMapping mapRegister64(int reg){
	if(!reg) return (RegMapping){ DYNAREG_ZERO, DYNAREG_ZERO };
	regMap[reg].lru = nextLRUVal++;
	if(regMap[reg].map.lo < 0 && pinnedHost(reg)){
		regMap[reg].map.lo = pinnedHost(reg);
		regMap[reg].dirty = 0;
	}
	// If its already been mapped, just return that value
	if(regMap[reg].map.lo >= 0){
		// If the hi value is not mapped, find a mapping
		if(regMap[reg].map.hi < 0){
			// Try to find any already available register
			int available = getAvailableHWReg();
			if(available >= 0){
				regMap[reg].map.hi = available;
			} else {
				// We didn't find an available register, so flush one
				RegMapping lru = flushLRURegister();
				if(lru.hi >= 0) availableRegs[lru.hi] = 1;
				regMap[reg].map.hi = lru.lo;
			}
			if(isNarrow(&regMap[reg], reg)){
				// Sign extend to 64-bits
				GEN_SRAWI(regMap[reg].map.hi, regMap[reg].map.lo, 31);
			} else if(!regMap[reg].dirty){
				GEN_LWZ(regMap[reg].map.hi, (reg*8)+offsetof(R4300,gpr), DYNAREG_R4300);
			} else {
				GEN_LI(regMap[reg].map.hi, 0);
			}
		}
		// Return the mapping
		return regMap[reg].map;
	}
	regMap[reg].dirty = 0; // If it hasn't previously been mapped, its clean
	// A constant that was flushed stays known, the loads below read that value

	// Try to find any already available registers
	regMap[reg].map.hi = getAvailableHWReg();
	regMap[reg].map.lo = getAvailableHWReg();
	// If there weren't enough registers, we'll have to flush
	if(regMap[reg].map.lo < 0){
		// We didn't find any available registers, so flush one
		RegMapping lru = flushLRURegister();
		if(lru.hi >= 0) availableRegs[lru.hi] = 1;
		regMap[reg].map.lo = lru.lo;
	}
	if(regMap[reg].map.hi < 0){
		// We didn't find an available register, so flush one
		RegMapping lru = flushLRURegister();
		if(lru.hi >= 0) availableRegs[lru.hi] = 1;
		regMap[reg].map.hi = lru.lo;
	}
	// Load the values into the registers
	if(isNarrow(&regMap[reg], reg)){
		GEN_LWZ(regMap[reg].map.lo, (reg*8+4)+offsetof(R4300,gpr), DYNAREG_R4300);
		GEN_SRAWI(regMap[reg].map.hi, regMap[reg].map.lo, 31);
	} else {
		GEN_LWZ(regMap[reg].map.hi, (reg*8)+offsetof(R4300,gpr), DYNAREG_R4300);
		GEN_LWZ(regMap[reg].map.lo, (reg*8+4)+offsetof(R4300,gpr), DYNAREG_R4300);
	}
	// Return the mapping
	return regMap[reg].map;
}

void invalidateRegister(int reg){
	if(regMap[reg].map.hi >= 0)
		availableRegs[ regMap[reg].map.hi ] = 1;
	if(regMap[reg].map.lo >= 0)
		availableRegs[ regMap[reg].map.lo ] = 1;
	regMap[reg].map.hi = regMap[reg].map.lo = -1;
	regMap[reg].constant = 0;
}

void flushRegister(int reg){
	if(regMap[reg].map.lo >= 0){
		if(regMap[reg].dirty) _flushRegister(reg);
		if(regMap[reg].map.hi >= 0)
			availableRegs[ regMap[reg].map.hi ] = 1;
		availableRegs[ regMap[reg].map.lo ] = 1;
	}
	regMap[reg].map.hi = regMap[reg].map.lo = -1;
	// A constant stays known: if it was dirty it was just written back, so r4300.gpr holds it.
	// clearRegisterConstants drops them where code can be entered from the trampoline.
}

// Forget every known constant. Called wherever code can be entered from the trampoline
// (see reset_code_addr), where nothing about the registers can be assumed.
void clearRegisterConstants(void){
	int i;
	for(i=0; i<34; ++i) regMap[i].constant = 0;
}

RegMappingType getRegisterMapping(int reg){
	if(regMap[reg].map.hi >= 0)
		return MAPPING_64;
	else if(regMap[reg].map.lo >= 0)
		return MAPPING_32;
	else
		return MAPPING_NONE;
}

int isRegisterNarrow(int reg){ return !reg || isNarrow(&regMap[reg], reg); }

int mapConstantNew(int gpr, int constant, int sign){
	int mapping = mapRegisterNew_Impl(gpr, sign); // Get the normal mapping
	regMap[gpr].constant = constant; // Set the constant field
	return mapping;
}

RegMapping mapConstant64New(int gpr, int constant){
	RegMapping mapping = mapRegister64New(gpr); // Get the normal mapping
	regMap[gpr].constant = constant; // Set the constant field
	return mapping;
}

int isRegisterConstant(int reg){
	// Always constant for r0
	return reg ? regMap[reg].constant & 1 : 1;
}

int getRegisterPointer(int reg){ return regMap[reg].constant >> 1; }
void setRegisterPointer(int reg, int which){ regMap[reg].constant = which << 1; }

long getRegisterConstant(int gpr){
	return getRegisterConstant64(gpr);
}

long long getRegisterConstant64(int gpr){
	// Always return 0 for r0 
	return gpr ? regMap[gpr].value : 0;
}

void setRegisterConstant(int gpr, long value){
	setRegisterConstant64(gpr, value);
}

void setRegisterConstant64(int gpr, long long value){
	regMap[gpr].value = value;
}

#endif

// -- FPR mappings --
#ifdef AG_REGISTER_POOL
struct AGFPRCache {
	FPRState slots[32];
	int next;
	char available[32];
};
struct AGFPRCache ag_fpr_cache;
_Static_assert(offsetof(struct AGFPRCache, next) == 512 &&
               offsetof(struct AGFPRCache, available) == 516, "Broadway FPR cache layout");
#else
static FPRState fprMap[32];
static int nextLRUValFPR;
#endif
static char availableFPRsDefault[32] = {
	0, /* Volatile: used as a temp */
	1,1,1,1,1,1,1,1, /* Volatile argument registers */
	1,1,1,1,1, /* Volatile registers */
	/* Non-volatile registers: using might be too costly */
	0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0
	};
#ifndef AG_REGISTER_POOL
static char availableFPRs[32];

// Actually perform the store for a dirty register mapping
// Where an FPR is, in code that works in either Status FR mode. The FPR data never moves (as in
// set_fpr_pointers), only which half of it a register name means:
//   even single i: fpr_data + 8i + 4 in both modes      even double i: fpr_data + 8i in both
//   odd single i:  fpr_data + 8i + 4, or 8i - 8 with FR clear (12 less)
// So even registers are a fixed offset from DYNAREG_R4300, and odd singles a fixed offset from
// DYNAREG_FPRODD, which holds &fpr_data or 12 less (fpr_odd_base).
int fprOffset(int fpr, int dbl, int* base){
	if(!(fpr & 1)){
		*base = DYNAREG_R4300;
		return offsetof(R4300, fpr_data) + fpr*8 + (dbl ? 0 : 4);
	}
	if(!dbl){
		*base = DYNAREG_FPRODD;
		return fpr*8 + 4;
	}
	return -1;
}

// reg = the address of an FPR
void genFprAddress(int reg, int fpr, int dbl){
	int base, offset = fprOffset(fpr, dbl, &base);
	if(offset >= 0){
		GEN_ADDI(reg, base, offset);
	} else {
		GEN_LWZ(reg, (fpr*4)+offsetof(R4300,fpr_double), DYNAREG_R4300);
	}
}

static void genFprLoad(int hwfpr, int fpr, int dbl){
	int base, offset = fprOffset(fpr, dbl, &base);
	if(offset < 0){
		GEN_LWZ(R0, (fpr*4)+offsetof(R4300,fpr_double), DYNAREG_R4300);
		GEN_LFDX(hwfpr, 0, R0);
	} else if(dbl){
		GEN_LFD(hwfpr, offset, base);
	} else {
		GEN_LFS(hwfpr, offset, base);
	}
}

static void genFprStore(int hwfpr, int fpr, int dbl){
	int base, offset = fprOffset(fpr, dbl, &base);
	if(offset < 0){
		GEN_LWZ(R0, (fpr*4)+offsetof(R4300,fpr_double), DYNAREG_R4300);
		GEN_STFDX(hwfpr, 0, R0);
	} else if(dbl){
		GEN_STFD(hwfpr, offset, base);
	} else {
		GEN_STFS(hwfpr, offset, base);
	}
}

static void _flushFPR(int reg){
	// Store the register to memory
	genFprStore(fprMap[reg].map, reg, fprMap[reg].dbl);
}
// Find an available HW reg or -1 for none
static int getAvailableFPR(void){
	int i;
	// Iterate over the HW registers and find one that's available
	for(i=0; i<32; ++i){
		if(availableFPRs[i]){
			availableFPRs[i] = 0;
			return i;
		}
	}
	return -1;
}

static int flushLRUFPR(void){
	int i, lru_i = 0, lru_v = 0x7fffffff;
	for(i=0; i<32; ++i){
		if(fprMap[i].map >= 0 && fprMap[i].lru < lru_v){
			lru_i = i; lru_v = fprMap[i].lru;
		}
	}
	int map = fprMap[lru_i].map;
	// Flush the register if its dirty
	if(fprMap[lru_i].dirty) _flushFPR(lru_i);
	// Mark unmapped
	fprMap[lru_i].map = -1;
	return map;
}


int mapFPRNew(int fpr, int dbl){
	fprMap[fpr].lru = nextLRUValFPR++;
	fprMap[fpr].dirty = 1; // Since we're writing to this reg, its dirty
	fprMap[fpr].dbl = dbl; // Set whether this is a double-precision
	
	// If its already been mapped, just return that value
	if(fprMap[fpr].map >= 0) return fprMap[fpr].map;
	
	// Try to find any already available register
	int available = getAvailableFPR();
	if(available >= 0) return fprMap[fpr].map = available;
	
	// We didn't find an available register, so flush one
	return fprMap[fpr].map = flushLRUFPR();
}

int mapFPR(int fpr, int dbl){

	if(fprMap[fpr].dbl ^ dbl)
		flushFPR(fpr);
	if(fprMap[fpr ^ 1].dbl ^ dbl)
		flushFPR(fpr ^ 1);

	fprMap[fpr].lru = nextLRUValFPR++;
	fprMap[fpr].dbl = dbl; // Set whether this is a double-precision
	
	// If its already been mapped, just return that value
	// FIXME: Do I need to worry about conversions between single and double?
	if(fprMap[fpr].map >= 0) return fprMap[fpr].map;
	
	fprMap[fpr].dirty = 0; // If it hasn't previously been mapped, its clean
	// Try to find any already available register
	fprMap[fpr].map = getAvailableFPR();
	// If didn't find an available register, flush one
	if(fprMap[fpr].map < 0) fprMap[fpr].map = flushLRUFPR();
	
	// Load the register from memory
	genFprLoad(fprMap[fpr].map, fpr, dbl);
	
	return fprMap[fpr].map;
}

void invalidateFPR(int fpr){
	if(fprMap[fpr].map >= 0)
		availableFPRs[ fprMap[fpr].map ] = 1;
	fprMap[fpr].map = -1;
	if(fprMap[fpr ^ 1].dbl ^ fprMap[fpr].dbl)
		flushFPR(fpr ^ 1);
}

void flushFPR(int fpr){
	if(fprMap[fpr].map >= 0){
		if(fprMap[fpr].dirty) _flushFPR(fpr);
		availableFPRs[ fprMap[fpr].map ] = 1;
	}
	fprMap[fpr].map = -1;
}


#endif

// Unmapping registers
void flushRegisters(void){
#ifdef AG_REGISTER_POOL
	ag_reset_registers(ag_gpr_cache.slots, ag_fpr_cache.slots, 1);
	memcpy(ag_gpr_cache.available, availableRegsDefault, 32);
	memcpy(ag_fpr_cache.available, availableFPRsDefault, 32);
	ag_gpr_cache.next = ag_fpr_cache.next = 0;
#else
	int i;
	// Flush GPRs
	for(i=1; i<34; ++i) flushRegister(i);
	memcpy(availableRegs, availableRegsDefault, 32);
	nextLRUVal = 0;
	// Flush FPRs
	for(i=0; i<32; ++i) flushFPR(i);
	memcpy(availableFPRs, availableFPRsDefault, 32);
	nextLRUValFPR = 0;
#endif
}

void invalidateRegisters(void){
#ifdef AG_REGISTER_POOL
	ag_reset_registers(ag_gpr_cache.slots, ag_fpr_cache.slots, 0);
	memcpy(ag_gpr_cache.available, availableRegsDefault, 32);
	memcpy(ag_fpr_cache.available, availableFPRsDefault, 32);
	ag_gpr_cache.next = ag_fpr_cache.next = 0;
#else
	int i;
	// Invalidate GPRs
	for(i=0; i<34; ++i) invalidateRegister(i);
	memcpy(availableRegs, availableRegsDefault, 32);
	nextLRUVal = 0;
	// Invalidate FPRs
	for(i=0; i<32; ++i) invalidateFPR(i);
	memcpy(availableFPRs, availableFPRsDefault, 32);
	nextLRUValFPR = 0;
#endif
}

#ifndef AG_REGISTER_POOL
int mapRegisterTemp(void){
	// Try to find an already available register
	int available = getAvailableHWReg();
	if(available >= 0) return available;
	// If there are none, flush the LRU and use it
	RegMapping lru = flushLRURegister();
	if(lru.hi >= 0) availableRegs[lru.hi] = 1;
	return lru.lo;
}

void unmapRegisterTemp(int reg){
	availableRegs[reg] = 1;
}

int mapFPRTemp(void){
	// Try to find an already available FPR
	int available = getAvailableFPR();
	// If didn't find an available register, flush one
	if(available >= 0) return available;
	// If there are none, flush the LRU and use it
	int lru = flushLRUFPR();
	return lru;
}

void unmapFPRTemp(int fpr){
	availableFPRs[fpr] = 1;
}

#endif

// Register-cache snapshots let a conditionally-taken helper call keep its hot path flushRegisters free
// like in dyna_mem stuff.

#ifdef AG_REGISTER_POOL
_Static_assert(offsetof(RegCacheState, availableRegs) == 1092 &&
               offsetof(RegCacheState, fprMap) == 1124 &&
               offsetof(RegCacheState, availableFPRs) == 1640 &&
               __alignof__(RegCacheState) >= 8 && __alignof__(RegState) >= 8,
               "Broadway snapshot layout");
_Static_assert(offsetof(R4300, gpr) == 8 && offsetof(R4300, fpr_data) == 424 &&
               offsetof(R4300, fpr_double) == 680 && DYNAREG_R4300 == 28 &&
               DYNAREG_FPRODD == 27 && DYNAREG_ZERO == 31 && R0 == 0,
               "Broadway register spill offsets");

extern void ag_save_reg_state(RegCacheState *, const RegState *, const FPRState *, const char *, const char *);
extern void ag_restore_reg_state(const RegCacheState *, RegState *, FPRState *, char *, char *);
void snapshotRegisters(RegCacheState* s){
	ag_save_reg_state(s, ag_gpr_cache.slots, ag_fpr_cache.slots, ag_gpr_cache.available, ag_fpr_cache.available);
	s->nextLRUVal = ag_gpr_cache.next;
	s->nextLRUValFPR = ag_fpr_cache.next;
}

void restoreRegisters(const RegCacheState* s){
	ag_restore_reg_state(s, ag_gpr_cache.slots, ag_fpr_cache.slots, ag_gpr_cache.available, ag_fpr_cache.available);
	ag_gpr_cache.next = s->nextLRUVal;
	ag_fpr_cache.next = s->nextLRUValFPR;
}
#else
void snapshotRegisters(RegCacheState* s){
	memcpy(s->regMap,        regMap,        sizeof(regMap));
	s->nextLRUVal    = nextLRUVal;
	memcpy(s->availableRegs, availableRegs, sizeof(availableRegs));
	memcpy(s->fprMap,        fprMap,        sizeof(fprMap));
	s->nextLRUValFPR = nextLRUValFPR;
	memcpy(s->availableFPRs, availableFPRs, sizeof(availableFPRs));
}

void restoreRegisters(const RegCacheState* s){
	memcpy(regMap,        s->regMap,        sizeof(regMap));
	nextLRUVal    = s->nextLRUVal;
	memcpy(availableRegs, s->availableRegs, sizeof(availableRegs));
	memcpy(fprMap,        s->fprMap,        sizeof(fprMap));
	nextLRUValFPR = s->nextLRUValFPR;
	memcpy(availableFPRs, s->availableFPRs, sizeof(availableFPRs));
}

void emitFlushOf(const RegCacheState* s){
	int i;
	// GPRs (basically _flushRegister)
	for(i=1; i<34; ++i){
		const RegState* r = &s->regMap[i];
		if(r->map.lo < 0 || !r->dirty) continue;
		genStoreGPR(r, i);
	}
	// FPRs (mirrors _flushFPR)
	for(i=0; i<32; ++i){
		const FPRState* f = &s->fprMap[i];
		if(f->map < 0 || !f->dirty) continue;
		genFprStore(f->map, i, f->dbl);
	}
}

void emitReloadOf(const RegCacheState* s){
	int i;
	// GPRs (mirrors the load half of mapRegister / mapRegister64)
	for(i=1; i<34; ++i){
		const RegState* r = &s->regMap[i];
		if(r->map.lo < 0) continue;
		// Load the LSW
		if(r->map.lo < FIRST_PIN) GEN_LWZ(r->map.lo, (i*8+4)+offsetof(R4300,gpr), DYNAREG_R4300);
		// Load the MSW only for a full 64-bit mapping; a 32-bit mapping's high
		// word is re-derived on demand when it is next mapped as 64-bit.
		if(r->map.hi >= 0 && isNarrow(r, i)){
			GEN_SRAWI(r->map.hi, r->map.lo, 31);
		} else if(r->map.hi >= 0){
			GEN_LWZ(r->map.hi, (i*8)+offsetof(R4300,gpr), DYNAREG_R4300);
		}
	}
	// FPRs (mirrors the load half of mapFPR)
	for(i=0; i<32; ++i){
		const FPRState* f = &s->fprMap[i];
		if(f->map < 0) continue;
		genFprLoad(f->map, i, f->dbl);
	}
}
#endif
