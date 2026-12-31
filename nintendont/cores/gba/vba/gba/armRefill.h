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

// Single data transfers finish with a nonsequential instruction fetch.
// A data wait can enqueue halfwords that this fetch immediately consumes.
template<bool arm, bool word>
static inline int armTransferWaitPpc(u32 address, int initial)
{
	// Recheck after memory callbacks. External data accesses drain
	// the queue, so their instruction fetch always pays the full wait.
	const u8 *first = arm ? memoryWait32 : memoryWait;
	const u8 *seq = arm ? memoryWaitSeq32 : memoryWaitSeq;
	const u32 region = (address >> 24) & 15;
	const u32 data = (word ? memoryWait32 : memoryWait)[region];
	const u32 pc = (armNextPC >> 24) & 15;
	u32 queue = busPrefetchCount;
	if (LIKELY((queue | (u32)busPrefetch) == 0)) {
		return initial + data + first[pc];
	}
	if (UNLIKELY(region - 2u >= 6u)) {
		queue = 0;
		busPrefetch = false;
	} else if (busPrefetch) {
		queue = prefetchFillPpc(queue, data);
	}
	int ticks = initial + data;
	if (!(queue & 1) || (pc - 8u) > 5u) {
		queue = 0;
		ticks += first[pc];
	} else if (queue & 2) {
		queue = prefetchConsumePpc<true>(queue);
	} else {
		queue = prefetchConsumePpc<false>(queue);
		ticks += seq[pc] - (arm ? 2 : 1);
	}
	busPrefetchCount = queue;
	return ticks;
}
