#ifndef GBACPU_H
#define GBACPU_H

extern int armExecute();
extern int thumbExecute();

# define INSN_REGPARM /*nothing*/
# define LIKELY(x) __builtin_expect(!!(x),1)
# define UNLIKELY(x) __builtin_expect(!!(x),0)

// Hardware Prefetch helper (pulls host address into L1 D-Cache asynchronously)
#define GBA_DCBT(addr) \
    __builtin_prefetch(&map[(addr)>>24].address[(addr) & map[(addr)>>24].mask], 0, 0)

#define ARM_PREFETCH \
  {\
    cpuPrefetch[0] = CPUReadMemoryQuick(armNextPC);\
    cpuPrefetch[1] = CPUReadMemoryQuick(armNextPC+4);\
    GBA_DCBT(armNextPC + 32);\
  }

#define THUMB_PREFETCH \
  {\
    cpuPrefetch[0] = CPUReadHalfWordQuick(armNextPC);\
    cpuPrefetch[1] = CPUReadHalfWordQuick(armNextPC+2);\
    GBA_DCBT(armNextPC + 32);\
  }

#ifdef AG_VBA_PPC
// Use the guest address of the actual load to select the mapping, even
// when advancing the pipeline crosses a 16 MiB boundary. Keep the cache
// hint in that same mapping and wrap it at the backing store's mask.
#define GBA_FETCH_NEXT(step, load) do {                              \
    const u32 addr = armNextPC + (step);                            \
    const memoryMap &page = map[addr >> 24];                        \
    u32 next;                                                        \
    __builtin_prefetch(page.address + ((armNextPC + 32) & page.mask), 0, 0); \
    __asm__(load " %0,%1,%2" : "=r"(next)                           \
            : "b"(page.address), "r"(addr & page.mask) : "memory"); \
    cpuPrefetch[1] = next;                                           \
} while (0)
#define ARM_PREFETCH_NEXT GBA_FETCH_NEXT(4, "lwbrx")
#define THUMB_PREFETCH_NEXT GBA_FETCH_NEXT(2, "lhbrx")
#else
#define ARM_PREFETCH_NEXT \
  cpuPrefetch[1] = CPUReadMemoryQuick(armNextPC+4);\
  GBA_DCBT(armNextPC + 32);

#define THUMB_PREFETCH_NEXT\
  cpuPrefetch[1] = CPUReadHalfWordQuick(armNextPC+2);\
  GBA_DCBT(armNextPC + 32);
#endif


extern int SWITicks;
extern u32 mastercode;
extern bool busPrefetch;
extern bool busPrefetchEnable;
extern u32 busPrefetchCount;
extern int cpuNextEvent;
extern bool holdState;
extern u32 cpuPrefetch[2];
extern int cpuTotalTicks;
extern u8 memoryWait[16];
extern u8 memoryWait32[16];
extern u8 memoryWaitSeq[16];
extern u8 memoryWaitSeq32[16];
extern u8 cpuBitsSet[256];
extern u8 cpuLowestBitSet[256];
extern void CPUSwitchMode(int mode, bool saveState, bool breakLoop);
extern void CPUSwitchMode(int mode, bool saveState);
extern void CPUUpdateCPSR();
extern void CPUUpdateFlags(bool breakLoop);
extern void CPUUpdateFlags();
extern void CPUUndefinedException();
extern void CPUSoftwareInterrupt();
extern void CPUSoftwareInterrupt(int comment);


// Waitstates when accessing data
#ifdef AG_VBA_PPC
static inline u32 prefetchFillPpc(u32 queue, u32 ticks)
{
  // subfic sets CA only for zero ticks. addze then gives the queue
  // at least one bit of progress even on zero-wait internal accesses.
  u32 shift;
  __asm__("subfic %1,%2,0\n\t"
          "addi %0,%0,1\n\t"
          "addze %1,%2\n\t"
          "slw %0,%0,%1\n\t"
          "addi %0,%0,-1"
          : "+&b"(queue), "=&r"(shift) : "r"(ticks) : "xer");
  return queue;
}

template<bool two>
static inline u32 prefetchConsumePpc(u32 queue)
{
  // Only the low byte shifts. Preserve the upper bits and clear
  // the newly vacant bit(s) without loading a wait table on full hits.
  if (two) {
    __asm__("rlwimi %0,%0,30,26,31\n\t"
            "rlwinm %0,%0,0,26,23" : "+r"(queue));
    return queue;
  }
  __asm__("rlwimi %0,%0,31,25,31\n\t"
          "rlwinm %0,%0,0,25,23" : "+r"(queue));
  return queue;
}

static inline int dataWaitPpc(u32 address, const u8 *table)
{
  const u32 addr = (address >> 24) & 15;
  const u32 ticks = table[addr];
  if (UNLIKELY((addr - 2u) >= 6u)) {
    busPrefetchCount = 0;
    busPrefetch = false;
  } else if (busPrefetch) {
    busPrefetchCount = prefetchFillPpc(busPrefetchCount, ticks);
  }
  return ticks;
}
inline int dataTicksAccess16(u32 address) { return dataWaitPpc(address, memoryWait); }
inline int dataTicksAccess32(u32 address) { return dataWaitPpc(address, memoryWait32); }
inline int dataTicksAccessSeq16(u32 address) { return dataWaitPpc(address, memoryWaitSeq); }
inline int dataTicksAccessSeq32(u32 address) { return dataWaitPpc(address, memoryWaitSeq32); }
#else
inline int dataTicksAccess16(u32 address) // DATA 8/16bits NON SEQ
{
  u32 addr = (address >> 24) & 15;
  int value = memoryWait[addr];

  // OPTIMIZATION: Unsigned underflow replaces two comparisons and an OR.
  if (UNLIKELY((u32)(addr - 2) >= 6))
  {
    busPrefetchCount = 0;
    busPrefetch = false;
  }
  else if (busPrefetch)
  {
    // OPTIMIZATION: Branchless ternary replacement (avoids isel/branch stalls).
    // If value == 0, (0 - 1) >> 31 is 1. (0 | 1) = 1.
    // If value > 0, (value - 1) >> 31 is 0. (value | 0) = value.
    u32 waitState = value | ((u32)(value - 1) >> 31);
    busPrefetchCount = ((busPrefetchCount + 1) << waitState) - 1;
  }

  return value;
}

inline int dataTicksAccess32(u32 address) // DATA 32bits NON SEQ
{
  u32 addr = (address >> 24) & 15;
  int value = memoryWait32[addr];

  if (UNLIKELY((u32)(addr - 2) >= 6))
  {
    busPrefetchCount = 0;
    busPrefetch = false;
  }
  else if (busPrefetch)
  {
    u32 waitState = value | ((u32)(value - 1) >> 31);
    busPrefetchCount = ((busPrefetchCount + 1) << waitState) - 1;
  }

  return value;
}

inline int dataTicksAccessSeq16(u32 address)// DATA 8/16bits SEQ
{
  u32 addr = (address >> 24) & 15;
  int value = memoryWaitSeq[addr];

  if (UNLIKELY((u32)(addr - 2) >= 6))
  {
    busPrefetchCount = 0;
    busPrefetch = false;
  }
  else if (busPrefetch)
  {
    u32 waitState = value | ((u32)(value - 1) >> 31);
    busPrefetchCount = ((busPrefetchCount + 1) << waitState) - 1;
  }

  return value;
}

inline int dataTicksAccessSeq32(u32 address)// DATA 32bits SEQ
{
  u32 addr = (address >> 24) & 15;
  int value =  memoryWaitSeq32[addr];

  if (UNLIKELY((u32)(addr - 2) >= 6))
  {
    busPrefetchCount = 0;
    busPrefetch = false;
  }
  else if (busPrefetch)
  {
    u32 waitState = value | ((u32)(value - 1) >> 31);
    busPrefetchCount = ((busPrefetchCount + 1) << waitState) - 1;
  }

  return value;
}


#endif

// Waitstates when executing opcode
#ifdef AG_VBA_PPC
// A queued fetch consumes one or two halfwords. The overflow marker
// above bit seven survives a hit, and is drained on a sequential miss.
template<bool arm, bool sequential>
static inline int codeWaitPpc(u32 address)
{
  const u8 *seq = arm ? memoryWaitSeq32 : memoryWaitSeq;
  const u8 *first = arm ? memoryWait32 : memoryWait;
  const u32 addr = (address >> 24) & 15;
  u32 queue = busPrefetchCount;
  if (LIKELY(!queue))
    return (sequential ? seq : first)[addr];

  if ((addr - 8u) > 5u) {
    busPrefetchCount = 0;
    return (sequential ? seq : first)[addr];
  }
  if (!(queue & 1)) {
    if (sequential && queue <= 255)
      return seq[addr];
    busPrefetchCount = 0;
    return first[addr];
  }

  if ((arm || !sequential) && (queue & 2)) {
    busPrefetchCount = prefetchConsumePpc<true>(queue);
    return 0;
  }
  busPrefetchCount = prefetchConsumePpc<false>(queue);
  if (sequential)
    return arm ? seq[addr] : 0;
  return seq[addr] - (arm ? 2 : 1);
}

inline int codeTicksAccess16(u32 address) { return codeWaitPpc<false, false>(address); }
inline int codeTicksAccess32(u32 address) { return codeWaitPpc<true, false>(address); }
inline int codeTicksAccessSeq16(u32 address) { return codeWaitPpc<false, true>(address); }
inline int codeTicksAccessSeq32(u32 address) { return codeWaitPpc<true, true>(address); }
#else
inline int codeTicksAccess16(u32 address) // THUMB NON SEQ
{
  u32 addr = (address >> 24) & 15;

  // OPTIMIZATION: Unsigned bounds check replaces two comparisons and an AND.
  if (LIKELY((u32)(addr - 0x08) <= 5))
  {
    if (busPrefetchCount & 0x1)
    {
      // 1-cycle bitwise resolution: shift is either 1 or 2
      u32 shift = 1 + ((busPrefetchCount >> 1) & 1);
      busPrefetchCount = ((busPrefetchCount & 0xFF) >> shift) | (busPrefetchCount & 0xFFFFFF00);

      // If shift == 1, mask = 0xFFFFFFFF. If shift == 2, mask = 0.
      return (memoryWaitSeq[addr] - 1) & ((s32)(shift - 2) >> 31);
    }
  }
  busPrefetchCount = 0;
  return memoryWait[addr];
}

inline int codeTicksAccess32(u32 address) // ARM NON SEQ
{
  u32 addr = (address >> 24) & 15;
  if (LIKELY((u32)(addr - 0x08) <= 5))
  {
    if (busPrefetchCount & 0x1)
    {
      u32 shift = 1 + ((busPrefetchCount >> 1) & 1);
      busPrefetchCount = ((busPrefetchCount & 0xFF) >> shift) | (busPrefetchCount & 0xFFFFFF00);
      return (memoryWaitSeq32[addr] - 2) & ((s32)(shift - 2) >> 31);
    }
  }
  busPrefetchCount = 0;
  return memoryWait32[addr];
}

inline int codeTicksAccessSeq16(u32 address) // THUMB SEQ
{
  u32 addr = (address >> 24) & 15;

  if (LIKELY((u32)(addr - 0x08) <= 5))
  {
    if (busPrefetchCount & 0x1)
    {
      busPrefetchCount = ((busPrefetchCount & 0xFF) >> 1) | (busPrefetchCount & 0xFFFFFF00);
      return 0;
    }
    else if (busPrefetchCount > 0xFF)
    {
      busPrefetchCount = 0;
      return memoryWait[addr];
    }
    else
      return memoryWaitSeq[addr];
  }
  else
  {
    busPrefetchCount = 0;
    return memoryWaitSeq[addr];
  }
}

inline int codeTicksAccessSeq32(u32 address) // ARM SEQ
{
  u32 addr = (address >> 24) & 15;
  if (LIKELY((u32)(addr - 0x08) <= 5))
  {
    if (busPrefetchCount & 0x1)
    {
      u32 shift = 1 + ((busPrefetchCount >> 1) & 1);
      busPrefetchCount = ((busPrefetchCount & 0xFF) >> shift) | (busPrefetchCount & 0xFFFFFF00);
      return memoryWaitSeq32[addr] & ((s32)(shift - 2) >> 31);
    }
    else if (busPrefetchCount > 0xFF)
    {
      busPrefetchCount = 0;
      return memoryWait32[addr];
    }
    return memoryWaitSeq32[addr];
  }
  busPrefetchCount = 0; // Prevents phantom prefetch leaks outside ROM
  return memoryWaitSeq32[addr];
}

#endif

// Emulates the Cheat System (m) code
inline void cpuMasterCodeCheck()
{
  if((mastercode) && (mastercode == armNextPC))
  {
    u32 joy = 0;
    if(systemReadJoypads())
      joy = systemReadJoypad(-1);
    u32 ext = (joy >> 10);
    cpuTotalTicks += cheatsCheckKeys(P1^0x3FF, ext);
  }
}

#endif // GBACPU_H
