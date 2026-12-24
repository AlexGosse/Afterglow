/* SD card receiver: started from the Homebrew Channel over the network, with the access word as its argument. */
#include <gccore.h>
#include <network.h>
#include <fat.h>
#include <sdcard/wiisd_io.h>
#include <wiiuse/wpad.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <errno.h>
#include "ui.h"
#include "proto.h"
#define PORT 4500
#define QUIET 45000          /* ms without data before a link counts as dead */
#define STUCK 180            /* s without any progress inside a transfer before going back to the Homebrew Channel */
static GXRModeObj *mode; static void *xfb[2]; static int cur;
static volatile u32 beat; static volatile int busy, done, state; static char ip[16], now[96], word[64];
static u8 clip(int v){ return v<0?0:v>255?255:v; }
static void present(void){ int x,y,st=VIDEO_PadFramebufferWidth(mode->fbWidth)/2; u32 *base=xfb[cur^1]; int rows=mode->xfbHeight<H?mode->xfbHeight:H;
	for(y=0;y<rows;y++) for(x=0;x<W;x+=2){ const u8 *a=fb[y][x],*b=fb[y][x+1]; int r=a[0]+b[0],g=a[1]+b[1],l=a[2]+b[2];
		u8 y1=16+(66*a[0]+129*a[1]+25*a[2])/256,y2=16+(66*b[0]+129*b[1]+25*b[2])/256; u8 cb=clip(128+(-38*r-74*g+112*l)/512),cr=clip(128+(112*r-94*g-18*l)/512);
		base[y*st+x/2]=(y1<<24)|(cb<<16)|(y2<<8)|cr; }
	cur^=1; DCFlushRange(xfb[cur],VIDEO_GetFrameBufferSize(mode)); VIDEO_SetNextFramebuffer(xfb[cur]); VIDEO_Flush(); }
static int ready(int s,int ev,int ms){ struct pollsd p; int r; p.socket=s; p.events=ev; p.revents=0; r=net_poll(&p,1,ms); return r>0&&(p.revents&(ev|POLLHUP|POLLERR)); }
static int rd(void *c,void *b,int n){ int s=*(int*)c,r; if(!ready(s,POLLIN,QUIET)) return -1; if(n>8192) n=8192; r=net_recv(s,b,n,0); if(r>0) beat=time(NULL); return r; }
static int wr(void *c,const void *b,int n){ int s=*(int*)c,r; if(!ready(s,POLLOUT,QUIET)) return -1; r=net_send(s,b,n>4096?4096:n,0); if(r>0) beat=time(NULL); return r; }
static void saying(const char *p){ const char *q=strrchr(p,'/'); snprintf(now,sizeof now,"%.60s",q?q+1:p); }
static void *server(void *arg){ (void)arg;
	while(!done){ char mask[16],gw[16]; struct sockaddr_in a; int l,fails=0; u32 one=1; state=0;
		if(if_config(ip,mask,gw,true,20)<0){ state=2; net_deinit(); sleep(5); continue; }
		l=net_socket(AF_INET,SOCK_STREAM,IPPROTO_IP); memset(&a,0,sizeof a); a.sin_family=AF_INET; a.sin_port=htons(PORT); a.sin_addr.s_addr=htonl(INADDR_ANY);
		if(l>=0) net_setsockopt(l,SOL_SOCKET,SO_REUSEADDR,&one,sizeof one);
		if(l<0||net_bind(l,(struct sockaddr*)&a,sizeof a)<0||net_listen(l,2)<0){ if(l>=0) net_close(l); state=2; net_deinit(); sleep(5); continue; }
		state=1;
		while(!done&&fails<5){ struct sockaddr_in f; u32 fl=sizeof f; int k; Io io={rd,wr,&k,"sd:",word,saying};
			if(!ready(l,POLLIN,2000)) continue;
			k=net_accept(l,(struct sockaddr*)&f,&fl); if(k<0){ fails++; sleep(1); continue; }
			fails=0; beat=time(NULL); busy=1; if(serve(&io)) done=1; busy=0; now[0]=0; net_close(k); }
		net_close(l); if(!done){ net_deinit(); sleep(2); } }
	return NULL; }
int main(int argc,char **argv){ lwp_t t; int tick=0; char d[128];
	VIDEO_Init(); PAD_Init(); WPAD_Init(); mode=VIDEO_GetPreferredMode(NULL); xfb[0]=MEM_K0_TO_K1(SYS_AllocateFramebuffer(mode)); xfb[1]=MEM_K0_TO_K1(SYS_AllocateFramebuffer(mode));
	VIDEO_Configure(mode); VIDEO_ClearFrameBuffer(mode,xfb[0],COLOR_BLACK); VIDEO_ClearFrameBuffer(mode,xfb[1],COLOR_BLACK); VIDEO_SetNextFramebuffer(xfb[0]); VIDEO_SetBlack(FALSE); VIDEO_Flush(); VIDEO_WaitVSync();
	if(argc>1&&argv[1]) snprintf(word,sizeof word,"%s",argv[1]);
	/* only the SD card is opened, never a USB drive */
	if(!word[0]||!fatMountSimple("sd",&__io_wiisd)){ ui_page("Update from PC",word[0]?"The SD card could not be opened":"No access word was given","Going back to the menu.","",2); present(); sleep(5); return 0; }
	beat=time(NULL); if(LWP_CreateThread(&t,server,NULL,NULL,64*1024,60)<0) return 0;
	for(;;){ PAD_ScanPads(); WPAD_ScanPads();
		if(!busy&&((PAD_ButtonsDown(0)&PAD_BUTTON_START)||(WPAD_ButtonsDown(0)&WPAD_BUTTON_HOME))) done=1;
		if(done&&!busy) break;
		if(busy&&time(NULL)-beat>STUCK) break;
		if(tick++%30==0){ snprintf(d,sizeof d,now[0]?"Receiving %s":"Waiting for your PC at %s",now[0]?now:ip);
			ui_page("Update from PC",state==1?(busy?"Your PC is connected":"Ready"):state==2?"No Wi-Fi, trying again":"Connecting...",state==1?d:"This can take a few seconds.",busy?"Please leave the Wii on.":"Start or HOME  Go back",state); present(); }
		VIDEO_WaitVSync(); }
	/* finish the network thread first, so its port is closed before the next program starts */
	if(!busy){ LWP_JoinThread(t,NULL); net_deinit(); fatUnmount("sd"); }
	return 0; }
