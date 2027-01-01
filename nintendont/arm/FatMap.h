#ifndef __FATMAP_H__
#define __FATMAP_H__

#include "global.h"
#include "ff_utf8.h"

// Fills in File->cltbl, as f_lseek(File, CREATE_LINKMAP) does. false: nothing
// was done, and f_lseek() has to do it.
bool FatMap(FIL *File);

// How many of the Count entries of a FAT32 table at Entry are First, First + 1,
// and so on (FatMapAsm.S).
u32 FatMap_Run(const u32 *Entry, u32 Count, u32 First);

#endif
