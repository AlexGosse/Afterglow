/* SPDX-License-Identifier: GPL-2.0-or-later */
#pragma once
#if defined(HW_RVL) && defined(__powerpc__) && !defined(AFTERGLOW_PORTABLE)
#define AG_VBA_PPC
#include "vba/common/Types.h"
extern "C" {
void ag_blip_pcm(unsigned time, const short *impulses, int delta, long *buffer);
void ag_blip_square(unsigned edges, unsigned span, unsigned cycle, unsigned time,
                    const short *impulses, int delta, long *buffer);
int ag_blip_wave(const unsigned char *wave, unsigned state, unsigned count, unsigned time,
                 unsigned step, const short *impulses, int gain, long *buffer);
unsigned ag_blip_noise(unsigned bits, unsigned taps, unsigned count, unsigned time,
                       unsigned step, const short *impulses, int delta, long *buffer);
void ag_gba_map(u16 *map);
void ag_gba_pads(const u32 *pad, u32 *held);
void ag_gba_clear(u32 *line);
void ag_gba_blank(u32 *line);
void ag_gba_window_x(bool *visible, u16 bounds);
void ag_gba_window_y(bool *active0, bool *active1, u16 vcount, u16 bounds0, u16 bounds1);
void ag_gba_line(u16 *dest, const u32 *line, const u16 *map);
u32 ag_gba_dma_words(u8 *dest, const u8 *src, u32 count, u32 step);
u32 ag_gba_dma_halves(u8 *dest, const u8 *src, u32 count, u32 step);
struct AgGbPalette {
    u8 *levels, *order, *darkness;
    bool *had;
    float *bright, *dark;
    const float *brightness;
    const u16 *source;
    u16 *dest;
    const float *components;
};
void ag_gb_palette(const AgGbPalette *state, u8 value, unsigned flags);
struct AgGbLine {
    u16 *line, *tags;
    const u16 *palette, *filter;
    const u8 *bank, *ticks, *scx, *scy, *bgp, *superRow, *invert;
    void (*changePalette)(u8, bool);
    u8 *previous;
    u32 mode, y, lcdc, layers;
    int *wy, *windowLine;
    u32 oldWy, wx;
    const u16 *windowColors;
};
void ag_gb_render(const AgGbLine *state);
typedef void (*AgGbTile)(int, int, int, int, int, int, int);
void ag_gb_objects(u8 *ticks, const u8 *oam, int lcdc, int y, int speed, AgGbTile draw);
void ag_gb_latch_oam(u8 *latch, const u8 *oam);
void ag_gb_window_ticks(u8 *ticks, unsigned x, unsigned delay);
struct AgGbColors {
    const u16 *palette, *filter;
    const u8 *oam, *superRow;
};
void ag_gb_sprite(u16 *line, u16 *tags, const u8 *bank, int x, u32 tileRow,
                  u32 flags, int number, const AgGbColors *colors);
void ag_gb_line(u16 *dest, const u16 *line, const u16 *map, int skip);
void ag_sgb_fill(u16 *dest, int stride, u16 color);
void ag_sgb_transfer(u8 *dest, const u8 *page8, const u8 *page9, u32 lcdc);
void ag_sgb_border(u16 *dest, const u8 *tiles, const u8 *patterns, const u16 *palette, const u16 *map);
void ag_sgb_attributes(u8 *dest, const u8 *src);
void ag_gba_sprites(u32 *line, const u8 *oam, const u8 *vram, const u8 *palette,
                    int *budget, u32 display, u32 mosaic, u32 vcount);
void ag_gba_objwin(u32 *line, const u8 *oam, const u8 *vram, const u8 *palette,
                   int *budget, u32 display, u32 mosaic, u32 vcount);
void ag_gba_text(u16 control, u16 hofs, u16 vofs, u32 *line, const u8 *vram,
                 const u8 *palette, u16 vcount, u16 mosaic);
void ag_gba_tile8(const u16 *entry, int y, const u8 *tiles, u16 *palette, u32 priority, u32 *dest);
void ag_gba_tile4(const u16 *entry, int y, const u8 *tiles, u16 *palette, u32 priority, u32 *dest);
void ag_gba_affine(u32 *line, const u8 *video, const u8 *palette, int *x, int *y,
                   int changed, const u16 *registers, int mode);
void ag_gba_mix(u32 *dest, const u32 *bg, const u32 *sprites, u32 background,
                u32 blendControl, int alphaA, int alphaB, int brightness);
void ag_gba_mix_fx(u32 *dest, const u32 *bg, const u32 *sprites, u32 background,
                   u32 blendControl, int alphaA, int alphaB, int brightness);
struct AgGbaWindows {
    const bool *win0, *win1;
    const u32 *obj;
    u32 active0, active1, mask0, mask1, outside, objMask;
    int brightness;
};
void ag_gba_mix_windows(u32 *dest, const u32 *bg, const u32 *sprites, u32 background,
                        u32 blendControl, int alphaA, int alphaB, const AgGbaWindows *windows);
// Tile compositor uses a table of four background pointers in BG number order.
void ag_gba_tiled0_plain(u32 *, const u32 *const *, const u32 *, u32, u32, u32, u32, u32);
#define AG_GBA_TILED(mode) \
void ag_gba_tiled##mode(u32 *, const u32 *const *, const u32 *, u32, u32, int, int, int); \
void ag_gba_tiled##mode##_fx(u32 *, const u32 *const *, const u32 *, u32, u32, int, int, int); \
void ag_gba_tiled##mode##_windows(u32 *, const u32 *const *, const u32 *, u32, u32, int, int, const AgGbaWindows *);
AG_GBA_TILED(0)
AG_GBA_TILED(1)
AG_GBA_TILED(2)
#undef AG_GBA_TILED
}
#endif
