#!/usr/bin/env python3
"""Restart in the HOME menu of Wii games: the number that the game leaves with, from the games program to the start menu.
Runs boot_times.cpp's again(), homemenu.c's withoutArgument() and again.c from the patches on this PC. Needs a C and a C++
compiler (CC, CXX)."""
import os, pathlib, re, shlex, subprocess, tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]


def source(patch, name):
    text = (ROOT / patch).read_bytes().decode('utf-8', 'replace').replace('\r\n', '\n')
    part = next(s for s in re.split(r'(?m)^(?=diff --git )', text) if s.startswith(f'diff --git a/{name} '))
    return '\n'.join(l[1:] for l in part.split('\n') if l.startswith('+') and not l.startswith('+++')) + '\n'


def between(text, a, b):
    return text[text.index(a):text.index(b, text.index(a))]


FLOW = 'menu/afterglow-menu.patch'
writer = between(source(FLOW, 'source/menu/boot_times.cpp'), 'int again(const char *path)', 'const u16 *parts(void)')
finder = between(source(FLOW, 'resources/wiiflow_game_booter/source/homemenu.c'), 'static u32 *withoutArgument', 'void HomeMenu_Functions')
head = source(FLOW, 'resources/wiiflow_game_booter/homemenu/homemenu.h')
reader = source('nintendont/start-menu.patch', 'loader/source/again.c')
for name, text in (('FIRST', reader), ('COUNT', reader)):
    assert re.search(rf'#define {name}\s+(\w+)', text)[1] == re.search(rf'#define AGAIN_{name}\s+(\w+)', head)[1]
assert '0x40 + (number + 1) % 0x40' in writer

GCCORE = r'''
#pragma once
#include <stdint.h>
#include <stdbool.h>
#include <arpa/inet.h>
typedef uint32_t u32; typedef uint8_t u8; typedef int32_t s32;
#define ATTRIBUTE_ALIGN(n)
#define ISFS_OPEN_READ 1
s32 ISFS_Initialize(void); s32 ISFS_Deinitialize(void); s32 ISFS_Open(const char*, u8); s32 ISFS_Read(s32, void*, u32); s32 ISFS_Close(s32);
'''
MAIN = r'''
#include <gccore.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <assert.h>
#include "again.h"
#include "global.h"
#include "page.h"
#define BLR 0x4E800020
''' + finder + r'''
int games_again(const char *path);
static u8 state[32]; static int stateSize = 32, mounts, writes; static bool canWrite = true;
s32 ISFS_Initialize(void) { return 0; } s32 ISFS_Deinitialize(void) { return 0; } s32 ISFS_Close(s32 f) { return 0; }
s32 ISFS_Open(const char *n, u8 m) { assert(!strcmp(n, "/title/00000001/00000002/data/state.dat") && m == 1); return stateSize ? 3 : -106; }
s32 ISFS_Read(s32 f, void *p, u32 n) { assert(n == 32); memcpy(p, state, stateSize); return stateSize; }
const void *MountDevice(int d) { mounts++; return "sd:"; } void CloseDevices(void) { mounts--; }
u8 *Page_ReadFile(const char *n, u32 *size) { assert(!strcmp(n, "sd:/wiiflow/wii_again.txt")); FILE *f = fopen("card.txt", "rb"); if (!f) return NULL;
	u8 *p = calloc(1, 1000); *size = fread(p, 1, 999, f); fclose(f); return p; }
bool Page_WriteFile(const char *n, const void *p, u32 size) { writes++; if (!canWrite) return false; FILE *f = fopen("card.txt", "wb"); fwrite(p, 1, size, f); fclose(f); return true; }
static void leaves(int how, int menu) {	/* as __OSWriteStateFlags() does it */
	u32 sum = 0, w; memset(state, 0, 32); state[4] = 0x80; state[5] = how; state[6] = 3; state[7] = menu;
	for (int i = 4; i < 32; i += 4) { memcpy(&w, state + i, 4); sum += ntohl(w); } w = htonl(sum); memcpy(state, &w, 4); }
#define GAME "usb1:/wbfs/Mario Kart Wii [RMCE01]/RMCE01.wbfs"
static bool starts(void) { const char *p = Again_Take(); assert(mounts == 0); assert(p == NULL || !strcmp(p, GAME)); return p != NULL; }
int main(void) {
	int a, b;
	remove("card.txt"); leaves(3, 0); assert(!starts() && writes == 0);
	a = games_again(GAME); assert(a >= 0x40 && a < 0x80);
	leaves(3, 0); assert(!starts() && writes == 0);		/* back to Afterglow */
	leaves(3, 1); assert(!starts()); leaves(1, 0); assert(!starts()); leaves(0xFF, 0); assert(!starts());
	leaves(3, a); assert(starts()); assert(!starts());	/* Restart; only once */
	b = games_again(GAME); assert(b != a); assert(!starts());	/* switched off in the game that was started again */
	leaves(b, 0); assert(starts());				/* a game without the argument */
	for (int i = 0; i < 200; i++) { a = games_again(GAME); assert(a != b && a >= 0x40 && a < 0x80); b = a; }
	leaves(3, b); state[20] ^= 1; assert(!starts());	/* damaged */
	leaves(3, b); stateSize = 16; assert(!starts()); stateSize = 0; assert(!starts()); stateSize = 32;
	canWrite = false; assert(!starts()); canWrite = true; assert(starts());	/* the card is write-protected */
	a = games_again(""); leaves(3, a); assert(!starts());
	remove("card.txt"); leaves(3, a); assert(!starts());

	/* The ends of __OSReturnToMenu(): with the disc's state worked out in it, without an argument and with one */
	#define N 0x60000000
	u32 before[0x70] = { 0x9421FFD0, 0x7C0802A6, N, 0x38000003, 0x98010016, N, 0x38000002, 0x98010016, N, 0x38000001, 0x98010016,
		0x38000003, 0x98010015, N, 0x38600005, N, BLR };
	assert(withoutArgument(before) == before + 11);
	u32 with[0x70]; memcpy(with, before, sizeof with); with[13] = 0x9BE10017; assert(withoutArgument(with) == NULL);
	u32 call[0x70] = { 0x9421FFC0, N, 0x98610012, 0x38000003, 0x98010011, N, BLR }; assert(withoutArgument(call) == call + 3);
	call[5] = 0x9BE10013; assert(withoutArgument(call) == NULL);
	u32 none[0x70] = { 0x9421FFC0, 0x38600005, BLR }; assert(withoutArgument(none) == NULL);
	puts("PASS"); return 0;
}
'''
with tempfile.TemporaryDirectory() as tmp:
    d = pathlib.Path(tmp)
    (d / 'gccore.h').write_text(GCCORE)
    (d / 'again.h').write_text(source('nintendont/start-menu.patch', 'loader/include/again.h'))
    (d / 'global.h').write_text('#pragma once\nconst void *MountDevice(int); void CloseDevices(void);\n')
    (d / 'ff_utf8.h').write_text('')
    (d / 'diskio.h').write_text('#pragma once\n#define DEV_SD 0\n')
    (d / 'page.h').write_text('#pragma once\nu8 *Page_ReadFile(const char*, u32*); bool Page_WriteFile(const char*, const void*, u32);\n')
    # the Wii is big-endian: the file's words the way it reads them
    assert 'memcpy(words, state, sizeof(words));' in reader
    (d / 'again.c').write_text(reader.replace('memcpy(words, state, sizeof(words));', 'for (i = 0; i < 8; i++) words[i] = ntohl(((const u32*)state)[i]);'))
    (d / 'main.c').write_text(MAIN)
    (d / 'times.cpp').write_text('#include <stdio.h>\n#include <string.h>\nstatic unsigned now(void) { return 12345; }\nstatic FILE *card(const char *n, const char *m) { return strcmp(n, "sd:/wiiflow/wii_again.txt") ? NULL : fopen("card.txt", m); }\n'
        'extern "C" int games_again(const char *path);\n#define again games_again\n#define fopen card\n' + writer)
    cc, cxx = shlex.split(os.environ.get('CC', 'cc')), shlex.split(os.environ.get('CXX', 'c++'))
    flags = ['-O1', '-g', '-w', '-fsanitize=address,undefined', '-I', tmp]
    for f in ('again.c', 'main.c'):
        subprocess.run([*cc, '-std=gnu17', *flags, '-c', d / f, '-o', d / (f + '.o')], check=True)
    subprocess.run([*cxx, *flags, d / 'times.cpp', d / 'again.c.o', d / 'main.c.o', '-o', d / 'test'], check=True)
    subprocess.run([d / 'test'], cwd=d, check=True)
