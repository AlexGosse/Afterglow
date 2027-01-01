#include <string.h>
#include <math.h>
#include "agband.h"

/* The file, big-endian, all offsets from its start:
 *   "AGB1", frames in a round, rounds, instruments, zones, layers (u32 each), then
 *   rounds:      u32 each, one bit per layer that plays
 *   instruments: 16 bytes: first zone, zones (u8), release in ms, level (u16, 4096 is 1), place left to right, room share,
 *                width by pitch (s8 each), flags (u8: 1 vibrato on long notes), 6 zero bytes
 *   zones:       32 bytes: data offset, samples, rate << 12 / 32000 (u32 each), root key, lowest, highest key,
 *                lowest strength (u8 each), first value (s16), first step index (u8), strength it was played with (u8), 12 zero bytes
 *   layers:      u32 offset, u32 notes
 *   notes:       12 bytes, in order of time: start in frames (u32), length in frames / 32 (u16), instrument, key, strength (u8),
 *                flags (u8: 1 swells, 2 scooped from below), 2 zero bytes */

#define VOICES	56
#define TICK	32		// frames between changes of level and pitch
#define LAYERS	16
#define EARLIER	2048		// frames

/* On the Wii band.S does the work, two values at a time. Without AG_BAND
 * (on a PC, in the reference builds) this file's own loops do it, in whole numbers. */
typedef struct {
	const unsigned char *data;
	unsigned int left;		// samples still to decode
	unsigned int nibble, pos;	// place in data; 12-bit fraction between hist[1] and hist[2]
	int value, index;
	short hist[4];
	unsigned int step;		// 12-bit fraction
	float gain, now, fall;		// level of the note, of this tick, and the release per tick
	float l, r, send;
	int ticks, length;		// since the start; until the key is let go
	unsigned char on, instrument, flags, vibrato;
} Voice;

static Voice voice[VOICES];
static const unsigned char *file_;
static unsigned int frames_, rounds_, layers_, now_, round_;
static const unsigned char *instrument_, *zone_, *layer_;
static unsigned int next_[LAYERS];
static short curve[256][4];		// 4-point interpolation
static int ready;
static int intro_;			// this file is an intro: its last round repeats until another file follows
static const void *volatile follows;	// checked, and takes over after an even bar
static unsigned int followSize, followFrom;
static volatile int land_;

typedef struct { unsigned int frames, rounds, layers; const unsigned char *instrument, *zone, *layer; } Parts;

/* the room */
#define LINES 8
static const int size_[LINES] = { 1009, 1201, 1433, 1657, 1949, 2281, 2617, 2999 };
#define EARLY 2048
#ifdef AG_BAND
#define TWICE	32		// so many floats at the start of a ring are there again after its end, for a whole tick in one go
#define SIDE	73		// frames by which the right side hears the echoes later
#else
#define TWICE	0
#endif
static float line_[LINES][3000 + TWICE], keep_[LINES], dark_[LINES];
static int at_[LINES];
static float early_[EARLY + TWICE];
static int earlyAt;
static float squash = 1, loud;		// a gentle hand on the level

#ifdef AGBAND_TEST
int agbandSolo = -1, agbandMost, agbandLost, agbandFlat;
float agbandRoom = 1;
#else
#define agbandRoom 1
#endif

static const short stepSize[89] = {
	7,8,9,10,11,12,13,14,16,17,19,21,23,25,28,31,34,37,41,45,50,55,60,66,73,80,88,97,107,118,130,143,157,173,190,209,
	230,253,279,307,337,371,408,449,494,544,598,658,724,796,876,963,1060,1166,1282,1411,1552,1707,1878,2066,2272,2499,
	2749,3024,3327,3660,4026,4428,4871,5358,5894,6484,7132,7845,8630,9493,10442,11487,12635,13899,15289,16818,18500,
	20350,22385,24623,27086,29794,32767 };

#ifdef AG_BAND
#define FASTEST	(16 << 12)	// the highest pitch, in steps
static int change[89][16];	// the change << 15 | the next index * 64
static float echo_[128 + TWICE] __attribute__((aligned(32)));
static float both[TICK * 2] __attribute__((aligned(32))), room[TICK] __attribute__((aligned(32)));
extern const unsigned int *ag_band_decode(short *to, const unsigned char *data, unsigned int nibble, int n, int *state, const int (*table)[16]);
extern void ag_band_voice(float *both, float *room, const short *s, const short (*curve)[4], unsigned int pos, unsigned int step, const float *gains);
extern void ag_band_early(const float *const *p, const float *k);
extern void ag_band_tail(float *const *line, float *state, const float *tail, float *both, const float *k);
extern float ag_band_out(short *out, const float *dry, const float *wet, const float *k, float level, float step);
#endif

static unsigned int u32(const unsigned char *p) { return (unsigned int)p[0] << 24 | p[1] << 16 | p[2] << 8 | p[3]; }
static unsigned int u16(const unsigned char *p) { return p[0] << 8 | p[1]; }

static int check(const void *data, unsigned int size, Parts *f)
{
	const unsigned char *p = data;
	unsigned int i, ni, nz, end;
	if (!p || size < 24 || memcmp(p, "AGB1", 4))
		return 0;
	f->frames = u32(p + 4); f->rounds = u32(p + 8); ni = u32(p + 12); nz = u32(p + 16); f->layers = u32(p + 20);
	if (!f->frames || f->frames % TICK || !f->rounds || f->rounds > 64 || !ni || ni > 64 || !nz || nz > 1024 || !f->layers || f->layers > LAYERS)
		return 0;
	end = 24 + f->rounds * 4 + ni * 16 + nz * 32 + f->layers * 8;
	if (end > size)
		return 0;
	f->instrument = p + 24 + f->rounds * 4;
	f->zone = f->instrument + ni * 16;
	f->layer = f->zone + nz * 32;
	for (i = 0; i < ni; i++)	// one without zones may be there, but nothing plays it
		if (f->instrument[i * 16] + f->instrument[i * 16 + 1] > nz)
			return 0;
	for (i = 0; i < nz; i++)	// a file that was cut short is refused as a whole
	{
		const unsigned char *z = f->zone + i * 32;
		if (u32(z) > size || (u32(z + 4) + 1) / 2 > size - u32(z) || z[18] > 88 || !z[19] || !u32(z + 8))
			return 0;
	}
	for (i = 0; i < f->layers; i++)
	{
		const unsigned int at = u32(f->layer + i * 8), n = u32(f->layer + i * 8 + 4);
		unsigned int k;
		if (at > size || n > (size - at) / 12)
			return 0;
		for (k = 0; k < n; k++)
			if (p[at + k * 12 + 6] >= ni || !f->instrument[p[at + k * 12 + 6] * 16 + 1])
				return 0;
	}
	return 1;
}

static void use(const void *data, const Parts *f)
{
	file_ = data;
	frames_ = f->frames; rounds_ = f->rounds; layers_ = f->layers;
	instrument_ = f->instrument; zone_ = f->zone; layer_ = f->layer;
}

static void place(int round, unsigned int frame)	// the notes that sound go on
{
	unsigned int i;
	round_ = (unsigned int)round % rounds_;
	now_ = frame % frames_ / TICK * TICK;
	for (i = 0; i < layers_; i++)
	{
		const unsigned char *n = file_ + u32(layer_ + i * 8);
		const unsigned int count = u32(layer_ + i * 8 + 4);
		for (next_[i] = 0; next_[i] < count && u32(n + next_[i] * 12) < now_; next_[i]++) ;
	}
}

int AgBand_Open(const void *data, unsigned int size)
{
	Parts f;
	unsigned int i;
	ready = 0;
	intro_ = land_ = 0;
	follows = NULL;
	if (!check(data, size, &f))
		return 0;
	use(data, &f);
	for (i = 0; i < 256; i++)
	{
		const float x = i / 256.f, x2 = x * x, x3 = x2 * x;
		curve[i][0] = (short)floorf(16384 * (-.5f * x3 + x2 - .5f * x) + .5f);
		curve[i][2] = (short)floorf(16384 * (-1.5f * x3 + 2 * x2 + .5f * x) + .5f);
		curve[i][3] = (short)floorf(16384 * (.5f * x3 - .5f * x2) + .5f);
		curve[i][1] = 16384 - curve[i][0] - curve[i][2] - curve[i][3];
	}
#ifdef AG_BAND
	for (i = 0; i < 89 * 16; i++)
	{
		const int s = stepSize[i >> 4], code = i & 15, to = (int)(i >> 4) + ((code & 4) ? ((code & 3) + 1) * 2 : -1);
		const int q = (s >> 3) + ((code & 4) ? s : 0) + ((code & 2) ? s >> 1 : 0) + ((code & 1) ? s >> 2 : 0);
		change[i >> 4][code] = ((code & 8) ? -q : q) * 32768 + (to < 0 ? 0 : to > 88 ? 88 : to) * 64;
	}
	memset(echo_, 0, sizeof echo_);
#endif
	for (i = 0; i < LINES; i++)
	{
		keep_[i] = powf(10, -3.f * size_[i] / (32000 * 1.8f));
		at_[i] = 0;
		dark_[i] = 0;
	}
	memset(line_, 0, sizeof line_);
	memset(early_, 0, sizeof early_);
	earlyAt = 0;
	squash = 1;
	loud = 0;
	ready = 1;
	AgBand_Seek(0, 0);
	return 1;
}

void AgBand_Seek(int round, unsigned int frame)
{
	if (!ready)
		return;
	memset(voice, 0, sizeof voice);
	place(round, frame);
}

int AgBand_Intro(const void *data, unsigned int size)
{
	unsigned int i, first = ~0u;
	if (!AgBand_Open(data, size) || rounds_ < 2)
	{
		ready = 0;
		return 0;
	}
	for (i = 0; i < layers_; i++)
		if ((u32(file_ + 24) >> i & 1) && u32(layer_ + i * 8 + 4) && u32(file_ + u32(layer_ + i * 8)) < first)
			first = u32(file_ + u32(layer_ + i * 8));
	place(0, first == ~0u ? 0 : first);
	intro_ = 1;
	return 1;
}

void AgBand_Land(void)
{
	land_ = 1;
}

int AgBand_Follow(const void *data, unsigned int size, unsigned int from)
{
	Parts f;
	if (!ready || !intro_ || follows || !check(data, size, &f) || from < EARLIER)
		return 0;
	followSize = size;
	followFrom = from - EARLIER;
	follows = data;			// last: the band may look at any moment
	return 1;
}

/* Between two ticks of an intro: the landing when it is asked for early, and the other file after two or four bars,
 * a moment early because some players come in just before the beat. */
static void turn(void)
{
	int i;
	if (land_ && !round_)
	{
		for (i = 0; i < VOICES; i++)
			if (voice[i].on && voice[i].ticks < voice[i].length)
				voice[i].length = voice[i].ticks;
		place(1, 0);
	}
	land_ = 0;
	if (follows && round_ && (now_ + EARLIER) % (frames_ / 2) == 0)
	{
		Parts f;
		if (check(follows, followSize, &f))
		{
			use(follows, &f);
			place(0, followFrom);
			intro_ = 0;
		}
		follows = NULL;
	}
}

static inline int decode(Voice *v)
{
	int code, s, q, i, x;
	if (!v->left)
		return 0;
	v->left--;
	code = v->data[v->nibble >> 1];
	code = (v->nibble++ & 1) ? code & 15 : code >> 4;
	s = stepSize[v->index];
	q = s >> 3;
	if (code & 4) q += s;
	if (code & 2) q += s >> 1;
	if (code & 1) q += s >> 2;
	i = v->index + ((code & 4) ? ((code & 3) + 1) * 2 : -1);
	v->index = i < 0 ? 0 : i > 88 ? 88 : i;
	x = v->value + ((code & 8) ? -q : q);
	return v->value = x > 32767 ? 32767 : x < -32768 ? -32768 : x;
}

static void begin(const unsigned char *n)
{
	const unsigned char *in = instrument_ + n[6] * 16, *z = NULL, *t = zone_ + in[0] * 32;
	const int key = n[7], strength = n[8];
	int i, use = -1;
	float weakest = 1e9f, pan, g;
	Voice *v;
#ifdef AGBAND_TEST
	if (agbandSolo >= 0 && agbandSolo != n[6])
		return;
#endif
	for (i = 0; i < in[1]; i++, t += 32)	// zones are sorted by strength, the last one that fits is taken
		if (key >= t[13] && key <= t[14] && (!z || strength >= t[15]))
			z = t;
	if (!z)
		return;
	for (i = 0; i < VOICES; i++)
	{
		if (!voice[i].on)
		{
			use = i;
			break;
		}
		if (voice[i].now < weakest)
		{
			weakest = voice[i].now;
			use = i;
		}
	}
#ifdef AGBAND_TEST
	if (voice[use].on)
		agbandLost++;
#endif
	v = &voice[use];
	memset(v, 0, sizeof *v);
	v->on = 1;
	v->instrument = n[6];
	v->flags = n[9];
	v->vibrato = in[9] & 1;
	v->data = file_ + u32(z);
	v->left = u32(z + 4);
	v->value = (short)u16(z + 16);
	v->index = z[18];
	v->hist[1] = v->value;
	v->hist[2] = decode(v);
	v->hist[3] = decode(v);
	v->step = (unsigned int)(u32(z + 8) * powf(2, (key - z[12]) / 12.f) + .5f);
#ifdef AG_BAND
	if (v->step > FASTEST)
		v->step = FASTEST;
#endif
	g = (float)strength / z[19];
	v->gain = g * g * u16(in + 4) / 4096.f;
	pan = ((signed char)in[6] + (signed char)in[8] * (key - 64) / 24.f) / 100.f;
	pan = pan < -1 ? -1 : pan > 1 ? 1 : pan;
	v->l = 1.41421356f * cosf((pan + 1) * .78539816f);
	v->r = 1.41421356f * sinf((pan + 1) * .78539816f);
	v->send = in[7] / 100.f;
	v->length = u16(n + 4);
	v->fall = powf(10, -3.f * TICK / (32.f * u16(in + 2)));	// to a thousandth in that many ms
	v->now = v->gain;
}

#ifdef AG_BAND
static void mix(Voice *v, unsigned int step, float g)
{
	static short s[4 + FASTEST / 4096 * TICK * 5 / 4] __attribute__((aligned(32)));
	static float gains[8] __attribute__((aligned(32)));
	const unsigned int end = v->pos + step * TICK, n = end >> 12, real = n < v->left ? n : v->left;
	const float more = (g - v->now) / TICK, to = 4 / 16384.f;
	int state[2];
	memcpy(s, v->hist, sizeof v->hist);
	state[0] = v->value;
	state[1] = v->index * 64;
	ag_band_decode(s + 4, v->data, v->nibble, real, state, change);
	memset(s + 4 + real, 0, (n - real) * sizeof *s);
	v->value = state[0];
	v->index = state[1] / 64;
	v->nibble += real;
	v->left -= real;
	gains[0] = v->now;
	gains[1] = v->now + more;
	gains[2] = gains[3] = more * 2;
	gains[4] = v->l * to;
	gains[5] = v->r * to;
	gains[6] = gains[7] = v->send * to;
	ag_band_voice(both, room, s, (const short (*)[4])curve, v->pos, step, gains);
	memcpy(v->hist, s + n, sizeof v->hist);
	v->pos = end & 4095;
	v->now = g;
}
#endif

#ifdef AG_BAND
static void play(Voice *v)	// one tick
#else
static void play(Voice *v, int *l, int *r, int *room)	// one tick
#endif
{
	float g = v->gain, bend = 0;
#ifndef AG_BAND
	int i, a, gl, gr, gs;
	unsigned int pos = v->pos;
#endif
	unsigned int step = v->step;
	if (v->flags & 1)	// swells toward the first third, then eases
	{
		const float x = v->length ? (float)v->ticks / v->length : 1;
		g *= x < .35f ? .62f + 1.09f * x : x < 1 ? 1 - .42f * (x - .35f) : .727f;
	}
	if (v->flags & 2 && v->ticks < 90)
		bend = -1.3f * (1 - v->ticks / 90.f) * (1 - v->ticks / 90.f);
	if (v->vibrato && v->ticks > 260)
	{
		const float d = v->ticks < 560 ? (v->ticks - 260) / 300.f : 1;
		bend += .20f * d * sinf(v->ticks * .0345f);	// 5.5 times a second
	}
	if (bend != 0)
		step = (unsigned int)(step * (1 + bend * .0577623f + bend * bend * .0016682f));
	if (v->ticks >= v->length)
	{
		v->gain *= v->fall;
		if (v->gain < 2e-5f)
			v->on = 0;
	}
	v->ticks++;
#ifdef AG_BAND
	mix(v, step, g);
#else
	a = (int)(v->now * 4096 * 8);		// the level moves in a straight line through the tick
	i = (int)(g * 4096 * 8);
	v->now = g;
	i = (i - a) / TICK;
	gl = (int)(v->l * 1024);
	gr = (int)(v->r * 1024);
	gs = (int)(v->send * 1024);
	{
		int k;
		for (k = 0; k < TICK; k++)
		{
			const short *c = curve[pos >> 4 & 255];
			int s = (v->hist[0] * c[0] + v->hist[1] * c[1] + v->hist[2] * c[2] + v->hist[3] * c[3]) >> 14;
			s = (int)((long long)s * a >> 13);	// 2 bits finer than a sample
			a += i;
			l[k] += s * gl >> 10;
			r[k] += s * gr >> 10;
			room[k] += s * gs >> 10;
			pos += step;
			while (pos >= 4096)
			{
				pos -= 4096;
				v->hist[0] = v->hist[1];
				v->hist[1] = v->hist[2];
				v->hist[2] = v->hist[3];
				v->hist[3] = decode(v);
			}
		}
	}
	v->pos = pos;
#endif
	if (!v->left && !v->hist[0] && !v->hist[1] && !v->hist[2] && !v->hist[3])
		v->on = 0;
}

#ifdef AG_BAND
/* one tick of the room, and out with it all. Gives the sum of the squares */
static float finish(short *out, float to)
{
	static const float echoes[9] = { 1e-9f, .30f, -.22f, .20f, -.15f, .12f, .85f, -.55f, .30f }, tail[3] = { .58f, .25f, .60f }, edge[3] = { 24000, .3f, .7f };
	static float wet[TICK * 2] __attribute__((aligned(32))), into[TICK] __attribute__((aligned(32))), state[16] __attribute__((aligned(32)));
	const int e = earlyAt, w = e & 127;
	const float *p[14];
	float *line[LINES];
	int i;
	#define E(n) &early_[(e - (n)) & (EARLY - 1)]
	p[0] = room; p[1] = early_ + e;
	p[2] = E(352); p[3] = E(544); p[4] = E(790); p[5] = E(992); p[6] = E(1312);
	p[7] = E(300); p[8] = E(701); p[9] = E(640);
	p[10] = echo_ + w; p[11] = echo_ + ((w - SIDE) & 127);
	p[12] = wet; p[13] = into;
	#undef E
	ag_band_early(p, echoes);
	if (e == 0)
		memcpy(early_ + EARLY, early_, TICK * sizeof *early_);
	if (w == 0)
		memcpy(echo_ + 128, echo_, TICK * sizeof *echo_);
	earlyAt = (e + TICK) & (EARLY - 1);
	for (i = 0; i < LINES; i++)
	{
		line[i] = line_[i] + at_[i];
		state[i] = dark_[i];
		state[8 + i] = .42f * keep_[i];
	}
	ag_band_tail(line, state, into, wet, tail);
	for (i = 0; i < LINES; i++)
	{
		const int a = at_[i], end = a + TICK, over = end - size_[i];
		dark_[i] = state[i];
		if (a < TICK)
			memcpy(line_[i] + size_[i] + a, line_[i] + a, (TICK - a) * sizeof(float));
		if (over > 0)
			memcpy(line_[i], line_[i] + size_[i], over * sizeof(float));
		at_[i] = over >= 0 ? over : end;
	}
	return ag_band_out(out, both, wet, edge, squash / 4, to / 4);
}
#endif

void AgBand_Render(short *out, int frames)
{
#ifdef AG_BAND
	int i;
#else
	static int l[TICK], r[TICK], room[TICK];
	int i, k;
#endif
	if (!ready)
	{
		memset(out, 0, frames * 4);
		return;
	}
	for (; frames >= TICK; frames -= TICK)
	{
		unsigned int plays;
		float most = 0, to;
#ifdef AGBAND_TEST
		int busy = 0;
#endif
		if (intro_)
			turn();
		plays = u32(file_ + 24 + round_ * 4);
		for (i = 0; i < (int)layers_; i++)
		{
			const unsigned char *n = file_ + u32(layer_ + i * 8);
			const unsigned int count = u32(layer_ + i * 8 + 4);
			for (; next_[i] < count && u32(n + next_[i] * 12) < now_ + TICK; next_[i]++)
				if (plays >> i & 1)
					begin(n + next_[i] * 12);
		}
#ifdef AG_BAND
		memset(both, 0, sizeof both);
#else
		memset(l, 0, sizeof l);
		memset(r, 0, sizeof r);
#endif
		memset(room, 0, sizeof room);
		for (i = 0; i < VOICES; i++)
			if (voice[i].on)
			{
#ifdef AG_BAND
				play(&voice[i]);
#else
				play(&voice[i], l, r, room);
#endif
#ifdef AGBAND_TEST
				busy++;
#endif
			}
#ifdef AGBAND_TEST
		if (busy > agbandMost)
			agbandMost = busy;
#endif
		to = powf(1 + loud / .0355f, -.22f);
#ifdef AGBAND_TEST
		if (agbandFlat)
			to = 1;
#endif
		to = (to - squash) / TICK;
#ifdef AG_BAND
		most = finish(out, to);
		out += TICK * 2;
		squash += to * TICK;
#else
		for (k = 0; k < TICK; k++)
		{
			const float in = room[k] * agbandRoom + 1e-9f;
			float x[LINES], sum = 0, a, b, wl, wr;
			#define E(n) early_[(earlyAt - (n)) & (EARLY - 1)]
			early_[earlyAt] = in;
			wl = .30f * E(352) - .22f * E(544) + .20f * E(790) - .15f * E(992) + .12f * E(1312);
			wr = .30f * E(425) - .22f * E(617) + .20f * E(863) - .15f * E(1065) + .12f * E(1385);
			a = .85f * E(300) - .55f * E(701);	// pulls the two sides apart; gone when both are added up
			wl += a;
			wr -= a;
			a = E(640);			// the tail starts 20 ms later
			earlyAt = (earlyAt + 1) & (EARLY - 1);
			for (i = 0; i < LINES; i++)
			{
				dark_[i] += .42f * (line_[i][at_[i]] - dark_[i]);	// the highs fade first
				x[i] = dark_[i] * keep_[i];
				sum += x[i];
			}
			wl += .60f * (x[0] - x[2] + x[4] - x[6]);
			wr += .60f * (x[1] - x[3] + x[5] - x[7]);
			sum *= 2.f / LINES;
			for (i = 0; i < LINES; i++)
			{
				line_[i][at_[i]] = x[i] - sum + a * .30f * ((i & 2) ? -1 : 1);
				if (++at_[i] >= size_[i])
					at_[i] = 0;
			}
			a = l[k] + wl;
			b = r[k] + wr;
			squash += to;
			a *= squash / 4;
			b *= squash / 4;
			most += a * a + b * b;
			// round off anything near the edge
			if (a > 24000) a = 24000 + (a - 24000) * .3f; else if (a < -24000) a = -24000 + (a + 24000) * .3f;
			if (b > 24000) b = 24000 + (b - 24000) * .3f; else if (b < -24000) b = -24000 + (b + 24000) * .3f;
			*out++ = a > 32767 ? 32767 : a < -32767 ? -32767 : (short)a;
			*out++ = b > 32767 ? 32767 : b < -32767 ? -32767 : (short)b;
		}
#endif
		most /= squash * squash * 2 * TICK * 1073741824.f;
		loud += (most - loud) * .004f;		// about a quarter of a second
		now_ += TICK;
		if (now_ >= frames_)
		{
			now_ = 0;
			round_ = intro_ && round_ == rounds_ - 1 ? round_ : (round_ + 1) % rounds_;
			memset(next_, 0, sizeof next_);
		}
	}
}
