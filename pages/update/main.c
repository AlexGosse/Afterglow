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
#include "../ui.h"
#include "../look.h"
#include "../netup.h"
#include "../sound.h"
#include "proto.h"
#define PORT 4500
#define QUIET 45000          /* ms without data before a link counts as dead */
#define STUCK 180            /* s without any progress inside a transfer before going back to the Homebrew Channel */
static GXRModeObj *mode; static void *xfb[2];
static volatile u32 beat; static volatile int busy, done, state; static char ip[16], now[96], word[64];
static int ready(int s,int ev,int ms){ struct pollsd p; int r; p.socket=s; p.events=ev; p.revents=0; r=net_poll(&p,1,ms); return r>0&&(p.revents&(ev|POLLHUP|POLLERR)); }
static int rd(void *c,void *b,int n){ int s=*(int*)c,r; if(!ready(s,POLLIN,QUIET)) return -1; if(n>8192) n=8192; r=net_recv(s,b,n,0); if(r>0) beat=time(NULL); return r; }
static int wr(void *c,const void *b,int n){ int s=*(int*)c,r; if(!ready(s,POLLOUT,QUIET)) return -1; r=net_send(s,b,n>4096?4096:n,0); if(r>0) beat=time(NULL); return r; }
static void saying(const char *p){ const char *q=strrchr(p,'/'); snprintf(now,sizeof now,"%.60s",q?q+1:p); }
static void *server(void *arg){ (void)arg;
	while(!done){ char mask[16],gw[16]; struct sockaddr_in a; int l,fails=0; u32 one=1; state=0;
		if(net_up(ip,mask,gw)<0){ state=2; net_deinit(); sleep(5); continue; }
		l=net_socket(AF_INET,SOCK_STREAM,IPPROTO_IP); memset(&a,0,sizeof a); a.sin_family=AF_INET; a.sin_port=htons(PORT); a.sin_addr.s_addr=htonl(INADDR_ANY);
		if(l>=0) net_setsockopt(l,SOL_SOCKET,SO_REUSEADDR,&one,sizeof one);
		if(l<0||net_bind(l,(struct sockaddr*)&a,sizeof a)<0||net_listen(l,2)<0){ if(l>=0) net_close(l); state=2; net_deinit(); sleep(5); continue; }
		state=1;
		while(!done&&fails<5){ struct sockaddr_in f; u32 fl=sizeof f; int k; Io io={rd,wr,&k,"sd:",word,saying};
			if(!ready(l,POLLIN,2000)) continue;
			k=net_accept(l,(struct sockaddr*)&f,&fl); if(k<0){ fails++; sleep(1); continue; }
			fails=0; beat=time(NULL); busy=1; sound_play(SOUND_PICK); if(serve(&io)) done=1; sound_play(SOUND_BACK); busy=0; now[0]=0; net_close(k); }
		net_close(l); if(!done){ net_deinit(); sleep(2); } }
	return NULL; }
int main(int argc,char **argv){ lwp_t t; int tick=0; char d[128];
	VIDEO_Init(); PAD_Init(); WPAD_Init(); mode=VIDEO_GetPreferredMode(NULL); xfb[0]=MEM_K0_TO_K1(SYS_AllocateFramebuffer(mode)); xfb[1]=MEM_K0_TO_K1(SYS_AllocateFramebuffer(mode));
	VIDEO_Configure(mode); VIDEO_ClearFrameBuffer(mode,xfb[0],COLOR_BLACK); VIDEO_ClearFrameBuffer(mode,xfb[1],COLOR_BLACK); VIDEO_SetNextFramebuffer(xfb[0]); VIDEO_SetBlack(FALSE); VIDEO_Flush(); VIDEO_WaitVSync(); look_init(mode,xfb[0],xfb[1]);
	if(argc>1&&argv[1]) snprintf(word,sizeof word,"%s",argv[1]);
	/* only the SD card is opened, never a USB drive */
	if(!word[0]||!fatMountSimple("sd",&__io_wiisd)){ ui_page("Update from PC",word[0]?"The SD card could not be opened":"No access word was given","Going back to the menu.","",2); look_layer(); for(tick=0;tick<300;tick++) look_frame(0,1,0,0,0); look_stop(); return 0; }
	sound_open(); sound_music();
	beat=time(NULL); if(LWP_CreateThread(&t,server,NULL,NULL,64*1024,60)<0) return 0;
	for(;;){ u32 any=0; int i; PAD_ScanPads(); WPAD_ScanPads(); for(i=0;i<4;i++) any|=PAD_ButtonsHeld(i)|WPAD_ButtonsHeld(i);
		/* a transfer keeps the screen on, and gets every second picture's time */
		if(busy&&tick%2) VIDEO_WaitVSync();
		else if(!look_frame(any!=0,busy||state!=1,0,0,0)&&!busy&&((PAD_ButtonsDown(0)&PAD_BUTTON_START)||(WPAD_ButtonsDown(0)&WPAD_BUTTON_HOME))) done=1;
		if(!busy&&((PAD_ButtonsDown(0)&PAD_BUTTON_Y)||(WPAD_ButtonsDown(0)&WPAD_BUTTON_1))) sound_toggle();
		if(done&&!busy) break;
		if(busy&&time(NULL)-beat>STUCK) break;
		if(tick++%30==0){ snprintf(d,sizeof d,now[0]?"Receiving %s":"Waiting for your PC at %s",now[0]?now:ip);
			ui_page("Update from PC",state==1?(busy?"Your PC is connected":"Ready"):state==2?"No Wi-Fi, trying again":"Connecting...",state==1?d:"This can take a few seconds.",busy?"Please leave the Wii on.":"Start or HOME  Go back      Y or 1  Music",state); look_layer(); } }
	look_stop();
	/* finish the network thread first, so its port is closed before the next program starts */
	if(!busy){ LWP_JoinThread(t,NULL); net_deinit(); fatUnmount("sd"); }
	return 0; }
