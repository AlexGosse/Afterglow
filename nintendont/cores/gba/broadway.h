/* SPDX-License-Identifier: GPL-2.0-or-later */
#pragma once
#if defined(HW_RVL) && defined(__powerpc__) && !defined(AFTERGLOW_PORTABLE)
#define AG_VBA_PPC
#include "vba/common/Types.h"
extern "C" {
void ag_gba_map(u16 *map);
void ag_gba_pads(const u32 *pad, u32 *held);
void ag_gba_clear(u32 *line);
void ag_gba_line(u16 *dest, const u32 *line, const u16 *map);
void ag_gb_line(u16 *dest, const u16 *line, const u16 *map, int skip);
void ag_gba_tile8(const u16 *entry, int y, const u8 *tiles, u16 *palette, u32 priority, u32 *dest);
void ag_gba_tile4(const u16 *entry, int y, const u8 *tiles, u16 *palette, u32 priority, u32 *dest);
}
#endif
