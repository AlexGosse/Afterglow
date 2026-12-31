"""Test SD-only startup switching on PPC against a fault-injecting in-memory card."""
from controllers import section, between
from gamecube import END, build
from unicorn.ppc_const import UC_PPC_REG_0, UC_PPC_REG_LR, UC_PPC_REG_PC

STUB = r"""
typedef unsigned int UINT,u32;
typedef unsigned char u8;
typedef unsigned short WCHAR;
typedef int FIL;
typedef _Bool bool;
#define true 1
#define false 0
#define FR_OK 0
#define FA_CREATE_NEW 1
#define FA_WRITE 2
#define free(x) ((void)0)
static int memcmp(const void *a,const void *b,u32 n){
    const u8 *x=a,*y=b;
    while(n--) if(*x++!=*y++) return 1;
    return 0;
}
static u32 strlen(const char *s){u32 n=0;while(s[n])++n;return n;}
static u8 *files[6],orig[256],ag[256],unknown[256];
static int renames,writes,fail,partial;
static const char *paths[]={"sd:/bootmii/ppcboot.elf","sd:/bootmii/ppcorig.elf",
    "sd:/bootmii/agmenu.elf","sd:/bootmii/agstock.elf","sd:/bootmii/armboot.bin"};
static int file(const char *p){
    for(int i=0;i<5;i++)if(strlen(p)==strlen(paths[i])&&!memcmp(paths[i],p,strlen(p))) return i;
    return 5;
}
static int name(const WCHAR *p){
    char s[40];
    for(int i=0;(s[i]=p[i]);++i){}
    return file(s);
}
static int Page_FileExists(const char *p){return !!files[file(p)];}
static u8 *Page_ReadFile(const char *p,u32 *n){
    u8 *data=files[file(p)]; *n=data?256:0;return data;
}
#define Page_CardChanging(x) ((void)0)
static int f_rename(WCHAR *a,WCHAR *b){
    int i=name(a),j=name(b);
    if((++renames==fail)||(fail==99&&renames>1)||!files[i]||files[j])return 1;
    files[j]=files[i];files[i]=0;return 0;
}
static int f_open_char(int *f,const char *p,int mode){
    *f=file(p);writes++;
    return *f!=3||files[*f]||mode!=3;
}
static int f_write(int *f,const void *data,int n,u32 *put){
    files[*f]=(u8*)data;*put=partial?0:n;return 0;
}
static int f_close(int *f){return 0;}
static void elf(u8 *p,const char *markers){
    const u8 *magic=(const u8*)"\x7f" "ELF\1\2\1";
    for(int i=0;i<7;i++)p[i]=magic[i];
    p[17]=2;p[19]=20;p[31]=52;p[43]=32;p[45]=1;
    p[55]=1;p[71]=240;p[79]=1;
    for(int i=0;markers[i];i++)p[96+i]=markers[i];
}
"""
RUN = r"""
#define CHECK(x) if(!(x)) return __LINE__
int run(void) {
    elf(orig,"BootMii bootmii.ini");
    elf(ag,"0:/bootmii/ppcorig.elf 0:/bootmii/games.cfg autostart=");
    elf(unknown,"Another loader");
    files[1]=orig;files[4]=unknown;
    files[0]=unknown;
    CHECK(bootApply(RESTORE_BOOT,orig,256)==BOOT_ERROR && !renames && !writes);
    files[0]=ag;
    CHECK(bootApply(CHECK_BOOT,orig,256)==BOOT_ON && !renames && !writes);
    CHECK(bootApply(RESTORE_BOOT,0,0)==BOOT_ERROR && !renames && !writes);
    orig[71]=0;
    CHECK(bootApply(RESTORE_BOOT,orig,256)==BOOT_ERROR && !renames && !writes);
    orig[71]=240;
    files[2]=unknown;
    CHECK(bootApply(RESTORE_BOOT,orig,256)==BOOT_ERROR && !renames && !writes);
    files[2]=0;partial=1;
    CHECK(bootApply(RESTORE_BOOT,orig,256)==BOOT_ERROR && !renames && files[0]==ag);
    files[3]=0;partial=0;
    for(int i=0;i<4;i++){
        CHECK(bootApply(RESTORE_BOOT,orig,256)==BOOT_OFF && files[0]==orig && files[2]==ag);
        CHECK(bootApply(ENABLE_BOOT,orig,256)==BOOT_ON && files[0]==ag && files[3]==orig);
    }
    for(int j=1;j<3;j++){
        fail=j;renames=0;
        CHECK(bootApply(RESTORE_BOOT,orig,256)==BOOT_ERROR && files[0]==ag);
    }
    fail=99;renames=0;
    CHECK(bootApply(RESTORE_BOOT,orig,256)==BOOT_REPAIR && !files[0]);
    fail=0;
    CHECK(bootApply(RESTORE_BOOT,orig,256)==BOOT_OFF && files[0]==orig);
    CHECK(files[1]==orig && files[4]==unknown && !files[5]);
    return 0;
}
"""


def main():
    code = section("source/page_settings.c")
    body = between(code, "#define BOOT_ACTIVE", "static void bootStep")
    cpu, names = build(STUB + body + RUN)
    cpu.reg_write(UC_PPC_REG_LR, END)
    cpu.reg_write(UC_PPC_REG_0+1, END-256)
    cpu.emu_start(names["run"], END, count=5000000)
    assert cpu.reg_read(UC_PPC_REG_PC)==END
    assert not cpu.reg_read(UC_PPC_REG_0+3), cpu.reg_read(UC_PPC_REG_0+3)
    print("PASS startup matching, repeated restore, partial write, collision, rollback and recovery")


if __name__ == "__main__":
    main()
