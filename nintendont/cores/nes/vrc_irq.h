/* Afterglow NES, GPL v2 or later. VRC4, VRC6 and VRC7 cycle-mode IRQs. */
#ifndef AFTERGLOW_NES_VRC_IRQ_H
#define AFTERGLOW_NES_VRC_IRQ_H
#include "kernels.h"

#if NES_BROADWAY
/* The IRQ handler observes both counters. Advance directly to each
   overflow, retaining every callback even for a latch of $ff. Saved
   counters outside the normal range use the original tick loop. */
template<class T> static inline __attribute__((always_inline))
bool nesVrcCycles(T &phase, T &counter, const uint8 &latch)
{
    if ((unsigned)counter > 255 || (unsigned)phase > 65535) return false;
    if (counter == 255 && latch == 255) {
        while (phase > 0) {
            phase--;
            counter = 256;
            X6502_IRQBegin(FCEU_IQEXT);
            counter = latch;
            if (counter != 255) break;
        }
    }
    while (phase > 0) {
        unsigned total, remaining;
        __asm__("add %0,%2,%3\n\t"
                "addi %1,%0,-256"
                : "=&b"(total), "=r"(remaining) : "r"((unsigned)phase), "r"((unsigned)counter));
        if (total < 256) {
            counter = total;
            phase = 0;
            return true;
        }
        phase = remaining;
        counter = 256;
        X6502_IRQBegin(FCEU_IQEXT);
        counter = latch;
    }
    return true;
}
#endif
#endif
