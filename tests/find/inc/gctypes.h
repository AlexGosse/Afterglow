#ifndef G_H
#define G_H
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <strings.h>
typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32; typedef uint64_t u64;
typedef int8_t s8; typedef int16_t s16; typedef int32_t s32; typedef int64_t s64; typedef volatile u32 vu32; typedef float f32;
#define ATTRIBUTE_ALIGN(n) __attribute__((aligned(n)))
#define ATTRIBUTE_PACKED __attribute__((packed))
u64 gettime(void);
#define ticks_to_millisecs(t) (t)
#define ticks_to_secs(t) ((t)/1000)
#define _CPU_ISR_Disable(l) (void)((l)=0)
#define _CPU_ISR_Restore(l) (void)(l)
#define DCFlushRange(a,b)
typedef u32 lwp_t;
#endif
