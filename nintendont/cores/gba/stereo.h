/* SPDX-License-Identifier: GPL-2.0-or-later */
#pragma once
#include <gctypes.h>

/* VBA supplies right then left. Each word holds one complete sample pair. */
#if defined(HW_RVL) && defined(__powerpc__) && !defined(AFTERGLOW_PORTABLE)
extern "C" void ag_gba_stereo(u32 *p, unsigned pairs);
#else
static inline void ag_gba_stereo(u32 *p, unsigned pairs)
{
	for (unsigned i = 0; i < pairs; ++i)
		p[i] = p[i] << 16 | p[i] >> 16;
}
#endif
