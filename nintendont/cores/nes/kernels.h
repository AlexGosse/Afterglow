/* Afterglow NES. GPL v2 or later. See kernels.S for the Broadway EABI routines. */
#ifndef AFTERGLOW_NES_KERNELS_H
#define AFTERGLOW_NES_KERNELS_H

#include <stdint.h>

#if defined(__powerpc__) && (defined(HW_RVL) || defined(GEKKO)) && !defined(AFTERGLOW_PORTABLE)
#define NES_BROADWAY 1
extern "C" {
void nes_copy_sprites(uint8_t *target, const uint8_t *sprites, unsigned start);
void nes_finish_line(uint8_t *target, uint8_t *emphasis, uint32_t mask, uint32_t bits, uint32_t value);
uint32_t nes_pack_pads(const void *pad);
void nes_stereo(int16_t *out, const int32_t *wave, int samples);
void nes_add_run(int32_t *dst, int count, int32_t value);
void nes_mmc5_pulse(int32_t *, int, int, int, int, int32_t *, int32_t *);
void nes_vrc6_pulse(int32_t *, int, int, int, int, int32_t *, int32_t *);
void nes_vrc6_saw(int32_t *, int, int, int, int32_t *, int32_t *, uint8_t *);
int nes_fir_events(const int32_t *in, uint32_t length,
                   uint32_t *positions, int32_t *deltas, uint32_t capacity);
void nes_fir_pair(const int32_t *base, const int32_t *coeff, uint32_t taps,
                  int32_t *first, int32_t *second);

/* 32-bit Broadway layout, in the order loaded by filter.S. */
struct NES_Resample {
	const uint32_t *positions;
	const int32_t *deltas, *prefix, *coeff;
	uint32_t taps, step, phase;
	int events;
};
static_assert(sizeof(NES_Resample) == 32, "Broadway resampler layout");
int nes_resample(const int32_t *in, int32_t *out, uint32_t limit, NES_Resample *state);
void nes_filter(int32_t *in, int32_t *out, int count, int mul1, int mul2, int gain,
                int64_t *first, int64_t *second);
void nes_lowpass(int32_t *in, int count, int64_t *history);
}
#else
#define NES_BROADWAY 0
#endif
#endif
