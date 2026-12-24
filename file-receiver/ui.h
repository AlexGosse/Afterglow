#ifndef UI_H
#define UI_H
#define W 640
#define H 480
extern unsigned char fb[H][W][3];
typedef struct { int sel, online, state; char status[64], detail[96], note[96]; int note_bad; } View;
/* state: 0 connecting, 1 connected, 2 failed */
void ui_draw(const View *v);
void ui_page(const char *title,const char *status,const char *detail,const char *foot,int st);
#endif
