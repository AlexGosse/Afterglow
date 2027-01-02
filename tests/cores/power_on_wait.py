#!/usr/bin/env python3
"""The power-on screen's wait: cut to 1 second once, kept when somebody sets another, put back after a game.
And its own loading picture, which goes black in the installed program without touching anything else.
Runs the menu's own back.c from start-menu.patch against a card in memory. Needs zig (ZIG) or a C compiler (CC)."""
import os, pathlib, re, shlex, subprocess, sys, tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
text = (ROOT / 'nintendont/start-menu.patch').read_bytes().decode('utf-8', 'replace')
part = next(s for s in re.split(r'(?m)^(?=diff --git )', text) if s.startswith('diff --git a/loader/source/back.c '))
source = '\n'.join(l[1:] for l in part.split('\n') if l.startswith('+') and not l.startswith('+++'))

HEAD = r'''
#pragma once
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
typedef unsigned char u8; typedef unsigned int UINT; typedef unsigned short WCHAR;
enum { FR_OK, FR_NO };
enum { FA_READ=1, FA_WRITE=2, FA_OPEN_EXISTING=0, FA_CREATE_NEW=4, FA_CREATE_ALWAYS=8 };
typedef struct { int n; UINT at; } FIL;
int f_open_char(FIL*, const char*, int); int f_read(FIL*, void*, UINT, UINT*); int f_write(FIL*, const void*, UINT, UINT*);
int f_lseek(FIL*, UINT); int f_close(FIL*); int f_sync(FIL*); int f_unlink(const WCHAR*); UINT f_size(FIL*);
'''
MAIN = r'''
#include "global.h"
#include "back.h"
static struct { char name[64], data[1100000]; UINT size; bool there; } file[8];
static int writes, writesLeft = 1000;
static int find(const char *n) { for (int i = 0; i < 8; i++) if (file[i].there && !strcmp(file[i].name, n)) return i; return -1; }
int f_open_char(FIL *f, const char *n, int m) {
	int i = find(n);
	if ((m & FA_CREATE_NEW) && i >= 0) return FR_NO;
	if (i < 0) {
		if (!(m & (FA_CREATE_NEW|FA_CREATE_ALWAYS)) || writesLeft <= 0) return FR_NO;
		for (i = 0; file[i].there; i++);
		strcpy(file[i].name, n); file[i].there = true; file[i].size = 0;
	} else if (m & FA_CREATE_ALWAYS) file[i].size = 0;
	f->n = i; f->at = 0; return FR_OK;
}
int f_read(FIL *f, void *p, UINT n, UINT *got) {
	UINT left = file[f->n].size - f->at; if (n > left) n = left;
	memcpy(p, file[f->n].data + f->at, n); f->at += n; *got = n; return FR_OK;
}
int f_write(FIL *f, const void *p, UINT n, UINT *put) {
	*put = 0; if (writesLeft-- <= 0) return FR_NO;
	memcpy(file[f->n].data + f->at, p, n); f->at += n; if (f->at > file[f->n].size) file[f->n].size = f->at; *put = n; writes++; return FR_OK;
}
int f_lseek(FIL *f, UINT at) { f->at = at; return FR_OK; }
int f_close(FIL *f) { (void)f; return FR_OK; }
int f_sync(FIL *f) { (void)f; return FR_OK; }
UINT f_size(FIL *f) { return file[f->n].size; }
int f_unlink(const WCHAR *w) { char n[64]; int i = 0; do n[i] = (char)w[i]; while (w[i++]); if ((i = find(n)) >= 0) file[i].there = false; return FR_OK; }
#define CFG "sd:/bootmii/games.cfg"
static void put(const char *s) { int i = find(CFG); if (i < 0) { for (i = 0; file[i].there; i++); } strcpy(file[i].name, CFG); strcpy(file[i].data, s); file[i].size = strlen(s); file[i].there = true; }
static void fresh(void) { memset(file, 0, sizeof file); writes = 0; writesLeft = 1000; }
static int bad;
static void is(const char *what, const char *want) {
	int i = find(CFG); file[i].data[file[i].size] = 0;
	if (strcmp(file[i].data, want)) { printf("FAIL %s: %s", what, file[i].data); bad = 1; }
}
static void that(const char *what, bool ok) { if (!ok) { printf("FAIL %s\n", what); bad = 1; } }
#define ELF "sd:/bootmii/ppcboot.elf"
static u8 before[1100000];
/* as the program on the card: noise, with the parts that the menu looks for in their places */
static u8 *elf(UINT size) {
	static const u8 dots[] = { 0,2,6,8,8,6,2,0,2,8,8,8,8,8,8,2 }, colors[] = { 193,81,158,166,87,178,142,107,190,120,132,186,112,167,152 };
	int i; u8 *d;
	for (i = 0; file[i].there; i++);
	strcpy(file[i].name, ELF); file[i].there = true; file[i].size = size; d = (u8*)file[i].data;
	for (UINT k = 0; k < size; k++) d[k] = (k * 2654435761u) >> 23;
	memcpy(d + 24376, dots, 16); memcpy(d + 24440, colors, 15);
	memcpy(d + 4420, "\x3e\xc0\x00\x0f", 4); memcpy(d + 4472, "\x62\xd6\x42\x40", 4);
	memcpy(before, d, size); return d;
}
static bool in(UINT k, UINT from, UINT n) { return k >= from && k < from + n; }
/* only the four places changed; done: all of them, as they should be */
static bool quiet(const u8 *d, UINT size, bool done) {
	for (UINT k = 0; k < size; k++) {
		const bool name = in(k, 1053248, 19200), color = in(k, 24440, 15), lis = in(k, 4420, 4), ori = in(k, 4472, 4);
		const u8 want = name ? (k & 1 ? 128 : 16) : color ? ((k - 24440) % 3 ? 128 : 16) : lis ? "\x3e\xc0\x00\x07"[k - 4420] : ori ? "\x62\xd6\xa1\x20"[k - 4472] : before[k];
		if (d[k] != want && (done || d[k] != before[k])) return false;
	}
	return true;
}
int main(void) {
	int w;
	fresh(); put("video=1\nautostart=3\nlast=2\n");
	that("power-on", !Back_Arriving()); is("first start", "video=1\nautostart=1\nlast=2\n");
	w = writes; Back_Arriving(); that("nothing to write the second time", writes == w);
	put("autostart=5\n"); Back_Arriving(); is("a later choice stays", "autostart=5\n");
	Back_Leaving(true); is("game", "autostart=1\n"); that("away", Back_Away());
	that("way back", Back_Arriving()); is("after a game", "autostart=5\n"); that("home", !Back_Away());
	/* a game was left open by an older menu */
	fresh(); put("autostart=3\n"); Back_Leaving(true); that("way back 2", Back_Arriving()); is("older menu", "autostart=1\n");
	that("not away", !Back_Away()); Back_Leaving(true); Back_Arriving(); is("stays short", "autostart=1\n");
	/* what it must leave alone */
	fresh(); put("autostart=0\n"); Back_Arriving(); is("waits for a button", "autostart=0\n"); that("no note", writes == 0);
	fresh(); put("autostart=30\n"); Back_Arriving(); is("two digits", "autostart=30\n"); that("no note 2", writes == 0);
	fresh(); that("no file", !Back_Arriving() && writes == 0);
	/* the power goes off, or the card is full, after n writes: a valid time is always left */
	for (int n = 0; n < 4; n++) { fresh(); put("autostart=3\n"); writesLeft = n; Back_Arriving(); is("cut short", n < 2 ? "autostart=3\n" : "autostart=1\n"); }
	/* the picture of the power-on screen */
	for (UINT n = 1073852; n <= 1073916; n += 64) {
		fresh(); u8 *d = elf(n); Back_Arriving(); that("black", quiet(d, n, true)); w = writes; Back_Arriving(); that("once", writes == w);
		/* cut short after any number of writes: still a program, and the next start finishes it */
		for (int k = 0; k < 43; k++) { fresh(); d = elf(n); writesLeft = k; Back_Arriving(); that("cut short", quiet(d, n, k >= 41)); writesLeft = 1000; Back_Arriving(); that("finished", quiet(d, n, true)); }
	}
	fresh(); { u8 *d = elf(1073916); d[24376]++; before[24376]++; Back_Arriving(); that("another program", !memcmp(d, before, 1073916) && writes == 0); }
	fresh(); { u8 *d = elf(1073917); Back_Arriving(); that("another size", !memcmp(d, before, 1073917) && writes == 0); }
	puts(bad ? "FAILED" : "PASS"); return bad;
}
'''
with tempfile.TemporaryDirectory() as d:
    d = pathlib.Path(d)
    (d / 'global.h').write_text(HEAD); (d / 'ff_utf8.h').write_text('')
    (d / 'back.h').write_text('#pragma once\n#include <stdbool.h>\nvoid Back_Leaving(bool); bool Back_Arriving(void); bool Back_Away(void);\n')
    (d / 'back.c').write_text(source); (d / 'main.c').write_text(MAIN)
    cc = [os.environ['ZIG'], 'cc'] if os.environ.get('ZIG') else shlex.split(os.environ.get('CC', 'cc'))
    subprocess.run(cc + ['-std=gnu11', '-Wall', '-Werror', '-o', str(d / 't'), str(d / 'main.c'), str(d / 'back.c'), '-I', str(d)], check=True)
    sys.exit(subprocess.run([str(d / 't')]).returncode)
