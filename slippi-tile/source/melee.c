/* Slippi Online tile: makes SlippWii start Melee by itself.
 *
 * SlippWii (1.8.5 on) has an Auto Boot setting: with it on, it does everything it does when the
 * game is picked by hand (settings, account, network) and starts the last game picked. So all
 * this does is put Melee in SlippWii's settings file, sd:/slippwii_nincfg.bin, as SlippWii's own
 * menu would: Auto Boot on, the drive, the image's path and its ID. Every other setting in the
 * file is kept, and the file is only written when something in it changes.
 *
 * Which Melee: the one in the settings, if it is still there and is GALE01 1.02; or else the best
 * one in usb:/games, then in sd:/games. If none is found (or the USB drive can't be read from
 * here), the path in the settings, or DEFAULT_PATH, is left for SlippWii to try: it has its own
 * USB driver, and opens its menu with a message if the game isn't there.
 *
 * Nothing is ever written to the USB drive: it is mounted through an interface without writes.
 *
 * Struct layout, versions and defaults: SlippWii's Nintendont/common/include/CommonConfig.h,
 * loader/source/global.c (LoadNinCFG, UpdateNinCFG), menu.c (initMeleeCodeSelections). */
#include <gccore.h>
#include <dirent.h>
#include <fat.h>
#include <ogc/usbstorage.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <strings.h>
#include <unistd.h>
#include "melee.h"

#define CFG_PATH	"sd:/slippwii_nincfg.bin"
#define CFG_MAGIC	0x01070CF6
#define CFG_VERSION	0xF
#define CFG_AUTO_BOOT	(1 << 10)
#define ID_GALE		0x47414C45
#define DEFAULT_PATH	"/games/GALE01/game.iso"
#define GC_DISC_SIZE	1459978240L
#define USB_WAIT_MS	4000	/* as SlippWii's MountDevice */
#define SCAN_LIMIT_MS	12000	/* a drive that doesn't answer: go on without it */

typedef struct {
	u32 magic, version, config, video_mode, language;
	char path[255];
	u32 game_id;
	u8 memcard_blocks;
	s8 video_scale, video_offset;
	u8 unused;
	u32 use_usb;
	u32 melee_codes[8];
	u32 replays_led;
} Cfg;
_Static_assert(sizeof(Cfg) == 324 && offsetof(Cfg, game_id) == 276 && offsetof(Cfg, use_usb) == 284, "NIN_CFG");

static const char *const devs[2] = { "sd", "usb" };	/* the index: UseUSB */

/* What the scan is asked and answers. Static: a scan stuck in the USB driver may outlive the wait. */
static struct {
	char known[256];	/* the settings' path */
	u32 known_usb;
	char path[256];
	u32 use_usb;
	int found;
} scan;
static volatile bool scan_done;

/* 0: not Melee 1.02 (disc 1). Else the higher the better: a whole, plain image, the original's
 * title and "GALE01" in the name rather than a cut-down or modified one. */
static int melee_score(u32 use_usb, const char *path)
{
	static const u8 ciso[8] = { 'C', 'I', 'S', 'O', 0, 0, 0x20, 0 };
	static const u8 gc_magic[4] = { 0xC2, 0x33, 0x9F, 0x3D };
	char full[300];
	u8 h[0x60];
	size_t len = strlen(path);
	bool folder = len && path[len - 1] == '/';	/* an extracted game */
	int score = 0;
	size_t i;
	FILE *f;

	snprintf(full, sizeof(full), "%s:%s%s", devs[use_usb], path, folder ? "sys/boot.bin" : "");
	f = fopen(full, "rb");
	if (!f)
		return 0;
	if (fread(h, 1, sizeof(h), f) == sizeof(h)) {
		if (memcmp(h, ciso, sizeof(ciso)) == 0 &&
		    (fseek(f, 0x8000, SEEK_SET) != 0 || fread(h, 1, sizeof(h), f) != sizeof(h)))
			h[0] = 0;
		if (memcmp(h, "GALE01\0\2", 8) == 0 && memcmp(h + 0x1C, gc_magic, 4) == 0) {
			score = 1;
			if (memcmp(h + 0x20, "Super Smash Bros Melee", 23) == 0)
				score += 4;
			if (!folder && fseek(f, 0, SEEK_END) == 0 && ftell(f) == GC_DISC_SIZE)
				score += 2;
			for (i = 0; i + 6 <= len; i++)
				if (strncasecmp(path + i, "GALE01", 6) == 0) {
					score++;
					break;
				}
		}
	}
	fclose(f);
	return score;
}

static bool image_name(const char *name)
{
	const char *dot = strrchr(name, '.');
	return dot && dot != name && (!strcasecmp(dot, ".iso") || !strcasecmp(dot, ".gcm") ||
				      !strcasecmp(dot, ".cso") || !strcasecmp(dot, ".ciso"));
}

/* The best Melee among the games SlippWii's own list would show (menu.c: disc_filenames) */
static void scan_games(u32 use_usb)
{
	static const char *const names[] = { "game.ciso", "game.cso", "game.gcm", "game.iso", "game.iso.iso", "" };
	char path[300];
	struct dirent *e;
	int best = 0, score;
	size_t i;
	DIR *d;

	snprintf(path, sizeof(path), "%s:/games", devs[use_usb]);
	d = opendir(path);
	if (!d)
		return;
	while ((e = readdir(d))) {
		if (e->d_name[0] == '.' || strlen(e->d_name) > 220)
			continue;
		for (i = 0; i < sizeof(names) / sizeof(names[0]); i++) {
			if (e->d_type == DT_DIR)
				snprintf(path, sizeof(path), "/games/%s/%s", e->d_name, names[i]);
			else if (image_name(e->d_name))
				snprintf(path, sizeof(path), "/games/%s", e->d_name);
			else
				break;
			score = melee_score(use_usb, path);
			if (score > best) {
				best = score;
				strcpy(scan.path, path);
				scan.use_usb = use_usb;
				scan.found = 1;
			}
			if (score || e->d_type != DT_DIR)
				break;
		}
	}
	closedir(d);
}

static bool known_ok(u32 use_usb)
{
	if (scan.known_usb != use_usb || !scan.known[0] || !melee_score(use_usb, scan.known))
		return false;
	strcpy(scan.path, scan.known);
	scan.use_usb = use_usb;
	scan.found = 1;
	return true;
}

static bool no_write(sec_t sector, sec_t count, const void *buf)
{
	(void)sector; (void)count; (void)buf;
	return false;
}

static void *scan_thread(void *arg)
{
	static DISC_INTERFACE usb;
	bool mounted = false;
	int ms;

	(void)arg;
	if (!known_ok(0)) {
		usb = __io_usbstorage;
		usb.features &= ~FEATURE_MEDIUM_CANWRITE;
		usb.writeSectors = no_write;
		for (ms = 0; ms < USB_WAIT_MS && !(mounted = fatMountSimple("usb", &usb)); ms += 100)
			usleep(100 * 1000);
		if (mounted) {
			if (!known_ok(1))
				scan_games(1);
			fatUnmount("usb:");	/* (without the colon libfat unmounts the default drive, the SD card) */
		}
		usb.shutdown();
		if (!scan.found)
			scan_games(0);
	}
	scan_done = true;
	return NULL;
}

/* The settings file, brought to SlippWii 1.8.6's version as SlippWii does; false: none to use */
static bool cfg_load(Cfg *c)
{
	FILE *f = fopen(CFG_PATH, "rb");
	size_t got = 0;

	if (f) {
		got = fread(c, 1, sizeof(*c), f);
		fclose(f);
	}
	if (got != sizeof(*c) || c->magic != CFG_MAGIC)
		return false;
	if (c->version == 0xD) {
		if (c->melee_codes[0] == 3 || c->melee_codes[0] == 4)
			c->melee_codes[0] -= 2;
		c->version = 0xE;
	}
	if (c->version == 0xE) {
		if (c->melee_codes[3] <= 1)
			c->melee_codes[3] = 2;
		c->version = CFG_VERSION;
	}
	return c->version == CFG_VERSION;
}

static void cfg_save(const Cfg *c)
{
	FILE *f = fopen(CFG_PATH, "r+b");	/* in place: the file keeps its cluster */

	if (!f)
		f = fopen(CFG_PATH, "wb");
	if (f) {
		fwrite(c, 1, sizeof(*c), f);
		fclose(f);
	}
}

void melee_autoboot(void)
{
	/* Melee's code options: how many choices each has (1..n), and SlippWii's default. Its game
	 * list puts the default in place of a value that isn't one; Auto Boot skips the list. */
	static const u8 choices[8] = { 3, 2, 4, 3, 3, 4, 3, 2 }, defaults[8] = { 2, 1, 2, 2, 1, 1, 1, 1 };
	static Cfg cfg, old;	/* (static: padding compares equal) */
	lwp_t thread;
	bool had;
	int i;

	had = cfg_load(&cfg);
	if (!had) {
		memset(&cfg, 0, sizeof(cfg));
		cfg.magic = CFG_MAGIC;
		cfg.version = CFG_VERSION;
		cfg.language = 0xFFFFFFFF;	/* auto */
		cfg.memcard_blocks = 2;
	}
	old = cfg;

	cfg.path[sizeof(cfg.path) - 1] = '\0';
	if (cfg.game_id == ID_GALE && cfg.path[0] == '/') {	/* ("di": the disc drive) */
		strcpy(scan.known, cfg.path);
		scan.known_usb = cfg.use_usb == 1;
	}
	if (LWP_CreateThread(&thread, scan_thread, NULL, NULL, 32 * 1024, 64) == 0)
		for (i = 0; i < SCAN_LIMIT_MS && !scan_done; i += 20)
			usleep(20 * 1000);

	if (!scan_done || !scan.found) {
		strcpy(scan.path, scan.known[0] ? scan.known : DEFAULT_PATH);
		scan.use_usb = scan.known[0] ? scan.known_usb : 1;
	}
	if (strcmp(cfg.path, scan.path) != 0) {
		memset(cfg.path, 0, sizeof(cfg.path));
		strncpy(cfg.path, scan.path, sizeof(cfg.path) - 1);
	}
	cfg.use_usb = scan.use_usb;
	cfg.game_id = ID_GALE;
	cfg.config |= CFG_AUTO_BOOT;
	for (i = 0; i < 8; i++)
		if (cfg.melee_codes[i] < 1 || cfg.melee_codes[i] > choices[i])
			cfg.melee_codes[i] = defaults[i];
	if (!had || memcmp(&cfg, &old, sizeof(cfg)) != 0)
		cfg_save(&cfg);
}
