/* PC test: test <folder with the .agsnd files> <music.agband> <intro.agband> */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <assert.h>
#include "agsound.h"
#include "agband.h"
static unsigned char *rd(const char *d,const char *n,unsigned *s){char p[512];snprintf(p,512,"%s%s",d,n);FILE*f=fopen(p,"rb");assert(f);fseek(f,0,2);*s=ftell(f);rewind(f);unsigned char*b=malloc(*s);assert(fread(b,1,*s,f)==*s);fclose(f);return b;}
int main(int c,char**v){unsigned ms,es;static short o[128000*2];char t[64];int i;(void)c;unsigned char*m=rd(v[2],"",&ms);
 AgSound_ReadSettings("",0);AgSound_WriteSettings(t,64);assert(!strcmp(t,"music=50\neffects=80\n"));AgSound_ReadSettings("effects=0",9);AgSound_WriteSettings(t,64);assert(!strcmp(t,"music=50\neffects=0\n"));AgSound_ReadSettings("music=x\neffects=999",19);AgSound_WriteSettings(t,64);assert(!strcmp(t,"music=50\neffects=100\n"));
 for(i=0;i<200;i++){unsigned cut=(unsigned)(rand()/(double)RAND_MAX*(ms-1));unsigned char*x=malloc(cut?cut:1);memcpy(x,m,cut);assert(!AgSound_Music(x,cut,0));free(x);} /* cut short: refused */
 for(i=0;i<400;i++){unsigned char*x=malloc(ms);memcpy(x,m,ms);x[rand()%3000]^=1<<rand()%8;if(AgBand_Open(x,ms))for(int k=0;k<20;k++){AgBand_Seek(k,k*190000);AgBand_Render(o,3200);}free(x);} /* a flipped bit in the tables: refused or harmless */
 assert(AgSound_Music(m,ms,2000));AgSound_Mix(o,64000);AgSound_Mix(o,64000);for(i=es=0;i<128000;i++)if(abs(o[i])>(int)es)es=abs(o[i]);assert(es>1000);AgSound_MusicLevel(0,100);AgSound_Mix(o,6400);assert(!o[12798]);
 const char*n[]={"move","pick","back","error","wake","start"};for(i=0;i<6;i++){char f[32];sprintf(f,"/%s.agsnd",n[i]);unsigned char*e=rd(v[1],f,&es);assert(AgSound_Effect(e,es));assert(!AgSound_Effect(e,es-1));}
 AgSound_Mix(o,64000);assert(!o[127998]);AgSound_Stop();
 /* the intro */ {unsigned is;unsigned char*x=rd(v[3],"",&is),*y;static short p[128000*2];int k,most;
 for(i=0;i<300;i++){unsigned cut=rand()%is;y=malloc(cut?cut:1);memcpy(y,x,cut);assert(!AgSound_Intro(y,cut));free(y);}
 for(i=0;i<300;i++){y=malloc(is);memcpy(y,x,is);y[rand()%2400]^=1<<rand()%8;if(AgBand_Intro(y,is)){AgBand_Render(o,3200);AgBand_Land();AgBand_Render(o,3200);}free(y);} /* a flipped bit */
 for(k=0;k<5;k++){	/* landed never, at once, twice, after the landing, and after the other file came */
  AgSound_Volumes(100,0);AgSound_Start();assert(AgSound_Intro(x,is));assert(!AgSound_Intro(x,is));
  if(k==1||k==2)AgSound_IntroLand();if(k==2)AgSound_IntroLand();AgSound_Mix(o,64000);if(k==3)AgSound_IntroLand();
  assert(!AgSound_Music(m,ms/2,0));assert(AgSound_Music(m,ms,0));assert(!AgSound_Music(m,ms,0));if(k==4)AgSound_IntroLand();
  AgSound_Mix(o,128000);AgSound_Mix(p,128000);AgSound_Mix(o,128000);for(i=most=0;i<256000;i++)if(abs(o[i])>most)most=abs(o[i]);assert(most>1000);AgSound_Stop();}
 AgSound_Volumes(0,0);AgSound_Start();assert(AgSound_Intro(x,is));AgSound_Mix(o,64000);for(i=0;i<128000;i++)assert(!o[i]); /* music off: silent, and it waits */
 AgSound_IntroLand();AgSound_Volumes(50,0);AgSound_Mix(o,64000);for(i=most=0;i<128000;i++)if(abs(o[i])>most)most=abs(o[i]);assert(most>1000);AgSound_MusicLevel(0,3000);AgSound_Mix(o,128000);assert(!o[255998]);AgSound_Stop();}
 puts("all fine");return 0;}
