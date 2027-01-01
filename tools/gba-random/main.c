typedef unsigned char u8; typedef unsigned short u16; typedef unsigned int u32;
#define R16(a) (*(volatile u16*)(0x4000000+(a)))
extern void (*const funcs[N])(u32,u32*); u32 buf[32]; u16 *v=(u16*)0x6000000;
static void num(int x,int y,u32 n){ int i,a,b; for(i=0;i<32;i++) for(a=0;a<4;a++) for(b=0;b<5;b++) v[(y+a)*240+x+i*6+b]= n>>(31-i)&1?0x7fff:0x0010; }
int main(void){ u32 h=1,pass,i,k,t; R16(0)=0x403;
 for(pass=0;pass<3;pass++) { t=0; u32 q,T;
  for(i=0;i<N;i++){ for(k=0;k<32;k++) buf[k]=i*0x9E3779B9u+k*0x1234567; R16(0x102)=0; R16(0x100)=0; R16(0x102)=0x80; funcs[i](pass*i,buf); T=R16(0x100); t+=T; R16(0x102)=0; q=0;
   for(k=0;k<32;k++){ u32 x=buf[k]; h=(h<<5|h>>27)+x; h^=h>>11; q=(q<<5|q>>27)+x; q^=q>>11; }
   for(k=0;k<2;k++){ u32 c=((q^q>>15)&0x7fff)|1, d=(T*0x1234567>>12&0x7fff)|1; int a,b; for(a=0;a<2;a++) for(b=0;b<3;b++){ v[(40+pass*36+i/60*4+a)*240+(i%60)*4+b]=c; } } }
  num(10,4+pass*12,h); num(10,10+pass*12,t); }
 for(;;); }
