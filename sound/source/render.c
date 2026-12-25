/* PC tool: render file.agband out.raw first-round rounds [instrument [room 0..1]]   -> stereo 16 bit, 32 kHz */
#define AGBAND_TEST
#include "agband.c"
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
int main(int c,char**v){FILE*f=fopen(v[1],"rb");static unsigned char b[1<<23];unsigned n=fread(b,1,sizeof b,f);static short o[2*3200];fclose(f);
 if(!AgBand_Open(b,n)){puts("refused");return 1;} f=fopen(v[2],"wb");if(c>5)agbandSolo=atoi(v[5]);if(c>6)agbandRoom=atof(v[6]);agbandFlat=c>5;
 AgBand_Seek(atoi(v[3])+rounds_-1,frames_-8*32000);unsigned long k=0,all=8*32000+(unsigned long)atoi(v[4])*frames_;clock_t t=clock();
 for(;k<all;k+=32){AgBand_Render(o,32);if(k>=8*32000)fwrite(o,4,32,f);} /* the eight seconds before, so that the end rings in */
 fclose(f);fprintf(stderr,"most voices %d, lost %d, %.2f s for %.0f s\n",agbandMost,agbandLost,(double)(clock()-t)/CLOCKS_PER_SEC,all/32000.);return 0;}
