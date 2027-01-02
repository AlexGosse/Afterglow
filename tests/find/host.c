// Runs the menu's own list and search code on two disk images. run.py gives the commands.
#include "diskio.h"
#include "ff_utf8.h"
#include "find.h"
#include "page.h"
#include "settings.h"
#include "shelf.h"
#include "shelffix.h"
#include <gctypes.h>
#include <malloc.h>
#include <stdio.h>
#include <stdlib.h>
FATFS *devices[2];
static FILE *img[2];
static u32 secs[2];
long reads = 0, opens = 0, writes = 0;
static u64 clockMs = 1;
u64 gettime(void) { return clockMs + reads / 20; }
int usleep(unsigned us)
{
	clockMs += us / 1000;
	Shelf_Change();
	return 0;
}
DSTATUS disk_status(BYTE d) { return img[d] ? 0 : STA_NOINIT; }
DSTATUS disk_initialize(BYTE d) { return disk_status(d); }
DRESULT disk_read(BYTE d, BYTE *b, DWORD s, UINT n)
{
	if (!img[d])
		return RES_NOTRDY;
	reads++;
	fseek(img[d], (long)s * 512, 0);
	memset(b, 0, n * 512);
	fread(b, 512, n, img[d]);
	return RES_OK;
}
DRESULT disk_write(BYTE d, const BYTE *b, DWORD s, UINT n)
{
	fseek(img[d], (long)s * 512, 0);
	return fwrite(b, 512, n, img[d]) == n ? RES_OK : RES_ERROR;
}
DRESULT disk_ioctl(BYTE d, BYTE c, void *b)
{
	if (c == GET_SECTOR_COUNT)
		*(DWORD *)b = secs[d];
	if (c == GET_SECTOR_SIZE)
		*(WORD *)b = 512;
	if (c == GET_BLOCK_SIZE)
		*(DWORD *)b = 1;
	return RES_OK;
}
DWORD get_fattime(void) { return 0x5A210000; }
u8 *Page_ReadFile(const char *p, u32 *size)
{
	FIL f;
	UINT g;
	if (f_open_char(&f, p, FA_READ) != FR_OK)
		return NULL;
	u8 *t = memalign(32, f_size(&f) + 1);
	f_read(&f, t, f_size(&f), &g);
	t[g] = 0;
	f_close(&f);
	if (size)
		*size = g;
	return t;
}
bool Page_WriteFile(const char *p, const void *d, u32 n)
{
	FIL f;
	UINT g;
	if (strncmp(p, "sd:", 3))
		abort();
	writes++;
	if (f_open_char(&f, p, FA_WRITE | FA_CREATE_ALWAYS) != FR_OK)
		return false;
	f_write(&f, d, n, &g);
	f_close(&f);
	return g == n;
}
int Page_FileExists(const char *p)
{
	FIL f;
	FRESULT r = f_open_char(&f, p, FA_READ);
	opens++;
	if (r == FR_OK)
	{
		f_close(&f);
		return 1;
	}
	return r == FR_NO_FILE || r == FR_NO_PATH ? 0 : -1;
}
static bool waiting;
bool Quick_Waiting(void) { return waiting; }
Settings settings;
static void mkdirs(char *p)
{
	for (char *c = strchr(p, '/') + 1; (c = strchr(c, '/')); c++)
	{
		*c = 0;
		f_mkdir_char(p);
		*c = '/';
	}
}
static void put(char *p, const char *kind, const char *id, u32 size)
{
	static u8 h[0x8400];
	memset(h, 0, sizeof h);
	u32 n = 0x400, at = 0;
	FIL f;
	UINT g;
	mkdirs(p);
	if (!strcmp(kind, "wbfs"))
		at = 0x200;
	if (!strcmp(kind, "ciso"))
	{
		memcpy(h, "CISO", 4);
		at = 0x8000;
		n = 0x8400;
	}
	if (!strcmp(kind, "wbfs") || !strcmp(kind, "wii"))
	{
		memcpy(h + at, id, 6);
		memcpy(h + at + 0x18, "\x5D\x1C\x9E\xA3", 4);
		strcpy((char *)h + at + 0x20, "HEADER TITLE");
	}
	if (!strcmp(kind, "gc") || !strcmp(kind, "ciso") || !strcmp(kind, "gc2"))
	{
		memcpy(h + at, id, 6);
		h[at + 6] = !strcmp(kind, "gc2");
		memcpy(h + at + 0x1C, "\xC2\x33\x9F\x3D", 4);
		strcpy((char *)h + at + 0x20, "HEADER TITLE");
	}
	if (!strcmp(kind, "nes"))
		memcpy(h, "NES\x1a", 4);
	if (!strcmp(kind, "z64"))
		memcpy(h, "\x80\x37\x12\x40", 4);
	if (!strcmp(kind, "gb"))
		memcpy(h + 0x104, "\xCE\xED\x66\x66", 4);
	if (!strcmp(kind, "gba"))
		h[0xB2] = 0x96;
	if (!strcmp(kind, "snes"))
		n = 0x8000;
	if (!strcmp(kind, "zip"))
	{
		memcpy(h, "PK\3\4", 4);
		h[26] = strlen(id);
		strcpy((char *)h + 30, id);
	}
	if (!strcmp(kind, "text"))
		n = strlen(id);
	if (f_open_char(&f, p, FA_WRITE | FA_CREATE_ALWAYS) != FR_OK)
	{
		printf("PUT FAILED %s\n", p);
		exit(1);
	}
	f_write(&f, !strcmp(kind, "text") ? (const void *)id : h, n, &g);
	f_close(&f);
}
#include <setjmp.h>
int main(int c, char **v)
{ /* sim sd.img usb.img|- commands from stdin */
	setlinebuf(stdout);
	extern char *setlocale(int, const char *);
	setlocale(0, "C.UTF-8");
	setlocale(6, "C.UTF-8");
	for (int d = 0; d < 2; d++)
	{
		if (!strcmp(v[1 + d], "-"))
			continue;
		img[d] = fopen(v[1 + d], "r+b");
		bool fresh = !img[d];
		if (fresh)
			img[d] = fopen(v[1 + d], "w+b");
		secs[d] = (d ? 600 : 100) * 2048;
		devices[d] = calloc(1, sizeof(FATFS));
		WCHAR nm[8];
		const char *q = d ? "usb:" : "sd:";
		for (int i = 0; i < 8; i++)
			nm[i] = q[i < strlen(q) ? i : strlen(q)];
		if (fresh)
		{
			static BYTE w[65536];
			FRESULT r = f_mkfs(nm, (d && getenv("EXFAT") ? FM_EXFAT : FM_FAT32) | FM_SFD, 0, w, sizeof w);
			if (r)
			{
				printf("mkfs %d\n", r);
				return 1;
			}
			/* serial */ BYTE s[512];
			disk_read(d, s, 0, 1);
			int o = d && getenv("EXFAT") ? 100 : 67;
			s[o] = (int)(unsigned char)atoi(getenv("SERIAL") ? getenv("SERIAL") : "7") + d;
			if (o == 67)
				disk_write(d, s, 0, 1);
		}
		FRESULT r = f_mount(devices[d], nm, 1);
		if (r)
		{
			printf("mount %d\n", r);
			return 1;
		}
	}
	char l[2048];
	static long steps;
	while (fgets(l, sizeof l, stdin))
	{
		l[strcspn(l, "\n")] = 0;
		char *t[5] = {0};
		int n = 0;
		for (char *s = strtok(l, "|"); s && n < 5; s = strtok(NULL, "|"))
			t[n++] = s;
		if (!t[0])
			continue;
		if (!strcmp(t[0], "put"))
			put(t[1], t[2], t[3] ? t[3] : "", 0);
		else if (!strcmp(t[0], "text"))
		{
			for (char *s = t[2]; *s; s++)
			{
				if (*s == '~')
					*s = '\n';
				if (*s == '^')
					*s = '\t';
				if (*s == '!')
					*s = '|';
			}
			put(t[1], "text", t[2], 0);
		}
		else if (!strcmp(t[0], "rm"))
		{
			WCHAR w[300];
			int i;
			for (i = 0; t[1][i]; i++)
				w[i] = t[1][i];
			w[i] = 0;
			printf("rm %d\n", f_unlink(w));
		}
		else if (!strcmp(t[0], "mv"))
		{
			WCHAR w[300], x[300];
			int i;
			for (i = 0; t[1][i]; i++)
				w[i] = t[1][i];
			w[i] = 0;
			for (i = 0; t[2][i]; i++)
				x[i] = t[2][i];
			x[i] = 0;
			printf("mv %d\n", f_rename(w, x));
		}
		else if (!strcmp(t[0], "cat"))
		{
			char *x = (char *)Page_ReadFile(t[1], NULL);
			printf("%s", x ? x : "(none)\n");
			free(x);
		}
		else if (!strcmp(t[0], "again"))
			Find_Again();
		else if (!strcmp(t[0], "run"))
		{
			long max = t[1] ? atol(t[1]) : 100000000, k = 0, r0 = reads;
			u64 m = 0;
			for (; k < max; k++)
			{
				long a = reads;
				u64 g0 = gettime();
				bool did = Shelf_Check() || Shelf_Found() || Shelf_Covers() || Find_Step();
				if (gettime() - g0 > m)
					m = gettime() - g0;
				if (!did)
					break;
			}
			u32 f;
			int st = Find_State(&f);
			printf("ran steps=%ld reads=%ld writes=%ld longest=%llu valid=%d settled=%d state=%d folders=%u "
				   "games=%d\n",
				   k, reads - r0, writes, (unsigned long long)m, Shelf_Valid(), Shelf_Settled(), st, f,
				   Shelf_Count());
		}
		else if (!strcmp(t[0], "save"))
			Shelf_Save();
		else if (!strcmp(t[0], "list"))
			for (int i = 0; i < Shelf_Count(); i++)
				printf("%s\n", Shelf_Line(i));
	}
	for (int d = 0; d < 2; d++)
		if (img[d])
			fclose(img[d]);
	return 0;
}
