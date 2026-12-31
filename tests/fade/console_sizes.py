"""Round-trip the production settings parser and pause-menu size controls."""
import os
from pathlib import Path
import subprocess
import tempfile
from controllers import section, between

source = section("source/settings.c")
c = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdbool.h>
#include <assert.h>
#ifdef _WIN32
#define strcasecmp _stricmp
#endif
typedef unsigned int u32;
#define SETTINGS_FILE "settings"
#define Settings_Changed() ((void)0)
#define Page_Sound(x) ((void)0)
#define readCodes() ((void)0)
#define Page_ReadFile(path, size) (*(size) = strlen(saved), strdup(saved))
#define Page_WriteFile(path, buf, n) (memcpy(saved,buf,n),saved[n]=0,true)
static char saved[4096];
static int row,own,rumble;
enum { ROW_SCALE, ROW_PICTURE, ROW_EDGES };
"""
c += between(section("include/settings.h"), "enum { SHAPE_AUTO", "/* The drawing thread")
c += between(source, "#define TEXT_MAX", "#define QUIET")
c += between(source, "static int legacyInset", "/* Changes come")
c += between(source, "static int entryOf", "/* -----")
c += between(source, "void Settings_SelectSize", "/* One of the three")
c += between(section("source/play.c"), "static void change(int by)", "/* False:")
c += r"""
int main(void) {
    const char *sys[]={"NES","SNES","N64","GBA","GBA","GBA"};
    const char *path[]={"1.nes","2.sfc","3.z64","4.GB","5.gBc","6.gba"};
    Settings_Read();
    for(int i=0;i<SIZE_COUNT;i++) assert(settings.inset[i]==0);
    strcpy(saved,"inset_n64=4\ninset_gb=60\ngame_inset=10\nfuture=ok\n");
    Settings_Read();
    for(int i=0;i<SIZE_COUNT;i++){
        Settings_SelectSize(sys[i],path[i]);
        assert(settings.consoleSize==i);
        assert(settings.inset[i]==(i==SIZE_N64?4:10));
        change(0);
        for(int j=0;j<=i;j++) change(-1);
    }
    assert(writeText());
    assert(strstr(saved,"future=ok\n"));
    memset(&settings,0,sizeof(settings));
    Settings_Read();
    for(int i=0;i<SIZE_COUNT;i++) assert(settings.inset[i]==2*(i+1));
    Settings_SelectSize("GBA","folder/game.sgb");
    change(0);
    assert(writeText());
    Settings_Read();
    assert(!settings.inset[SIZE_GB] && settings.inset[SIZE_N64]==6);
    puts("PASS six independent sizes, migration, reload and Game Boy reset");
}
"""
with tempfile.TemporaryDirectory() as temp:
    path = Path(temp)
    (path / "size.c").write_text(c)
    exe = path / ("size.exe" if os.name == "nt" else "size")
    subprocess.run([os.environ["ZIG"], "cc", "size.c", "-o", exe], cwd=temp, check=True)
    subprocess.run([exe], check=True)
