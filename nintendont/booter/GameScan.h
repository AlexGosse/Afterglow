/* The searches in GameScan.S. */
#ifndef GAMESCAN_H
#define GAMESCAN_H
#include <gctypes.h>
#ifdef __cplusplus
extern "C" {
#endif
const void *GameScan_Two(const void *p, const void *end, u32 a, u32 b);
const void *GameScan_Four(const void *p, const void *end, u32 a, u32 b, u32 c, u32 d);
const void *GameScan_Mask(const void *p, const void *end, u32 mask, u32 value);
const u32 *GameScan_Home(const u32 *p, const u32 *end);
const u8 *GameScan_Filter(const u8 *p, const u8 *end);
int GameScan_Pad(const u32 *p, const u32 *end);
#ifdef __cplusplus
}
#endif
#endif
