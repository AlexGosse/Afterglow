/* keep.c: see keep.h. GPLv2, like the rest of Nintendont. */
#include <stddef.h>
#include <string.h>
#include <ogc/cache.h>
#include <ogc/ipc.h>
#include "keep.h"

typedef struct
{
	u32 magic;
	u32 size;
	u32 version;
	u8 sha1[20];
	u32 sums[2];
	u32 check;	// over all of the above
	u32 pad[5];
} Note;	// 64 bytes

#ifndef KEEP_TEST
/* Free while neither a game nor Slippi runs: the part of the disc cache that
 * neither Ahead.h nor Preload.h uses, up to the disc buffer. Melee's kernel
 * clears most of it for Slippi when it starts a game. */
#define IOS_NOTE	((Note*)0x92B70000)
#define IOS_DATA	((u8*)0x92B70040)
#define IOS_END		((u8*)0x92E80000)
/* between the font and 0x93160000, see mem_map.txt */
#define FONT		((u8*)0x93100000)
#define FONT_NOTE	((Note*)0x93150000)
#endif
#define FONT_SIZE	0x50000
#define MAGIC		0x41474B31	/* "AGK1" */

static u32 check(const Note *n)
{
	const u32 *w = (const u32*)n;
	u32 i, s = 0x5A5A1234;
	for (i = 0; i < offsetof(Note, check) / 4; i++)
		s = ((s << 5) | (s >> 27)) ^ w[i];
	return s;
}

static bool good(Note *n)
{
	DCInvalidateRange(n, sizeof(Note));
	return n->magic == MAGIC && n->check == check(n);
}

static void leave(Note *n)
{
	n->magic = MAGIC;
	n->check = check(n);
	DCFlushRange(n, sizeof(Note));
}

static inline u32 whole(u32 size)
{
	return (size + 31) & ~31;
}

bool KeepIOS_Take(const u8 *sha1, u32 version, void *to, u32 *size)
{
	Note *const n = IOS_NOTE;
	u32 sums[2];
	if (!good(n) || n->version != version || memcmp(n->sha1, sha1, sizeof(n->sha1)) != 0 ||
		n->size == 0 || n->size > IOS_END - IOS_DATA)
		return false;
	DCInvalidateRange(IOS_DATA, whole(n->size));
	ag_copy_sum(to, IOS_DATA, whole(n->size), sums);
	if (sums[0] != n->sums[0] || sums[1] != n->sums[1])
		return false;
	*size = n->size;
	return true;
}

void KeepIOS_Leave(const u8 *sha1, u32 version, const void *from, u32 size)
{
	Note *const n = IOS_NOTE;
	if (size == 0 || size > IOS_END - IOS_DATA)
		return;
	ag_copy_sum(IOS_DATA, from, whole(size), n->sums);
	n->size = size;
	n->version = version;
	memcpy(n->sha1, sha1, sizeof(n->sha1));
	leave(n);
}

bool KeepIOS_Find(int fd, const u8 *sha1, char *entry)
{
	static u8 map[0x1C * 64] __attribute__((aligned(32)));
	int i, have;
	do
	{
		have = IOS_Read(fd, map, sizeof(map));
		for (i = 0; i + 0x1C <= have; i += 0x1C)
		{
			if (memcmp(map + i + 8, sha1, 0x14) == 0)
			{
				memcpy(entry, map + i, 0x1C);
				return true;
			}
		}
	} while (have == sizeof(map));
	return false;
}

bool KeepFont_Good(void)
{
	Note *const n = FONT_NOTE;
	u32 sums[2];
	if (!good(n) || n->size != FONT_SIZE)
		return false;
	DCInvalidateRange(FONT, FONT_SIZE);
	ag_sum(FONT, FONT_SIZE, sums);
	return sums[0] == n->sums[0] && sums[1] == n->sums[1];
}

void KeepFont_Leave(void)
{
	Note *const n = FONT_NOTE;
	memset(n, 0, sizeof(*n));
	n->size = FONT_SIZE;
	ag_sum(FONT, FONT_SIZE, n->sums);
	leave(n);
}
