/* The game's cartridge: all of it in memory, or the pieces that are needed. n64.c */
#ifndef ROM_CACHE_H
#define ROM_CACHE_H
#include <gctypes.h>
void ROMCache_read(u8 *to, u32 at, u32 size);
void *ROMCache_pointer(u32 at);		/* 32 KB at most, until the next call */
#endif
