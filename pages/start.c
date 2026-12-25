/* GPL v2 or later. The start follows WiiFlow's homebrew.cpp, the arguments follow the home screen's launch.c. */
#include <gccore.h>
#include <ogcsys.h>
#include <wiiuse/wpad.h>
#include <fat.h>
#include <malloc.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ogc/machine/processor.h>
#include "start.h"

#define BOOTER    "sd:/apps/wiiflow/bins/app_booter.bin"
#define EXEC_ADDR ((u8*)0x92000000)
#define BOOT_ADDR ((u8*)0x93300000)
#define ARGS_ADDR ((struct __argv*)0x93300800)
#define ARGS_MAX  0x800
extern void __exception_closeall(void);

static u8 *read_file(const char *path, u32 *size)
{
	FILE *f = fopen(path, "rb");
	long n;
	u8 *d;
	if (!f) return NULL;
	fseek(f, 0, SEEK_END); n = ftell(f); rewind(f);
	d = n > 0 && n < 7 << 20 ? memalign(32, n + 1) : NULL;
	if (d && fread(d, 1, n, f) != (size_t)n) { free(d); d = NULL; }
	if (d) d[n] = 0;
	fclose(f);
	*size = n;
	return d;
}
/* each <arg> with its closing zero; returns the length of all */
static u32 arguments(const char *path, char *to, u32 max)
{
	static const struct { const char *name; char c; } known[] = { { "&amp;", '&' }, { "&lt;", '<' }, { "&gt;", '>' }, { "&quot;", '"' }, { "&apos;", '\'' } };
	char name[128], *text, *p, *stop;
	u32 size, n = 0, i;
	snprintf(name, sizeof name, "%.*s/meta.xml", (int)(strrchr(path, '/') - path), path);
	if (!(text = (char *)read_file(name, &size))) return 0;
	for (p = text; (p = strstr(p, "<arg>")); p = stop) {
		p += 5;
		if (!(stop = strstr(p, "</arg>"))) break;
		while (p < stop) {
			char c = *p++;
			for (i = 0; c == '&' && i < sizeof known / sizeof known[0]; i++)
				if (!strncmp(p - 1, known[i].name, strlen(known[i].name))) { p += strlen(known[i].name) - 1; c = known[i].c; break; }
			if (n + 2 >= max) { free(text); return 0; }
			to[n++] = c;
		}
		to[n++] = 0;
	}
	free(text);
	return n;
}
void start_program(const char *path)
{
	u32 app_n = 0, boot_n = 0, level, n = strlen(path) + 1;
	u8 *app = read_file(path, &app_n), *boot = read_file(BOOTER, &boot_n);
	struct __argv *args = ARGS_ADDR;
	char *line = (char *)(args + 1);
	void (*entry)(void) = (void (*)(void))BOOT_ADDR;
	if (!app || !boot || app_n < 0x100 || boot_n > 0x800) { free(app); free(boot); return; }
	memset(args, 0, ARGS_MAX);
	strcpy(line, path);
	n += arguments(path, line + n, ARGS_MAX - sizeof *args - n);
	args->argvMagic = ARGV_MAGIC;
	args->commandLine = line;
	args->length = n;
	args->argc = 1;                            /* the next program counts them itself */
	DCFlushRange(args, ARGS_MAX);
	WPAD_Shutdown();
	fatUnmount("sd:");
	memcpy(EXEC_ADDR, app, app_n);
	DCFlushRange(EXEC_ADDR, app_n);
	memcpy(BOOT_ADDR, boot, boot_n);
	DCFlushRange(BOOT_ADDR, boot_n);
	ICInvalidateRange(BOOT_ADDR, boot_n);
	SYS_ResetSystem(SYS_SHUTDOWN, 0, 0);
	_CPU_ISR_Disable(level);
	__exception_closeall();
	entry();
	_CPU_ISR_Restore(level);
}
