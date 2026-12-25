#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include "ini.h"
static const char *next(const char *p){ while(*p && *p!='\n') p++; return *p?p+1:p; }
static int is_section(const char *p,const char *s){ size_t n=strlen(s); return p[0]=='[' && !strncasecmp(p+1,s,n) && p[n+1]==']'; }
static int is_key(const char *p,const char *k){ size_t n=strlen(k); while(*p==' '||*p=='\t') p++; if(strncasecmp(p,k,n)) return 0; p+=n; while(*p==' ') p++; return *p=='='; }
int ini_get(const char *t,const char *s,const char *k){ int in=0; const char *p;
	for(p=t;*p;p=next(p)){ if(*p=='[') in=is_section(p,s); else if(in&&is_key(p,k)) return atoi(strchr(p,'=')+1); } return -1; }
char *ini_set(const char *t,const char *s,const char *k,int v){ size_t cap=strlen(t)+strlen(s)+strlen(k)+48,n=0; char *o=malloc(cap); int in=0,done=0; const char *p,*q;
	if(!o) return NULL;
	for(p=t;*p;p=q){ q=next(p); if(*p=='[') in=is_section(p,s);
		if(in&&*p!='['&&is_key(p,k)) continue;
		memcpy(o+n,p,q-p); n+=q-p;
		if(*p=='['&&in&&!done){ if(o[n-1]!='\n') o[n++]='\n'; n+=sprintf(o+n,"%s=%d\n",k,v); done=1; } }
	if(!done){ if(n&&o[n-1]!='\n') o[n++]='\n'; n+=sprintf(o+n,"\n[%s]\n%s=%d\n",s,k,v); }
	o[n]=0; return o; }
