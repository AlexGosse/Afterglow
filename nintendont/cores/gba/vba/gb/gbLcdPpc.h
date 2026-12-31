// SPDX-License-Identifier: GPL-2.0-or-later
// Included after gbServiceInterruptPpc. Keep I/O and memory callbacks in
// the caller's translation unit so they can observe every intermediate state.
#pragma once

// The fetch penalty extends transfer and shortens HBlank by exactly the
// same amount. Both the bus and the delayed display use this calculation.
template<bool Transfer>
static inline void gbPixelPhasePpc(int &ticks, int &mode)
{
	const int length = Transfer ? GBLCD_MODE_3_CLOCK_TICKS : GBLCD_MODE_0_CLOCK_TICKS;
	const unsigned penalty = gbSpritesTicks[299];
	if (Transfer)
		__asm__("add %0,%0,%1\n\tadd %0,%0,%2"
		        : "+&r"(ticks) : "r"(length), "r"(penalty));
	else
		__asm__("add %0,%0,%1\n\tsubf %0,%2,%0"
		        : "+&r"(ticks) : "r"(length), "r"(penalty));
	mode = Transfer ? 3 : 0;
}

// The mode sources share STAT's interrupt line with LY=LYC. A rising
// source may request an interrupt only if no blocking source is active.
// On color hardware coincidence does not block the VBlank edge.
template<int From, int To>
static void __attribute__((noinline)) gbLcdEdgePpc(int length)
{
	const unsigned old = gbInt48Signal;
	unsigned next;
	// Copy the target-mode enable bit from STAT[5:3] into the
	// single matching signal lane, preserving coincidence.
	__asm__("rlwinm %0,%1,0,0,28\n\t"
	        "rlwimi %0,%2,29,%3,%3"
	        : "=&r"(next)
	        : "r"(old), "r"(u32(register_STAT)), "i"(31 - To));
	gbInt48Signal = next;
	if (To == 1 && (gbHardware & 5))
		register_IF |= 1;
	if (next & (1u << To)) {
		const unsigned blocking = To == 0 ? 8u :
			To == 1 ? ((gbHardware & 0xa) ? 1u : 9u) :
			From == 1 ? ~5u : ~6u;
		if (!(old & blocking)) {
			register_IF |= 2;
			if (To != 0)
				gbInterruptLaunched |= 2;
			if ((gbHardware & 0xa) && (To == 1 || (From != 0 && (IFF & 0x80))))
				gbInterruptWait = 1;
		}
	}
	gbLcdTicks += length;
	gbLcdMode = To;
	if (From == 1)
		register_LY = 0;
}

static inline void gbDelayImePpc(int ticks)
{
	// DI overrides the delayed EI and preserves only HALT and the PC bug.
	unsigned flags = IFF, remaining;
	__asm__("andi. 0,%0,8\n\t"
	        "beq 1f\n\t"
	        "andi. %0,%0,130\n\t"
	        "b 3f\n\t"
	        "1: rlwinm %1,%0,28,30,31\n\t"
	        "andi. %0,%0,207\n\t"
	        "subf. %1,%2,%1\n\t"
	        "bgt 2f\n\t"
	        "ori %0,%0,1\n\t"
	        "b 3f\n\t"
	        "2: rlwimi %0,%1,4,26,27\n\t"
	        "3:"
	        : "+&r"(flags), "=&r"(remaining)
	        : "r"(ticks) : "r0", "cr0");
	IFF = flags;
}

static inline void gbScheduleInterruptPpc()
{
	if ((IFF & 0x70) == 0x40)
		IFF &= 0x81;
	const unsigned pending = register_IE & register_IF & 31;
	if (pending && (IFF & 0x81) && !gbInterruptWait) {
		if (IFF & 1) {
			// A cancelled instruction already consumed one interrupt tick.
			__asm__("cmpwi %1,2\n\t"
			        "addi %0,%0,5\n\t"
			        "bne 1f\n\t"
			        "addi %0,%0,-1\n\t"
			        "li %1,0\n\t"
			        "1:"
			        : "+b"(gbDmaTicks), "+r"(gbIntBreak) : : "cr0");
			gbServiceInterruptPpc(pending);
		}
		IFF &= ~0x81;
	}
	if (IFF & 8)
		IFF &= ~0x79;
}

// Only a newly launched VBlank or STAT request can cancel an opcode
// after its fetch. Most fetches do not need to read IE, IF or the IME.
static inline bool gbCancelFetchPpc()
{
	if (!(gbInterruptLaunched & 3))
		return false;
	unsigned pending;
	__asm__("and %0,%1,%2\n\t"
	        "and %0,%0,%3\n\t"
	        "andi. %0,%0,3\n\t"
	        "andi. 0,%4,129\n\t"
	        "cmpwi 0,1\n\t"
	        "beq 1f\n\t"
	        "li %0,0\n\t"
	        "1:"
	        : "=&r"(pending)
	        : "r"(gbInterruptLaunched), "r"(u32(register_IE)),
	          "r"(u32(register_IF)), "r"(u32(IFF))
	        : "r0", "cr0");
	return pending && !gbInterruptWait;
}

static inline void gbAdvanceDividerPpc(int ticks)
{
	gbDivTicks -= ticks;
	if (gbDivTicks <= 0) {
		// Use the active divider period, including values from save states.
		unsigned div = register_DIV;
		__asm__("1: addi %1,%1,1\n\t"
		        "add. %0,%0,%2\n\t"
		        "ble 1b"
		        : "+&r"(gbDivTicks), "+&b"(div)
		        : "r"(GBDIV_CLOCK_TICKS) : "cr0");
		gbMemory[0xff04] = register_DIV = div;
	}
}

static inline void gbAdvanceTimerPpc(int ticks)
{
	int remaining;
	__asm__("and %0,%1,%2\n\t"
	        "addi %0,%0,1\n\t"
	        "subf %0,%3,%0"
	        : "=&b"(remaining)
	        : "r"(gbInternalTimer), "r"(u32(gbTimerMask[gbTimerMode])), "r"(ticks));
	unsigned timer = register_TIMA;
	if (remaining <= 0) {
		// A HALT or DMA chunk may span more than one TIMA overflow.
		// The memory mirror has no callbacks, so publish IF once at exit.
		unsigned irq;
		__asm__("li %2,0\n\t"
		        "1: addi %1,%1,1\n\t"
		        "cmplwi %1,256\n\t"
		        "bne 2f\n\t"
		        "mr %1,%4\n\t"
		        "li %2,4\n\t"
		        "2: add. %0,%0,%3\n\t"
		        "ble 1b"
		        : "+&r"(remaining), "+&b"(timer), "=&r"(irq)
		        : "r"(gbTimerClockTicks), "r"(u32(register_TMA)) : "cr0");
		if (irq)
			gbMemory[0xff0f] = register_IF |= irq;
		register_TIMA = timer;
	}
	gbTimerTicks = remaining;
	gbTimerOnChange = false;
	gbTimerModeChange = false;
	gbMemory[0xff05] = timer;
}

// Signed comparisons matter when a delayed LCD event is already overdue.
static inline int gbEarlierPpc(int limit, int deadline)
{
	__asm__("cmpw %0,%1\n\t"
	        "ble 1f\n\t"
	        "mr %0,%1\n\t"
	        "1:"
	        : "+r"(limit) : "r"(deadline) : "cr0");
	return limit;
}
