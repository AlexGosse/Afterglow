/* Reads the music in its own thread, so that the page is there at once. GPL v2 or later. */
#include <gccore.h>
#include <malloc.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "agsound.h"
#include "sound.h"

#define MUSIC "sd:/wiiflow/sounds/music.agband"
#define SETTINGS "sd:" AGSOUND_SETTINGS
#define MOST  (4 * 1024 * 1024)
#define PART  (32 * 1024)

#ifdef AGSOUND_ASND /* WiiFlow's build names them its own way */
#define FILES(name) extern const u8 name##_agsnd_bin[], name##_agsnd_bin_end[]
#define EFFECT(name) { name##_agsnd_bin, name##_agsnd_bin_end }
#else
#define FILES(name) extern const u8 name##_agsnd[], name##_agsnd_end[]
#define EFFECT(name) { name##_agsnd, name##_agsnd_end }
#endif
FILES(move); FILES(pick); FILES(back); FILES(error); FILES(wake); FILES(start);
static const u8 *const effect[][2] = { EFFECT(move), EFFECT(pick), EFFECT(back), EFFECT(error), EFFECT(wake), EFFECT(start) };
static lwp_t reader = LWP_THREAD_NULL;
static volatile int leaving;
static int on, resting, ducked, tried, music_volume, effect_volume;
static u8 *music;

static void level(int ms) { AgSound_MusicLevel(ducked ? 0 : resting ? 25 : 100, ms); }

static void *read_music(void *unused)
{
	FILE *f = fopen(MUSIC, "rb");
	long size, at = 0;
	if (!f) return unused;
	fseek(f, 0, SEEK_END);
	size = ftell(f);
	rewind(f);
	music = size > 0 && size <= MOST ? memalign(32, size) : NULL;
	while (music && !leaving && at < size) {
		size_t n = fread(music + at, 1, size - at < PART ? size - at : PART, f);
		if (!n) break;
		at += n;
	}
	fclose(f);
	if (music && at == size && !leaving && AgSound_Music(music, size, 2000)) level(2000);
	return unused;
}

void sound_open(void)
{
	char text[128];
	const char *p;
	int n = 0;
	FILE *f;
	if (on) return;
	f = fopen(SETTINGS, "rb");
	if (f) { n = fread(text, 1, sizeof text, f); fclose(f); }
	AgSound_ReadSettings(text, n);
	AgSound_WriteSettings(text, sizeof text); /* the only way to ask for the volumes */
	music_volume = (p = strstr(text, "music=")) ? atoi(p + 6) : 0;
	effect_volume = (p = strstr(text, "effects=")) ? atoi(p + 8) : 0;
#ifndef AGSOUND_ASND
	AUDIO_Init(NULL);
#endif
	leaving = tried = 0;
	AgSound_Start();
	on = 1;
}

void sound_music(void)
{
	if (!on || tried || !music_volume) return;
	tried = 1;
	if (LWP_CreateThread(&reader, read_music, NULL, NULL, 16 * 1024, 40) < 0) reader = LWP_THREAD_NULL;
}

void sound_toggle(void)
{
	char text[64];
	int n;
	FILE *f;
	if (!on) return;
	music_volume = music_volume ? 0 : AGSOUND_MUSIC_DEFAULT;
	AgSound_Volumes(music_volume, effect_volume);
	n = AgSound_WriteSettings(text, sizeof text);
	f = fopen(SETTINGS, "wb");
	if (f) { fwrite(text, 1, n, f); fclose(f); }
	sound_music();
}

void sound_play(Sound s)
{
	if (on) AgSound_Effect(effect[s][0], effect[s][1] - effect[s][0]);
}

void sound_rest(int now)
{
	if (now == resting) return;
	resting = now;
	if (!on) return;
	level(now ? 2000 : 500);
	if (!now) sound_play(SOUND_WAKE);
}

void sound_duck(int now)
{
	if (now == ducked) return;
	ducked = now;
	if (on) level(500);
}

void sound_wait(void)
{
	if (reader != LWP_THREAD_NULL) LWP_JoinThread(reader, NULL);
	reader = LWP_THREAD_NULL;
}

void sound_stop(void)
{
	leaving = 1;
	sound_wait();
	if (!on) return;
	on = 0;
	AgSound_Stop();
	free(music);
	music = NULL;
}
