#ifndef SCREEN_H
#define SCREEN_H
#include "../ui.h"
#include "link.h"
enum { S_LOGIN, S_CHAT, S_KEYS, S_INSTALL, S_ACCOUNT, S_QR };
#define WISH 240
#define IDEAS 3
typedef struct {
	int page, sel, scroll;                /* scroll: lines up from the end */
	int layer; char typed[WISH + 1];
	int pointer, px, py, tick;
	char note[96]; int note_bad;
} Screen;
extern const char *const ideas[IDEAS];
void screen_draw(const Screen *s, const Link *l);
int screen_hit(const Screen *s, const Link *l, int x, int y); /* what the pointer is on, or -1 */
int screen_scroll_max(void);
#endif
