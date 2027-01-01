#ifndef __CORE_H__
#define __CORE_H__
/* An emulator's engine inside the menu. Each engine is linked together with the menu (cores/cores.ld) but lies in a
 * file of its own, sd:/apps/wiiflow/cores/<name>.core, and only the one that is needed is in memory. So an engine
 * may use the menu's C library, and never the drives, the screen, the sound or the controllers: play.c does that. (The
 * N64's draws with the graphics chip, but play.c still decides when.)
 * All of this runs on one thread. GPL v2 or later. */
#include <gctypes.h>
#include <stdbool.h>
#ifdef __cplusplus
extern "C" {
#endif

/* what is held, in the console's own words */
enum { CORE_A = 1, CORE_B = 2, CORE_SELECT = 4, CORE_START = 8, CORE_UP = 16, CORE_DOWN = 32, CORE_LEFT = 64, CORE_RIGHT = 128,
	CORE_X = 256, CORE_Y = 512, CORE_L = 1024, CORE_R = 2048,
	CORE_EXTRA = 4096,	/* NES: turns the disk or puts a coin in */
	CORE_Z = 8192, CORE_C_UP = 0x4000, CORE_C_DOWN = 0x8000, CORE_C_LEFT = 0x40000, CORE_C_RIGHT = 0x80000 };

/* a controller with a stick: x and y as the N64 has them, up to about 80 to the right and up */
typedef struct { u32 held; s8 x, y; bool there; } CorePad;

typedef struct
{
	const u16 *pixels;	/* RGB565, or NULL: this frame wasn't drawn */
	bool five;		/* they are RGB555 instead */
	int width, height;
	int pitch;		/* in pixels */
	float shape;		/* how wide the picture is when it is 1 high, on a 4:3 TV */
	float tall;		/* how much of the height of the screen it takes; 0: all of it */
	const s16 *sound;	/* left, right */
	int samples;		/* pairs */
	u32 shake;		/* bit 0: the first controller shakes, and so on */
} CoreFrame;

typedef struct
{
	const char *name;
	/* rom stays where it is until close(), and the engine may change it. file: its name without the folder, for
	 * the kind of game. False: it can't run this one. */
	bool (*load)(u8 *rom, u32 size, u32 room, const char *file);
	void (*close)(void);
	void (*reset)(void);
	float (*rate)(void);		/* pictures per second */
	int (*soundRate)(void);		/* pairs per second */
	void (*frame)(const u32 pad[4], bool draw, CoreFrame *out);
	/* What the cartridge's battery keeps, in the same format as the emulator the engine comes from. save: gives the
	 * size, and fills to if it isn't NULL. */
	u32 (*battery)(void *to, u32 room);
	bool (*setBattery)(const void *from, u32 size);
	/* the same for a state, 0: it didn't work */
	u32 (*state)(void *to, u32 room);
	bool (*setState)(const void *from, u32 size);
	u32 (*room)(const u8 *rom, u32 size);	/* how much memory the game wants from rom on. NULL: its size and 32 KB */

	/* Only for one that draws with the graphics chip itself (n64). It has play() and not frame(). */
	u32 fixed;			/* what it uses of MEM2 at fixed addresses, before the last MB of its room there */
	void (*play)(const CorePad pad[4], bool draw, CoreFrame *out);
	void (*window)(int x, int y, int w, int h);	/* where on the screen, in dots of the graphics chip; also after others used it */
	/* for the files that its old program left: the name it gave them, and one of them by its ending */
	void (*oldName)(char *to, u32 room);
	bool (*setOld)(const char *ending, const void *from, u32 size);
	const char *(*report)(void);	/* for tests: how it is doing */
} Core;

/* DRAWING THREAD, in the middle of play(): there is a finished picture in the graphics chip. It goes to the screen, and
 * the chip is empty again; the picture before this one is through the chip when this returns. True: something was drawn over it, so the chip's settings are others now. */
bool Core_Picture(void);
const void *Core_Shown(void);		/* the last one, as the TV gets it (YUYV) */
/* A piece of the game's file, for one that is too big to be in memory. Only from load() and play(). */
bool Core_Read(u32 at, void *to, u32 size);
/* Only from load(): the CRC-32 of the whole file, and where the first name of a library for saving is in it ("SRAM_V" and
 * so on, see gba.cpp). False: nobody has looked. */
#define CORE_NO_NAME	0xFFFFFFFF
bool Core_Look(u32 *crc, u32 *name);
#define CORE_N64_KEEP	0x1000000	/* RAM cache: 256 places of 64 KB. place i is at rom + i * 64 KB */
#define CORE_N64_PRELOAD 0x110000	/* read before the game starts: what every game copies first, 1 MB from 0x1000 on */

/* Big pieces of memory in MEM2, for an engine only; empty again at the next load. */
void *Core_Alloc(u32 size);
/* The same in main memory, which is faster. There is little: NULL is a normal answer. */
void *Core_Near(u32 size);
void Core_Release(void *p);		/* gives either back */
/* One piece of main memory for programs that the engine writes itself: at most *size, at least least. */
void *Core_Code(u32 least, u32 *size);

extern const Core core_nes, core_snes, core_gba, core_n64;

#ifdef __cplusplus
}
#endif
#endif
