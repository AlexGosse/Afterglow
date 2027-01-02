/* Every installed change keeps the programs it replaced in undo/<number>/, with a list.txt that names them and says what
   replaced them. The app for changes and the Updates page both use this. GPL v2 or later. */
#include <gccore.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <dirent.h>
#include <sys/stat.h>
#include "undo.h"
#include "ai/crypt.h"

#define UNDO   "sd:/menu_apps/Afterglow AI/undo/"
#define KEEP   5

/* only these programs may be replaced; the Updates page, the updater, Melee's own and the Wii's memory are not in the list */
const char *const allowed[FILES] = { "/apps/wiiflow/boot.dol", "/apps/wiiflow/games.dol", "/menu_apps/Wi-Fi/boot.dol", "/menu_apps/Afterglow AI/boot.dol",
	/* these only fit the boot.dol they were built with */
	"/apps/wiiflow/cores/nes.core", "/apps/wiiflow/cores/snes.core", "/apps/wiiflow/cores/gba.core", "/apps/wiiflow/cores/n64.core",
	/* from here on: only for updates from GitHub (AI_FILES) */
	"/apps/wiiflow/bins/ext_booter.bin", "/apps/nintendont/boot.dol", "/apps/nintendont slippi/boot.dol", "/menu_apps/Updates/boot.dol",
	"/apps/Updates/boot.dol", "/menu_apps/Create a Mii/boot.dol", "/wiiflow/sounds/music.agband", "/apps/wiiflow/bins/slippi-online.dol" };
typedef struct { int job, count, part[FILES], size[FILES]; char sum[FILES][65]; } List;

int exists(const char *p) { struct stat st; return stat(p, &st) == 0; }
int file_sum(const char *path, char hex[65], int *size)
{
	static unsigned char b[32768] ATTRIBUTE_ALIGN(32);
	unsigned char m[32];
	FILE *f = fopen(path, "rb");
	Sha s;
	int n, bad;
	*size = 0;
	if (!f) return 0;
	sha_start(&s);
	while ((n = fread(b, 1, sizeof b, f)) > 0) { sha_add(&s, b, n); *size += n; }
	bad = ferror(f); fclose(f);
	sha_end(&s, m); to_hex(hex, m, 32);
	return !bad;
}
static int highest(int *first)
{
	DIR *d = opendir(UNDO);
	struct dirent *e;
	int n, top = 0, low = 0;
	if (d) {
		while ((e = readdir(d))) if ((n = atoi(e->d_name)) > 0) { if (n > top) top = n; if (!low || n < low) low = n; }
		closedir(d);
	}
	if (first) *first = low;
	return top;
}
static int read_list(int n, List *l)
{
	char p[160], sum[65];
	FILE *f;
	int k, size;
	memset(l, 0, sizeof *l);
	snprintf(p, sizeof p, UNDO "%d/list.txt", n);
	if (!n || !(f = fopen(p, "r"))) return 0;
	if (fscanf(f, "%d", &l->job) == 1)
		while (l->count < FILES && fscanf(f, "%d %d %64s", &k, &size, sum) == 3)
			if (k >= 0 && k < FILES) { l->part[l->count] = k; l->size[l->count] = size; strcpy(l->sum[l->count++], sum); }
	fclose(f);
	return l->count;
}
static void drop(int n)
{
	char p[160];
	int k;
	for (k = 0; k < FILES; k++) {
		snprintf(p, sizeof p, UNDO "%d/%d.dol", n, k); unlink(p);
		snprintf(p, sizeof p, UNDO "%d/new%d.dol", n, k); unlink(p);
	}
	snprintf(p, sizeof p, UNDO "%d/list.txt", n); unlink(p);
	snprintf(p, sizeof p, UNDO "%d", n); if (rmdir(p)) unlink(p);
}
/* Is the card still as the last change left it? A newer update from a PC must not be undone by accident. */
static int current(const List *l, int thorough)
{
	char now[128], hex[65];
	struct stat st;
	int i, size;
	for (i = 0; i < l->count; i++) {
		snprintf(now, sizeof now, "sd:%s", allowed[l->part[i]]);
		if (stat(now, &st) || st.st_size != l->size[i]) return 0;
		if (thorough && (!file_sum(now, hex, &size) || strcmp(hex, l->sum[i]))) return 0;
	}
	return l->count > 0;
}
int undo_repair(void)
{
	List l;
	int n = highest(NULL), i, fixed = 0;
	char now[128], old[160];
	for (i = 0; i < FILES; i++) { snprintf(old, sizeof old, "sd:%s.new", allowed[i]); unlink(old); }    /* left by a power cut */
	read_list(n, &l);
	for (i = 0; i < l.count; i++) {
		snprintf(now, sizeof now, "sd:%s", allowed[l.part[i]]);
		snprintf(old, sizeof old, UNDO "%d/%d.dol", n, l.part[i]);
		if (!exists(now) && exists(old) && !rename(old, now)) fixed++;
	}
	return fixed;
}
int undo_job(void) { List l; return read_list(highest(NULL), &l) && current(&l, 0) ? l.job : 0; }
const char *undo_last(int *bad)
{
	List l;
	int n = highest(NULL), i;
	char now[128], old[160], aside[160];
	*bad = 1;
	if (!read_list(n, &l)) return "There is no change to undo.";
	if (!current(&l, 1)) return "A newer update is on this Wii, so nothing was undone.";
	*bad = 0;
	/* the new ones go aside until everything worked, so that a failure can be put right */
	for (i = 0; i < l.count && !*bad; i++) {
		snprintf(now, sizeof now, "sd:%s", allowed[l.part[i]]);
		snprintf(old, sizeof old, UNDO "%d/%d.dol", n, l.part[i]);
		snprintf(aside, sizeof aside, UNDO "%d/new%d.dol", n, l.part[i]);
		unlink(aside);
		if (rename(now, aside)) *bad = 1;
		else if (exists(old) && rename(old, now)) { rename(aside, now); *bad = 1; }
	}
	if (*bad) {
		for (i -= 2; i >= 0; i--) {
			snprintf(now, sizeof now, "sd:%s", allowed[l.part[i]]);
			snprintf(old, sizeof old, UNDO "%d/%d.dol", n, l.part[i]);
			snprintf(aside, sizeof aside, UNDO "%d/new%d.dol", n, l.part[i]);
			rename(now, old); rename(aside, now);
		}
		return "The card could not be written. Nothing was changed.";
	}
	drop(n);
	return "The version from before is back.";
}
int undo_swap(int job, int count, const int *part, const int *size, char sum[][65])
{
	List l;
	char now[128], fresh[140], old[160];
	int low, i, r, top = highest(&low);
	FILE *f;
	if (top && (!read_list(top, &l) || !current(&l, 0)))      /* from before a newer update */
		for (i = 0; top && i < 20; i++, top = highest(&low)) drop(top);
	top = highest(&low) + 1;
	mkdir("sd:/menu_apps/Afterglow AI", 0777); mkdir("sd:/menu_apps/Afterglow AI/undo", 0777);
	snprintf(old, sizeof old, UNDO "%d", top); mkdir(old, 0777);
	snprintf(old, sizeof old, UNDO "%d/list.txt", top);
	f = fopen(old, "w");
	r = f != NULL;
	if (f) {
		r = fprintf(f, "%d\n", job) > 0;
		for (i = 0; i < count; i++) if (fprintf(f, "%d %d %s\n", part[i], size[i], sum[i]) <= 0) r = 0;
		if (fclose(f)) r = 0;
	}
	for (i = 0; r && i < count; i++) {
		snprintf(now, sizeof now, "sd:%s", allowed[part[i]]);
		snprintf(fresh, sizeof fresh, "%s.new", now);
		snprintf(old, sizeof old, UNDO "%d/%d.dol", top, part[i]);
		if (exists(now) && rename(now, old)) r = 0;
		else if (rename(fresh, now)) { rename(old, now); r = 0; }
	}
	if (!r) {
		for (i = 0; i < count; i++) {
			snprintf(now, sizeof now, "sd:%s", allowed[part[i]]);
			snprintf(old, sizeof old, UNDO "%d/%d.dol", top, part[i]);
			if (exists(old)) { unlink(now); rename(old, now); }
			snprintf(fresh, sizeof fresh, "%s.new", now); unlink(fresh);
		}
		drop(top);
		return 0;
	}
	if (low && top - low >= KEEP) drop(low);
	return 1;
}
