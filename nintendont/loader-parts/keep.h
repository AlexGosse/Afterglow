#ifndef __KEEP_H__
#define __KEEP_H__

#include <gctypes.h>

/* What one of the two starting programs, the menu and Nintendont for GameCube
 * games other than Melee, has read and the next one needs again. It stays in
 * memory with two sums over it, and anything wrong with it means reading it
 * again as before. */

/* IOS 58's kernel as it lies in the Wii's internal memory, not patched yet.
 * The hash and version are those its title says now. */
bool KeepIOS_Take(const u8 *sha1, u32 version, void *to, u32 *size);
void KeepIOS_Leave(const u8 *sha1, u32 version, const void *from, u32 size);

/* Finds the entry with this hash in /shared1/content.map, 0x1C bytes. */
bool KeepIOS_Find(int fd, const u8 *sha1, char *entry);

/* The Wii's font at 0x93100000. */
bool KeepFont_Good(void);
void KeepFont_Leave(void);

/* keep_copy.S. For multiples of 32. */
void ag_copy_sum(void *to, const void *from, u32 size, u32 sums[2]);
void ag_sum(const void *from, u32 size, u32 sums[2]);
void ag_clear(void *to, u32 size);

#endif
