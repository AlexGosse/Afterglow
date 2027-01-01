/* The tables for PatchScanAsm.S. GPLv2.
 *
 * A word may be one to look at when a bit of Low[] for its lower half and the
 * same bit of Op[] for its upper six bits are both set. Then it also has to be
 * in Key[] without its two registers, 0x03FF0000. Every first word that Patch.c,
 * PatchTimers.c or PatchWidescreen.c compares with has to be here. Three sorts
 * have rules of their own in PatchScanAsm.S: 0x38000000, 0x38000008 and those
 * of which only one half counts. */
#include "PatchScan.h"
#include "string.h"

#define ADDI	0x01	// opcode 14
#define ADDIS	0x02	// opcode 15, and the widescreen floats
#define BLR	0x04
#define ANY	0x08	// the lower half alone counts
#define WORD	0x10	// whole words with other opcodes
#define SMALL	0x20	// 0x00 to 0xFF: PatchScanAsm.S knows this one
#define PIREG	0x40

PatchScanTables PatchScan_Tables;
static u32 Functions[2048 / 32];
u32 PatchScan_Lengths[2048 / 32];

static const struct { u32 word; u8 bit; } First[] =
{
	// PatchTimers(): only these bits count for it: 0xFC00FFFF
	{ 0x3C0009A7, ADDIS }, { 0x3C0009A8, ADDIS }, { 0x3C001CF7, ADDIS }, { 0x3C001CF8, ADDIS },
	{ 0x3C000269, ADDIS }, { 0x3C00026A, ADDIS }, { 0x3C00000A, ADDIS }, { 0x3C000001, ADDIS },
	{ 0x3C00CF20, ADDIS }, { 0x3C00003E, ADDIS }, { 0x3C00001F, ADDIS }, { 0x3C00073E, ADDIS },
	{ 0x3C000C12, ADDIS }, { 0x38000000, ADDI }, { 0x38C00BB8, ADDI },
	// its floats
	{ 0x4D1A7EC8, WORD }, { 0x4DE7BE2C, WORD }, { 0x4C1A7EC8, WORD }, { 0x471E3400, WORD },
	{ 0x32D418DF, WORD }, { 0x37CF204A, WORD }, { 0x37F88D25, WORD },
	// PatchWidescreen()
	{ 0x3F69D89C, ADDIS }, { 0x3F99999A, ADDIS }, { 0x3FA22222, ADDIS }, { 0x3FAAAAAB, ADDIS },
	{ 0x3FADB6DB, ADDIS }, { 0x3FB6DB6E, ADDIS },
	// PatchProcessorInterface(); the other one is PatchScan_PiReg()
	{ 0x80033014, WORD },
	// DoPatches(): SetInterruptMask, __OSDispatchInterrupt, VIConfigure, getTiming, GXInit, __CARDUnlock, OSSleepThread
	{ 0x5480056A, WORD }, { 0x3D00CC00, ADDIS }, { 0x3C608000, ADDIS }, { 0x386500BE, ADDI },
	{ 0x3C600C00, ADDIS }, { 0x38C00008, ADDI }, { 0x4E800020, BLR },
};

static void Add(u32 word, u8 bit)
{
	const u32 h = word ^ word >> 8;
	PatchScan_Low[h & 0xFF] |= bit;
	PatchScan_Op[word >> 26] |= bit;
	if (bit != ANY)
	{
		// There are far fewer than the 64 places behind the last h
		u32 *k = PatchScan_Tables.Key + (h & 0xFF);
		const u32 key = word & 0xFC00FFFF;
		while (*k != 0 && *k != key)
			k++;
		*k = key;
	}
}

void PatchScan_Init(bool Datel)
{
	u32 i;
	memset(PatchScan_Low, SMALL, sizeof(PatchScan_Low));
	memset(PatchScan_Op, ANY, sizeof(PatchScan_Op));
	memset(PatchScan_Tables.Key, 0, sizeof(PatchScan_Tables.Key));
	memset(Functions, 0, sizeof(Functions));
	memset(PatchScan_Lengths, 0, sizeof(PatchScan_Lengths));
	PatchScan_Op[0] |= SMALL;
	for (i = 0; i < sizeof(First) / sizeof(First[0]); i++)
		Add(First[i].word, First[i].bit);
	Add(0x6000, ANY);	// __DVDInterruptHandler
	if (Datel)
		Add(0x7C0903A6, WORD);	// its timer
}

void PatchScan_PiReg(u32 piReg)
{
	Add(0x800D0000 | piReg, PIREG);
}

static inline u32 Hash(const FuncPattern *f)
{
	return ((f->Length >> 2) + f->Loads * 37 + f->Stores * 101 + f->FCalls * 211 + f->Branch * 401 + f->Moves * 809) & 2047;
}

void PatchScan_Add(const FuncPattern *pat, u32 count)
{
	for (; count != 0; count--, pat++)
	{
		const u32 h = Hash(pat);
		const u32 n = pat->Length >> 2 & 2047;	// PatchCodes.h has no length above 6128
		Functions[h >> 5] |= 1U << (h & 31);
		PatchScan_Lengths[n >> 5] |= 1U << (n & 31);
	}
}

bool PatchScan_Known(const FuncPattern *f)
{
	const u32 h = Hash(f);
	return Functions[h >> 5] >> (h & 31) & 1;
}
