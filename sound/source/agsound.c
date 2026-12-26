#include <string.h>
#include <stdio.h>
#include <stdlib.h>
#include "agsound.h"
#include "agband.h"

#define FRAMES	512	// 16 ms per buffer
#define EFFECTS	4
#define AHEAD	4	// buffers of music that the band's own thread keeps ready
#define RATE	32000
#define TUNE	144000	// where the tune begins in the music: the intro takes the place of the two bars before it

#ifdef GEKKO
#include <gccore.h>
#include <ogc/machine/processor.h>
#include <ogc/lwp_watchdog.h>
#else			// on a PC, for the test
#define _CPU_ISR_Disable(x) ((void)(x = 0))
#define _CPU_ISR_Restore(x) ((void)(x))
#endif

typedef struct {
	const unsigned char *head, *data;
	unsigned int frames, at, age;
	int channels, loop;
	int value[2], index[2];
} Voice;

static volatile int running;
static Voice effect[EFFECTS];		// data == NULL: free
static volatile int music;		// the band plays
static int intro;			// but only the intro so far
static int chosen = 1;	/* see AgSound_Chosen() */
static int musicVolume = AGSOUND_MUSIC_DEFAULT, effectVolume = AGSOUND_EFFECTS_DEFAULT;
static int level, levelTarget = 1 << 24, levelStep;	// of the music, 1 << 24 is full
static unsigned int age;
static int (*volatile stream)(int *sum, int frames);	/* see AgSound_Stream() */

static const short stepSize[89] = {
	7,8,9,10,11,12,13,14,16,17,19,21,23,25,28,31,34,37,41,45,50,55,60,66,73,80,88,97,107,118,130,143,157,173,190,209,
	230,253,279,307,337,371,408,449,494,544,598,658,724,796,876,963,1060,1166,1282,1411,1552,1707,1878,2066,2272,2499,
	2749,3024,3327,3660,4026,4428,4871,5358,5894,6484,7132,7845,8630,9493,10442,11487,12635,13899,15289,16818,18500,
	20350,22385,24623,27086,29794,32767 };

static unsigned int be32(const unsigned char *p) { return (unsigned int)p[0] << 24 | p[1] << 16 | p[2] << 8 | p[3]; }

static void rewind_(Voice *v)
{
	int c;
	v->at = 0;
	for (c = 0; c < v->channels; c++)
	{
		const unsigned char *h = v->head + 16 + 4 * c;
		v->value[c] = (short)(h[0] << 8 | h[1]);
		v->index[c] = h[2] > 88 ? 88 : h[2];
	}
}

static int open_(Voice *v, const void *file, unsigned int size)
{
	const unsigned char *p = file;
	unsigned int head, room;
	memset(v, 0, sizeof *v);
	if (!p || size < 24 || memcmp(p, "AGS1", 4) || be32(p + 4) != RATE || p[12] < 1 || p[12] > 2)
		return 0;
	v->head = p;
	v->channels = p[12];
	v->loop = p[13];
	v->frames = be32(p + 8);
	head = 16 + 4 * v->channels;
	room = size - head;
	if (v->channels == 1)
		room *= 2;
	if (!v->frames || v->frames > room)	// cut short: play nothing rather than noise
		return 0;
	v->data = p + head;
	rewind_(v);
	return 1;
}

static inline int decode(Voice *v, int c, int code)
{
	const int s = stepSize[v->index[c]];
	int q = s >> 3, i = v->index[c] + ((code & 4) ? ((code & 3) + 1) * 2 : -1), x;
	if (code & 4) q += s;
	if (code & 2) q += s >> 1;
	if (code & 1) q += s >> 2;
	x = v->value[c] + ((code & 8) ? -q : q);
	v->index[c] = i < 0 ? 0 : i > 88 ? 88 : i;
	return v->value[c] = x > 32767 ? 32767 : x < -32768 ? -32768 : x;
}

static inline int next(Voice *v, int *l, int *r)	// 0 once the sound is over
{
	int b;
	if (v->at >= v->frames)
	{
		if (!v->loop)
			return 0;
		rewind_(v);
	}
	if (v->channels == 2)
	{
		b = v->data[v->at];
		*l = decode(v, 0, b >> 4);
		*r = decode(v, 1, b & 15);
	}
	else
	{
		b = v->data[v->at >> 1];
		*l = *r = decode(v, 0, (v->at & 1) ? b & 15 : b >> 4);
	}
	v->at++;
	return 1;
}

#ifdef GEKKO
static short ahead[AHEAD][FRAMES * 2];
static volatile unsigned int made, used;	// the thread only counts up made, the interrupt only used
static volatile u32 longest = 0;	// ticks
static sem_t wanted;
static lwp_t player;
static u8 stack[16384] ATTRIBUTE_ALIGN(32);

static const short *band(int n)			// from the interrupt; n is always FRAMES here
{
	const short *b = NULL;
	(void)n;
	if (made != used)			// else the thread is late: a moment of silence, nothing is skipped
		b = ahead[used++ % AHEAD];
	LWP_SemPost(wanted);
	return b;
}

static void *playing(void *unused)
{
	while (running)
	{
		while (running && music && made - used < AHEAD)
		{
			const u64 from = gettime();
			u32 took;
			AgBand_Render(ahead[made % AHEAD], FRAMES);
			made++;
			took = gettime() - from;
			if (took > longest)
				longest = took;
		}
		LWP_SemWait(wanted);
	}
	return unused;
}
unsigned int AgSound_Longest(void) { return ticks_to_microsecs(longest); }
#else
unsigned int AgSound_Longest(void) { return 0; }
static const short *band(int n)			// on a PC: at once, in steps of 32 frames
{
	static short b[FRAMES * 2];
	AgBand_Render(b, n);
	return b;
}
#endif

void AgSound_Mix(short *out, int frames)
{
	static int sum[FRAMES * 2];
	int i, k, l = 0, r = 0;
	while (frames > 0)
	{
		const int n = frames < FRAMES ? frames : FRAMES;
		memset(sum, 0, n * 2 * sizeof(int));
		if (music && level | levelTarget && musicVolume)	// silent: the band waits where it is
		{
			const short *in = band(n);
			for (i = 0; in && i < n; i++)
			{
				int g;
				if (level != levelTarget)
				{
					level += levelStep;
					if (levelStep >= 0 ? level > levelTarget : level < levelTarget)
						level = levelTarget;
				}
				g = (level >> 12) * musicVolume / 100;
				sum[i * 2] = in[i * 2] * g >> 12;
				sum[i * 2 + 1] = in[i * 2 + 1] * g >> 12;
			}
		}
		for (k = 0; k < EFFECTS; k++)
			if (effect[k].data)
			{
				const int g = effectVolume * 4096 / 100;
				for (i = 0; i < n; i++)
				{
					if (!next(&effect[k], &l, &r))
					{
						effect[k].data = NULL;
						break;
					}
					sum[i * 2] += l * g >> 12;
					sum[i * 2 + 1] += r * g >> 12;
				}
			}
		if (stream)
			stream(sum, n);
		for (i = 0; i < n * 2; i++)
			*out++ = sum[i] > 32767 ? 32767 : sum[i] < -32768 ? -32768 : sum[i];
		frames -= n;
	}
}

static int limit(int v) { return v < 0 ? 0 : v > 100 ? 100 : v; }

void AgSound_Volumes(int m, int e)
{
	musicVolume = limit(m);
	effectVolume = limit(e);
}

void AgSound_ReadSettings(const char *text, int size)
{
	char t[128], *p;
	int m = AGSOUND_MUSIC_DEFAULT, e = AGSOUND_EFFECTS_DEFAULT;
	if (!text || size < 0)
		size = 0;
	if (size > (int)sizeof t - 1)
		size = sizeof t - 1;
	if (size)
		memcpy(t, text, size);
	t[size] = 0;
	if ((p = strstr(t, "music=")) && p[6] >= '0' && p[6] <= '9')
		m = atoi(p + 6);
	if ((p = strstr(t, "effects=")) && p[8] >= '0' && p[8] <= '9')
		e = atoi(p + 8);
	chosen = strstr(t, "chosen=1") != NULL;
	if (!chosen && m == 0)
		m = AGSOUND_MUSIC_DEFAULT;
	AgSound_Volumes(m, e);
}

int AgSound_Chosen(void)
{
	return chosen;
}

int AgSound_WriteSettings(char *text, int size)
{
	return snprintf(text, size, "music=%d\neffects=%d\nchosen=1\n", musicVolume, effectVolume);
}

static int begin(void)
{
	music = 1;
#ifdef GEKKO
	if (running)
		LWP_SemPost(wanted);
#endif
	return 1;
}

int AgSound_Intro(const void *file, unsigned int size)
{
	if (music || !AgBand_Intro(file, size))
		return 0;
	intro = 1;
	level = levelTarget = 1 << 24;
	return begin();
}

void AgSound_IntroLand(void)
{
	if (intro)
		AgBand_Land();
}

int AgSound_Music(const void *file, unsigned int size, int ms)
{
	if (intro)
	{
		if (!AgBand_Follow(file, size, TUNE))
			return 0;
		intro = 0;
		return 1;
	}
	if (music || !AgBand_Open(file, size))	// one piece per Start
		return 0;
	level = 0;
	AgSound_MusicLevel(100, ms);
	return begin();
}

void AgSound_MusicLevel(int percent, int ms)
{
	unsigned int irq;
	const int to = (int)((long long)limit(percent) * (1 << 24) / 100);
	_CPU_ISR_Disable(irq);
	levelTarget = to;
	levelStep = ms > 0 ? (to - level) / (ms * (RATE / 1000)) : to - level;
	if (!levelStep)
		levelStep = to < level ? -1 : 1;
	_CPU_ISR_Restore(irq);
}

void AgSound_Stream(int (*more)(int *sum, int frames))
{
	unsigned int irq;
	_CPU_ISR_Disable(irq);
	stream = more;
	_CPU_ISR_Restore(irq);
}

int AgSound_Effect(const void *file, unsigned int size)
{
	Voice v;
	unsigned int irq;
	int k, use = 0;
	if (!open_(&v, file, size))
		return 0;
	v.loop = 0;
	_CPU_ISR_Disable(irq);
	for (k = 0; k < EFFECTS; k++)
	{
		if (!effect[k].data)
		{
			use = k;
			break;
		}
		if (effect[k].age < effect[use].age)
			use = k;
	}
	v.age = ++age;
	effect[use] = v;
	_CPU_ISR_Restore(irq);
	return 1;
}

#ifdef GEKKO
static short buffer[2][FRAMES * 2] ATTRIBUTE_ALIGN(32);
static int turn;
static u32 rateBefore;

static void more(void)	// the hardware has just begun with one buffer: fill the other and line it up
{
	int i;
	if (!running)
		return;
	turn ^= 1;
	AgSound_Mix(buffer[turn], FRAMES);
	for (i = 0; i < FRAMES; i++)	/* the sound chip wants the right one first */
	{
		const short l = buffer[turn][i * 2];
		buffer[turn][i * 2] = buffer[turn][i * 2 + 1];
		buffer[turn][i * 2 + 1] = l;
	}
	DCFlushRange(buffer[turn], sizeof buffer[turn]);
	AUDIO_InitDMA((u32)buffer[turn], sizeof buffer[turn]);
}

void AgSound_Start(void)
{
	if (running)
		return;
	memset(buffer, 0, sizeof buffer);
	DCFlushRange(buffer, sizeof buffer);
	turn = 0;
	AUDIO_StopDMA();
	rateBefore = AUDIO_GetDSPSampleRate();
	AUDIO_SetDSPSampleRate(AI_SAMPLERATE_32KHZ);
	made = used = 0;
	LWP_SemInit(&wanted, 0, 1000);
	running = 1;
	if (LWP_CreateThread(&player, playing, NULL, stack, sizeof stack, 72) < 0)	// below the picture (80), which must not wait for a note; above everything that reads
		player = LWP_THREAD_NULL;
	AUDIO_RegisterDMACallback(more);
	AUDIO_InitDMA((u32)buffer[0], sizeof buffer[0]);
	AUDIO_StartDMA();
}

void AgSound_Stop(void)
{
	u32 irq;
	const int was = running;
	_CPU_ISR_Disable(irq);
	if (was)
	{
		running = 0;
		AUDIO_StopDMA();
		AUDIO_RegisterDMACallback(NULL);
		AUDIO_SetDSPSampleRate(rateBefore);
	}
	music = intro = 0;
	memset(effect, 0, sizeof effect);
	_CPU_ISR_Restore(irq);
	if (was)		// the thread leaves after the buffer it is working on
	{
		LWP_SemPost(wanted);
		if (player != LWP_THREAD_NULL)
			LWP_JoinThread(player, NULL);
		LWP_SemDestroy(wanted);
	}
}
#else
void AgSound_Start(void) { running = 1; }
void AgSound_Stop(void) { running = 0; music = intro = 0; memset(effect, 0, sizeof effect); }
#endif
