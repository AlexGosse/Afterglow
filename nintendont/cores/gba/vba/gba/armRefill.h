#pragma once

// Read each pipeline slot through its own mapping. Both a memory mirror
// and the end of a 16 MiB page may intervene between two instructions.
template<bool wide>
static inline void armRefillPpc(u32 pc)
{
	const u32 following = pc + (wide ? 4 : 2);
	const memoryMap &first = map[pc >> 24];
	const memoryMap &second = map[following >> 24];
	armNextPC = pc;
	reg[15].I = following;
	const u32 a = pc & first.mask, b = following & second.mask;
	u32 op0, op1;
	if (wide)
		__asm__("lwbrx %0,%2,%3\n\t"
		        "lwbrx %1,%4,%5"
		        : "=&r"(op0), "=r"(op1)
		        : "b"(first.address), "r"(a), "b"(second.address), "r"(b) : "memory");
	else
		__asm__("lhbrx %0,%2,%3\n\t"
		        "lhbrx %1,%4,%5"
		        : "=&r"(op0), "=r"(op1)
		        : "b"(first.address), "r"(a), "b"(second.address), "r"(b) : "memory");
	cpuPrefetch[0] = op0;
	cpuPrefetch[1] = op1;
	__builtin_prefetch(first.address + ((pc + 32) & first.mask), 0, 0);
}

// BX in either state and Thumb B/BL flush before charging fetches.
// ARM B/BL and Thumb high-register PC writes use their own timing.
template<bool wide>
static inline void armFlushJumpPpc(u32 pc)
{
	armRefillPpc<wide>(pc);
	busPrefetchCount = 0;
	const unsigned region = (pc >> 24) & 15;
	clockTicks = 3 + 2 * (wide ? memoryWaitSeq32 : memoryWaitSeq)[region]
	               + (wide ? memoryWait32 : memoryWait)[region];
}
