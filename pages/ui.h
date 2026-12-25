#ifndef UI_H
#define UI_H
#define W 640
#define H 480
#define LIST_ROWS 7
#define MAX_ROWS 28
enum { PAGE_MAIN, PAGE_LIST, PAGE_KEYS };
extern unsigned char fb[H][W][4]; /* red, green, blue, cover */
typedef struct { char name[34], info[28]; int bars, saved; } Row;
typedef struct { int page, sel, online, state; char status[64], detail[96], note[96]; int note_bad;
	Row rows[MAX_ROWS]; int nrows, top;           /* list of networks */
	char title[64], typed[72]; int layer;         /* keyboard: 0 small, 1 capital, 2 signs */
	int pointer, px, py; } View;
/* state: 0 connecting, 1 connected, 2 failed */
void ui_draw(const View *v);
char ui_key(int layer,int row,int col);           /* 0 for the bottom row: capitals, signs, space, delete, done */
void ui_page(const char *title,const char *status,const char *detail,const char *foot,int st);
void ui_word(void); void ui_hand(void);            /* returns the width */
int ui_hit(int page,int x,int y);                 /* what is at this point, or -1 */
#endif
