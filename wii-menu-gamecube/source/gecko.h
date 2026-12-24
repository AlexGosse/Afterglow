#pragma once
#include <gccore.h>
/* IOS.cpp logs through these; this app keeps its own report instead. */
#define gprintf(...) do {} while (0)
#define gdprintf(...) do {} while (0)
#ifndef STACK_ALIGN
#define STACK_ALIGN(type, name, cnt, alignment) \
	u8 _al__##name[((sizeof(type)*(cnt)) + (alignment) + 32)]; \
	type *name = (type*)(((u32)(_al__##name) + (alignment) - 1) & ~((alignment) - 1))
#endif
static inline bool IsUsbGeckoDetected(void) { return false; }
