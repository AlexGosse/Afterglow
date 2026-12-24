/* Drawing, free of hardware access so the same code can be checked on a PC. */
#ifndef UI_H
#define UI_H
enum { CAP_AUTOSTART = 4, CAP_NO_ORIGINAL, CAP_NO_SD, CAP_FAILED };
extern unsigned char ui_fb[640 * 480 * 2];
void ui_draw_all(int sel);
void ui_change(int from, int to);	/* animated highlight move */
void ui_caption(int n);
void ui_fade_out(void);
void ui_black(void);
void ui_circle(int step);	/* small loading circle on the black screen */
/* supplied by the platform */
void ui_flush(int y, int h);
void ui_vsync(void);
#endif
