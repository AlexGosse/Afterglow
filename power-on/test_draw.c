#include <stdio.h>
#include "ui.h"
unsigned char ui_fb[640*480*2]; void ui_flush(int y,int h){if(y<0||y+h>480)*(volatile int*)0=0;} void ui_vsync(void){}
static void save(const char*n){FILE*f=fopen(n,"wb");fwrite(ui_fb,1,sizeof ui_fb,f);fclose(f);}
int main(){char n[64];ui_draw_all(0);save("f0.yuv");for(int i=0;i<3;i++){ui_change(i,i+1);sprintf(n,"f%d.yuv",i+1);save(n);}
ui_change(3,0);ui_caption(0);save("back.yuv");ui_fade_out();save("fade.yuv");return 0;}
