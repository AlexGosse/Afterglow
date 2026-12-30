/* Afterglow NES. GPL v2 or later. See kernels.S for the Broadway EABI routines. */
#ifndef AFTERGLOW_NES_KERNELS_H
#define AFTERGLOW_NES_KERNELS_H

#include <stdint.h>

#if defined(__powerpc__) && (defined(HW_RVL) || defined(GEKKO)) && !defined(AFTERGLOW_PORTABLE)
#define NES_BROADWAY 1
extern "C" {
uint32_t nes_pack_pads(const void *pad);
void nes_stereo(int16_t *out, const int32_t *wave, int samples);
void nes_add_run(int32_t *dst, int count, int32_t value);
int nes_fir_events(const int32_t *in, uint32_t length,
                   uint32_t *positions, int32_t *deltas, uint32_t capacity);
void nes_fir_pair(const int32_t *base, const int32_t *coeff, uint32_t taps,
                  int32_t *first, int32_t *second);
}
#else
#define NES_BROADWAY 0
#endif
#endif
