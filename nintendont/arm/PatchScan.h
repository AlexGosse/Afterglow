#ifndef __PATCHSCAN_H__
#define __PATCHSCAN_H__

#include "global.h"
#include "Patch.h"

// See PatchScanAsm.S.
const u32 *PatchScan_Next(const u32 *p, const u32 *end, const u8 *low, const u8 *op);
const u32 *PatchScan_Lis(const u32 *p, const u32 *end);

extern u8 PatchScan_Low[256], PatchScan_Op[64];

void PatchScan_Init(bool Datel);
void PatchScan_PiReg(u32 piReg);	// one more, when GXInit has been found
void PatchScan_Add(const FuncPattern *pat, u32 count);	// functions that are looked for
bool PatchScan_Known(const FuncPattern *f);	// false: surely none of them

#endif
