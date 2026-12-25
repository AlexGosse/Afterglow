#ifndef LOOK_H
#define LOOK_H
/* Shows a page over the moving evening sky, and rests the screen when nobody touches the controllers. */
#include <gccore.h>
extern int look_dx, look_dy;                      /* where the layout is now; take it off a pointer's position */
void look_init(GXRModeObj *mode, void *first, void *second);
void look_layer(void);                            /* takes over fb, the page as ui.c drew it */
/* One picture, up to the next one. busy keeps the screen on. Returns 1 when this input only woke the screen. */
int look_frame(int input, int busy, int pointer, int x, int y);
void look_stop(void);                             /* before another program starts */
#endif
