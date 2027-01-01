/* Where the pieces of a game's image lie on a FAT32 drive. GPLv2.
 *
 * FatFs follows the chain of clusters with one request to the drive for every
 * sector of the table: about 340 for a full disc image with clusters of 32 KB,
 * and the same again when the image is in more than one piece. This reads the
 * table in larger parts and passes over the pieces with assembly. */
#include "FatMap.h"
#include "alloc.h"
#include "diskio.h"
#include "string.h"
#include "syscalls.h"

#define WINDOW	0x4000	// so much of the table at a time
#define SMALL	0x1000	// at least a sector
#define TABLE	0x4000

static inline u32 Swap(u32 v)
{
	return v << 24 | (v & 0xFF00) << 8 | (v >> 8 & 0xFF00) | v >> 24;
}

bool FatMap(FIL *File)
{
	FATFS *const fs = File->obj.fs;
	const u32 perSector = fs->ssize / 4, perWindow = WINDOW / 4;
	u32 cl = File->obj.sclust, have = 0, at = 0, used = 1;
	bool good = false;

	if (fs->fs_type != FS_FAT32 || fs->wflag || fs->ssize < 512 || fs->ssize > 4096 || cl < 2 || cl >= fs->n_fatent)
		return false;
	// not malloca(): that one switches the Wii off when there is no room
	u32 *const win = (u32*)heap_alloc_aligned(0, WINDOW + TABLE, 32);
	if (win == NULL)
		return false;
	u32 *const table = win + perWindow;

	while (1)
	{
		// one piece: Count clusters from First on
		const u32 first = cl;
		u32 next;
		while (1)
		{
			if (cl - at >= have)
			{
				// after a jump only a little: the next one may lead elsewhere
				const u32 most = have != 0 && cl == at + have ? perWindow : SMALL / 4;
				at = cl - cl % perSector;
				have = fs->n_fatent - at;
				if (have > most)
					have = most;
				if (disk_read(fs->drv, (BYTE*)win, fs->fatbase + at / perSector, (have + perSector - 1) / perSector) != RES_OK)
					goto out;
			}
			cl += FatMap_Run(win + (cl - at), have - (cl - at), cl + 1);
			if (cl >= fs->n_fatent)
				goto out; // the chain doesn't end
			if (cl - at >= have)
				continue;
			next = Swap(win[cl - at]) & 0x0FFFFFFF;
			if (next != cl + 1)
				break;
			cl = next; // only the four upper bits differ, and they don't count
			if (cl >= fs->n_fatent)
				goto out;
		}
		if (next < 2 || used + 3 > TABLE / 4)
			goto out;
		table[used++] = cl + 1 - first;
		table[used++] = first;
		if (next >= fs->n_fatent)
			break;
		cl = next;
	}
	table[used++] = 0;
	table[0] = used;
	DWORD *const map = (DWORD*)heap_alloc(0, used * sizeof(DWORD));
	if (map != NULL)
	{
		memcpy(map, table, used * sizeof(DWORD));
		File->cltbl = map;
		good = true;
	}
out:
	free(win);
	return good;
}
