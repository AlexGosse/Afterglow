#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <dirent.h>
#include <sys/stat.h>
#include "proto.h"
#define BUF 32768
static unsigned char buf[BUF] __attribute__((aligned(32)));
uint32_t crc32_add(uint32_t c,const void *v,unsigned n){ const unsigned char *p=v; int k; c=~c; while(n--){ c^=*p++; for(k=0;k<8;k++) c=(c>>1)^(0xEDB88320u&-(c&1)); } return ~c; }
int path_ok(const char *p){ const char *q; if(p[0]!='/'||!p[1]||strlen(p)>400) return 0;
	for(q=p;*q;q++) if((unsigned char)*q<32||*q=='"'||*q==':'||*q=='\\'||*q=='*'||*q=='?') return 0;
	for(q=p;(q=strstr(q,"/.."));q++) if(q[3]=='/'||!q[3]) return 0;
	return 1; }
static int rd_all(const Io *io,void *d,int n){ int r,g=0; while(g<n){ r=io->rd(io->ctx,(char*)d+g,n-g); if(r<=0) return 0; g+=r; } return 1; }
static int say(const Io *io,const char *s){ int n=strlen(s),g=0,r; while(g<n){ r=io->wr(io->ctx,s+g,n-g); if(r<=0) return 0; g+=r; } return 1; }
static int line(const Io *io,char *s,int cap){ int n=0; char c; for(;;){ if(!rd_all(io,&c,1)) return 0; if(c=='\n') break; if(c!='\r'&&n<cap-1) s[n++]=c; } s[n]=0; return 1; }
static int file_crc(const char *p,unsigned *size,uint32_t *crc){ FILE *f=fopen(p,"rb"); size_t n; int bad; if(!f) return 0; *size=0; *crc=0;
	while((n=fread(buf,1,BUF,f))>0){ *crc=crc32_add(*crc,buf,n); *size+=n; } bad=ferror(f); fclose(f); return !bad; }
static void make_dirs(char *p,int skip){ char *q; for(q=p+skip+1;(q=strchr(q,'/'));q++){ *q=0; mkdir(p,0777); *q='/'; } }
static int put(const Io *io,const char *root,const char *path,unsigned size,uint32_t want,char *msg){
	char full[512],part[520],old[520]; unsigned left=size,sz; uint32_t crc=0; FILE *f; int ok=1; struct stat st;
	snprintf(full,sizeof full,"%s%s",root,path); snprintf(part,sizeof part,"%s.part",full); snprintf(old,sizeof old,"%s.old",full);
	make_dirs(part,strlen(root)); f=fopen(part,"wb"); if(!f) ok=0;
	while(left){ int n=left<BUF?left:BUF; if(!rd_all(io,buf,n)){ if(f) fclose(f); unlink(part); return 0; } /* link dropped: old file untouched */
		crc=crc32_add(crc,buf,n); if(ok&&fwrite(buf,1,n,f)!=(size_t)n) ok=0; left-=n; }
	if(f&&fclose(f)) ok=0;
	if(ok&&crc!=want){ strcpy(msg,"ERR data damaged on the way\n"); unlink(part); return 1; }
	if(!ok||!file_crc(part,&sz,&crc)||sz!=size||crc!=want){ strcpy(msg,"ERR card write failed\n"); unlink(part); return 1; }
	if(stat(full,&st)==0){ unlink(old); if(rename(full,old)){ strcpy(msg,"ERR could not set the old file aside\n"); unlink(part); return 1; }
		if(rename(part,full)){ rename(old,full); strcpy(msg,"ERR could not put the file in place\n"); return 1; } unlink(old); }
	else if(rename(part,full)){ strcpy(msg,"ERR could not put the file in place\n"); return 1; }
	strcpy(msg,"OK\n"); return 1; }
int serve(const Io *io){ char l[1024],msg[640],a[512],b[512]; int in=0; unsigned size; uint32_t crc; const char *R=io->root;
	while(line(io,l,sizeof l)){ strcpy(msg,"ERR unknown command\n");
		if(!in){ if(!strncmp(l,"AUTH ",5)&&io->token[0]&&!strcmp(l+5,io->token)) in=1; else { say(io,"ERR not allowed\n"); return 0; } strcpy(msg,"OK\n"); }
		else if(!strcmp(l,"BYE")){ say(io,"OK\n"); return 1; }
		else if(!strncmp(l,"PUT ",4)){ int at=0; if(sscanf(l+4,"%u %x %n",&size,(unsigned*)&crc,&at)<2||!at||!path_ok(l+4+at)){ say(io,"ERR bad request\n"); return 0; }
			if(io->say) io->say(l+4+at);
			if(!put(io,R,l+4+at,size,crc,msg)) return 0; }
		else if(!strncmp(l,"CRC ",4)&&path_ok(l+4)){ snprintf(a,sizeof a,"%s%s",R,l+4); if(file_crc(a,&size,&crc)) sprintf(msg,"OK %u %08x\n",size,(unsigned)crc); else strcpy(msg,"ERR not found\n"); }
		else if(!strncmp(l,"GET ",4)&&path_ok(l+4)){ FILE *f; unsigned left; snprintf(a,sizeof a,"%s%s",R,l+4);
			if(!file_crc(a,&size,&crc)||!(f=fopen(a,"rb"))) strcpy(msg,"ERR not found\n");
			else { sprintf(msg,"OK %u %08x\n",size,(unsigned)crc); if(!say(io,msg)){ fclose(f); return 0; }
				for(left=size;left;){ int n=fread(buf,1,left<BUF?left:BUF,f),g=0,r; if(n<=0){ fclose(f); return 0; }
					while(g<n){ r=io->wr(io->ctx,buf+g,n-g); if(r<=0){ fclose(f); return 0; } g+=r; } left-=n; }
				fclose(f); continue; } }
		else if(!strncmp(l,"MOVE ",5)){ char *t=strchr(l,'\t'); struct stat st; strcpy(msg,"ERR bad request\n");
			if(t){ *t++=0; if(path_ok(l+5)&&path_ok(t)){ snprintf(a,sizeof a,"%s%s",R,l+5); snprintf(b,sizeof b,"%s%s",R,t);
				if(stat(b,&st)==0) strcpy(msg,"ERR target exists\n"); else strcpy(msg,rename(a,b)?"ERR rename failed\n":"OK\n"); } } }
		else if(!strncmp(l,"DEL ",4)&&path_ok(l+4)){ struct stat st; snprintf(a,sizeof a,"%s%s",R,l+4); if(stat(a,&st)) strcpy(msg,"ERR not found\n"); else strcpy(msg,(S_ISDIR(st.st_mode)?rmdir(a):unlink(a))?"ERR delete failed\n":"OK\n"); }
		else if(!strncmp(l,"LIST ",5)&&(path_ok(l+5)||!strcmp(l+5,"/"))){ DIR *d; struct dirent *e; struct stat st; snprintf(a,sizeof a,"%s%s",R,l+5); d=opendir(a);
			if(!d) strcpy(msg,"ERR not found\n"); else { while((e=readdir(d))){ if(!strcmp(e->d_name,".")||!strcmp(e->d_name,"..")) continue; snprintf(b,sizeof b,"%s/%s",a,e->d_name); if(stat(b,&st)) continue;
				if(S_ISDIR(st.st_mode)) snprintf(msg,sizeof msg,"D %.500s\n",e->d_name); else snprintf(msg,sizeof msg,"F %u %.500s\n",(unsigned)st.st_size,e->d_name); if(!say(io,msg)){ closedir(d); return 0; } } closedir(d); strcpy(msg,"OK\n"); } }
		if(!say(io,msg)) return 0; }
	return 0; }
