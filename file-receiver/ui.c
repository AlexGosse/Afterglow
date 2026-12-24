/* Draws the Wi-Fi page into a plain RGB buffer (no Wii code, so it can be tested on a PC). */
#include <string.h>
#include "ui.h"
#include "font.h"
unsigned char fb[H][W][3];
typedef struct { unsigned char r, g, b; } C;
static const C CREAM={255,244,226}, SOFT={222,198,212}, CARD={72,44,96}, HOT={255,138,92}, INK={30,14,42},
	GOOD={120,214,150}, BAD={255,150,130}, WAIT={250,200,100};
static void px(int x,int y,C c,int a){ if(x<0||y<0||x>=W||y>=H||a<=0) return; if(a>255)a=255;
	unsigned char *p=fb[y][x]; p[0]+=(c.r-p[0])*a/255; p[1]+=(c.g-p[1])*a/255; p[2]+=(c.b-p[2])*a/255; }
static void background(void){
	static const int s[4][4]={{0,18,10,34},{216,44,20,66},{384,86,34,82},{479,120,50,80}}; int x,y,i,k;
	for(y=0;y<H;y++){ for(i=0;i<2&&y>s[i+1][0];i++); int d=s[i+1][0]-s[i][0],t=y-s[i][0]; unsigned char c[3];
		for(k=0;k<3;k++) c[k]=s[i][k+1]+(s[i+1][k+1]-s[i][k+1])*t/d;
		for(x=0;x<W;x++) memcpy(fb[y][x],c,3); } }
/* rounded box with 4x4 smoothed corners */
static void box(int x,int y,int w,int h,int r,C c,int a){ int i,j,u,v;
	for(j=0;j<h;j++) for(i=0;i<w;i++){ int cx=i<r?r:(i>=w-r?w-r:-1), cy=j<r?r:(j>=h-r?h-r:-1), n=16;
		if(cx>=0&&cy>=0){ n=0; for(u=0;u<4;u++) for(v=0;v<4;v++){ int dx=(i-cx)*8+2*u+1, dy=(j-cy)*8+2*v+1; if(dx*dx+dy*dy<=64*r*r) n++; } }
		px(x+i,y+j,c,a*n/16); } }
static int text(int x,int y,const char *s,int size,C c,int draw){
	const Glyph *g=size==44?g44:size==23?g23:g18; const unsigned char *al=size==44?a44:size==23?a23:a18; int i,j;
	for(;*s;s++){ int ch=(unsigned char)*s; if(ch<32||ch>126) ch='?'; const Glyph *q=&g[ch-32]; const unsigned char *p=al+q->off_lo+((unsigned)q->off_hi<<16);
		if(draw) for(j=0;j<q->h;j++) for(i=0;i<q->w;i++) px(x+q->x+i,y+q->y+j,c,p[j*q->w+i]);
		x+=q->adv; } return x; }
static void right(int x,int y,const char *s,int size,C c){ text(x-text(0,0,s,size,c,0),y,s,size,c,1); }
void ui_draw(const View *v){
	static const char *rows[4]={"Test the connection","Share files with your PC","Online play","Internet settings"};
	static const char *help[4]={"Checks that this Wii can reach the internet.",
		"Opens the SD card to your PC. Hold A on controller 1 to stop.",
		"Uses the Wiimmfi fan servers for Mario Kart Wii and Brawl.",
		"Opens the Wii's own settings to change network or password."};
	int i; C st=v->state==1?GOOD:v->state==2?BAD:WAIT;
	background(); text(44,34,"Wi-Fi",44,CREAM,1);
	box(40,98,560,78,16,CARD,235); box(60,114,14,14,7,st,255);
	text(86,108,v->status,23,CREAM,1); text(60,142,v->detail,18,SOFT,1);
	for(i=0;i<4;i++){ int y=190+i*50, on=i==v->sel; box(40,y,560,44,14,on?HOT:CARD,on?255:190);
		text(60,y+8,rows[i],23,on?INK:CREAM,1);
		if(i==2) right(580,y+8,v->online<0?"Not set up":v->online?"On":"Off",23,on?INK:SOFT); }
	text(44,398,v->note[0]?v->note:help[v->sel],18,v->note[0]?(v->note_bad?BAD:GOOD):SOFT,1);
	text(44,426,"A  Choose      B  Back to games",18,CREAM,1); }
void ui_page(const char *title,const char *status,const char *detail,const char *foot,int st){
	background(); text(44,34,title,44,CREAM,1); box(40,98,560,78,16,CARD,235);
	box(60,114,14,14,7,st==1?GOOD:st==2?BAD:WAIT,255); text(86,108,status,23,CREAM,1); text(60,142,detail,18,SOFT,1); text(44,426,foot,18,CREAM,1); }
