/* Draws the pages into a see-through picture (no Wii code, so it can be tested on a PC). look.c puts it over the sky. */
#include <string.h>
#include "ui.h"
#include "saver.h"
#include "font.h"
unsigned char fb[H][W][4];
typedef struct { unsigned char r, g, b; } C;
static const C CREAM={255,244,226}, SOFT={222,198,212}, CARD={26,12,48}, HOT={255,134,88}, PINK={206,42,124}, RIM={255,214,236}, INK={30,14,42},
	GOOD={120,214,150}, BAD={255,150,130}, WAIT={250,200,100};
/* red, green, blue and how much of the sky it covers */
static void px(int x,int y,C c,int a){ if(x<0||y<0||x>=W||y>=H||a<=0) return; if(a>255)a=255;
	unsigned char *p=fb[y][x]; int all=a+p[3]*(255-a)/255; if(!all) return;
	p[0]+=(c.r-p[0])*a/all; p[1]+=(c.g-p[1])*a/all; p[2]+=(c.b-p[2])*a/all; p[3]=all; }
/* rounded box with 4x4 smoothed corners */
static void fill(int x,int y,int w,int h,int r,C c,int a,int rim){ int i,j,u,v;
	for(j=0;j<h;j++) for(i=0;i<w;i++){ int cx=i<r?r:(i>=w-r?w-r:-1), cy=j<r?r:(j>=h-r?h-r:-1), n=16, in=16; C k=c;
		if(cx>=0&&cy>=0){ n=in=0; for(u=0;u<4;u++) for(v=0;v<4;v++){ int dx=(i-cx)*8+2*u+1, dy=(j-cy)*8+2*v+1, d=dx*dx+dy*dy; if(d<=64*r*r) n++; if(d<=64*(r-1)*(r-1)) in++; } }
		else if(!i||!j||i==w-1||j==h-1) in=0;
		if(c.r==HOT.r&&c.b==HOT.b&&rim){ int t=(i*256/w*2+j*256/h)/3; k.r+=(PINK.r-HOT.r)*t/256; k.g+=(PINK.g-HOT.g)*t/256; k.b+=(PINK.b-HOT.b)*t/256; }
		px(x+i,y+j,k,a*n/16); if(rim) px(x+i,y+j,RIM,rim*(n-in)/16); } }
static void box(int x,int y,int w,int h,int r,C c,int a){ fill(x,y,w,h,r,c,a,0); }
/* smoked glass, or the sunset when picked */
static void card(int x,int y,int w,int h,int r,int on){ fill(x,y,w,h,r,on?HOT:CARD,on?255:150,on?200:60); }
static int text(int x,int y,const char *s,int size,C c,int draw){
	const Glyph *g=size==44?g44:size==23?g23:g18; const unsigned char *al=size==44?a44:size==23?a23:a18; int i,j;
	for(;*s;s++){ int ch=(unsigned char)*s; if(ch<32||ch>126) ch='?'; const Glyph *q=&g[ch-32]; const unsigned char *p=al+q->off_lo+((unsigned)q->off_hi<<16);
		if(draw) for(j=0;j<q->h;j++) for(i=0;i<q->w;i++) px(x+q->x+i,y+q->y+j,c,p[j*q->w+i]);
		x+=q->adv; } return x; }
static void right(int x,int y,const char *s,int size,C c){ text(x-text(0,0,s,size,c,0),y,s,size,c,1); }
static int width(const char *s,int size){ return text(0,0,s,size,CREAM,0); }
/* the end of a long text, so that what was typed last stays visible */
static const char *tail(const char *s,int size,int w){ while(*s&&width(s,size)>w) s++; return s; }
static void bars(int x,int y,int n,C c){ int i; for(i=0;i<4;i++) box(x+i*7,y+15-4*i,5,6+4*i,1,c,i<n?255:70); }

static void main_page(const View *v){
	static const char *rows[4]={"Set up Wi-Fi","Test the connection","Share files with your PC","Online play"};
	static const char *help[4]={"Pick a network and type its password.",
		"Checks that this Wii can reach the internet.",
		"Opens the SD card to your PC. Hold A on controller 1 to stop.",
		"Uses the Wiimmfi fan servers for Mario Kart Wii and Brawl."};
	int i; C st=v->state==1?GOOD:v->state==2?BAD:WAIT;
	text(44,34,"Wi-Fi",44,CREAM,1);
	card(40,98,560,78,16,0); box(60,114,14,14,7,st,255);
	text(86,108,v->status,23,CREAM,1); text(60,142,v->detail,18,SOFT,1);
	for(i=0;i<4;i++){ int y=190+i*50, on=i==v->sel; card(40,y,560,44,14,on);
		text(60,y+8,rows[i],23,CREAM,1);
		if(i==3) right(580,y+8,v->online<0?"Not set up":v->online?"On":"Off",23,on?CREAM:SOFT); }
	text(44,398,v->note[0]?v->note:help[v->sel],18,v->note[0]?(v->note_bad?BAD:GOOD):SOFT,1);
	text(44,426,"A  Choose      Y or 1  Music      B  Back to games",18,CREAM,1); }

static void list_page(const View *v){ int i;
	text(44,34,"Pick a network",44,CREAM,1);
	for(i=0;i<LIST_ROWS&&v->top+i<v->nrows;i++){ const Row *r=&v->rows[v->top+i]; int y=98+i*42, on=v->top+i==v->sel;
		card(40,y,560,37,12,on);
		text(60,y+5,r->name,23,CREAM,1);
		if(r->bars) bars(556,y+8,r->bars,CREAM);
		right(r->bars?544:580,y+8,r->info,18,on?CREAM:SOFT); }
	if(v->top>0) right(600,72,"more above",18,SOFT);
	if(v->top+LIST_ROWS<v->nrows) right(600,398,"more below",18,SOFT);
	if(v->note[0]) text(44,398,v->note,18,v->note_bad?BAD:GOOD,1);
	text(44,426,v->sel<v->nrows&&v->rows[v->sel].saved?"A  Connect     X or 1  New password     B  Back":"A  Choose      B  Back",18,CREAM,1); }

static const char *const KEYS[3][4]={{"1234567890","qwertyuiop","asdfghjkl-","zxcvbnm._@"},{"1234567890","QWERTYUIOP","ASDFGHJKL-","ZXCVBNM._@"},
	{"!@#$%^&*()","-_=+[]{}\\|",";:'\",.<>/?","`~        "}};
static const struct { short x,w; } SPECIAL[5]={{40,108},{153,108},{266,108},{379,108},{492,108}};
char ui_key(int layer,int row,int col){ return row<4?KEYS[layer][row][col]:0; }
int ui_hit(int page,int x,int y){
	if(page==PAGE_MAIN){ for(int i=0;i<4;i++) if(x>=40&&x<600&&y>=190+i*50&&y<234+i*50) return i; }
	if(page==PAGE_LIST){ for(int i=0;i<LIST_ROWS;i++) if(x>=40&&x<600&&y>=98+i*42&&y<135+i*42) return i; }
	if(page==PAGE_KEYS&&x>=40&&x<604&&y>=190&&y<390){ int r=(y-190)/40; if(r<4) return r*10+(x-40>=560?9:(x-40)*10/564);
		for(int i=0;i<5;i++) if(x>=SPECIAL[i].x&&x<SPECIAL[i].x+SPECIAL[i].w) return 40+i; }
	return -1; }

static void keys_page(const View *v){ int r,c; char one[2]="";
	text(44,34,v->title,23,CREAM,1); text(44,66,v->detail,18,SOFT,1);
	card(40,98,560,48,14,0); text(56,107,tail(v->typed,23,520),23,CREAM,1);
	{ int x=56+width(tail(v->typed,23,520),23)+2; box(x,107,2,30,0,HOT,255); }
	text(44,154,v->note,18,v->note_bad?BAD:SOFT,1);
	for(r=0;r<4;r++) for(c=0;c<10;c++){ int x=40+c*564/10,y=190+r*40,on=v->sel==r*10+c; one[0]=KEYS[v->layer][r][c];
		card(x,y,51,35,10,on); if(one[0]!=' ') text(x+25-width(one,23)/2,y+4,one,23,CREAM,1); }
	{ const char *n[5]={v->layer==1?"abc":"ABC",v->layer==2?"abc":"#+=","Space","Delete","Done"};
	for(c=0;c<5;c++){ int on=v->sel==40+c; card(SPECIAL[c].x,350,SPECIAL[c].w,35,10,on);
		text(SPECIAL[c].x+SPECIAL[c].w/2-width(n[c],18)/2,357,n[c],18,CREAM,1); } }
	text(44,398,"A  Type     B  Delete     Start or +  Done",18,CREAM,1);
	text(44,426,"Z or Home  Go back",18,CREAM,1); }

void ui_draw(const View *v){
	memset(fb,0,sizeof fb);
	if(v->page==PAGE_LIST) list_page(v); else if(v->page==PAGE_KEYS) keys_page(v); else main_page(v); }
/* title and state only, for the Update screen */
void ui_page(const char *title,const char *status,const char *detail,const char *foot,int st){
	memset(fb,0,sizeof fb); text(44,34,title,44,CREAM,1); card(40,98,560,78,16,0);
	box(60,114,14,14,7,st==1?GOOD:st==2?BAD:WAIT,255); text(86,108,status,23,CREAM,1); text(60,142,detail,18,SOFT,1); text(44,426,foot,18,CREAM,1); }
/* small pictures in the upper left corner of fb */
void ui_word(void){ int x,y; memset(fb,0,sizeof fb); /* the logo of the resting screen, white: look.c gives it its color */
	for(y=0;y<SAVER_H;y++) for(x=0;x<SAVER_W;x++){ unsigned char *p=fb[y][x]; p[0]=p[1]=p[2]=255; p[3]=saver[y][x]; } }
void ui_hand(void){ memset(fb,0,sizeof fb); box(1,1,14,14,7,INK,255); box(3,3,10,10,5,CREAM,255); }
