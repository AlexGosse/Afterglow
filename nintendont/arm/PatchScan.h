#ifndef __PATCHSCAN_H__
#define __PATCHSCAN_H__

#include "global.h"
#include "Patch.h"

// See PatchScanAsm.S.
const u32 *PatchScan_Next(const u32 *p, const u32 *end, const u8 *low, const u8 *op);
const u32 *PatchScan_Lis(const u32 *p, const u32 *end);
bool PatchScan_Length(const u32 *p, u32 size, const u32 *lengths);

typedef struct
{
	u8 Low[256], Op[64];
	u32 Key[256 + 64];
} PatchScanTables;
extern PatchScanTables PatchScan_Tables;
#define PatchScan_Low	PatchScan_Tables.Low
#define PatchScan_Op	PatchScan_Tables.Op

void PatchScan_Init(bool Datel);
void PatchScan_PiReg(u32 piReg);	// one more, when GXInit has been found
void PatchScan_Add(const FuncPattern *pat, u32 count);	// functions that are looked for
extern u32 PatchScan_Lengths[2048 / 32];	// theirs, in words
bool PatchScan_Known(const FuncPattern *f);	// false: surely none of them

#endif
