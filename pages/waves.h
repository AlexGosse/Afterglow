/* The moving evening sky behind the menus: a sunset gradient with slow ribbons of light.
 * Plain C that only calculates; draw each strip as a triangle strip with a color per corner.
 * The sky is drawn with normal blending, the ribbons add their light (source alpha, one).
 * Licensed like the rest of Nintendont: GPLv2. */
#ifndef __WAVES_H__
#define __WAVES_H__

#include <math.h>

#define WAVES_COLUMNS	33
#define WAVES_CORNERS	(WAVES_COLUMNS * 2)
#define WAVES_SKY	5	// strips of the sky, from top to bottom
#define WAVES_RIBBONS	5
#define WAVES_LIGHT	(WAVES_RIBBONS * 2)	// strips of the ribbons: above and below the crest

typedef struct { float x, y; unsigned char r, g, b, a; } WaveCorner;

#define WAVES_TURN(time, seconds)	((float)fmod((time) / (seconds), 1.) * 6.2831853f)

static inline unsigned char Waves_Byte(float v)
{
	return v <= 0 ? 0 : v >= 255 ? 255 : (unsigned char)(v + .5f);
}

/* time in seconds; light 0 to 1 dims everything. The strips reach 8 pixels beyond the
 * screen on each side, so that a layout that drifts shows no edge. */
static inline void Waves_Sky(int strip, double time, float light, WaveCorner out[WAVES_CORNERS])
{
	static const float at[WAVES_SKY + 1] = { -8, 110, 230, 340, 425, 488 };
	static const float color[WAVES_SKY + 1][3] = {
		{ 14, 10, 34 }, { 27, 15, 56 }, { 50, 22, 76 }, { 88, 32, 88 }, { 112, 38, 84 }, { 132, 48, 80 } };
	const float a = WAVES_TURN(time, 47), b = WAVES_TURN(time, 71);
	int i, k, row;
	for (i = 0; i < WAVES_COLUMNS; i++)
	{
		const float u = i / (float)(WAVES_COLUMNS - 1);
		for (k = 0; k < 2; k++)
		{
			WaveCorner *c = &out[i * 2 + k];
			float warm;
			row = strip + k;
			warm = 1 + .16f * sinf(u * 4.2f + a + row * .5f);
			c->x = -8 + u * 656;
			c->y = at[row];
			if (row > 0 && row < WAVES_SKY)
				c->y += 16 * sinf(u * 3.4f - b + row * .7f);
			c->r = Waves_Byte(color[row][0] * warm * light);
			c->g = Waves_Byte(color[row][1] * light);
			c->b = Waves_Byte(color[row][2] * (2 - warm) * light);
			c->a = 255;
		}
	}
}

static inline void Waves_Ribbon(int strip, double time, float light, WaveCorner out[WAVES_CORNERS])
{
	static const struct
	{
		float y, up, down;	// height of the crest, reach of its light above and below
		float size, length, seconds;	// of the big wave
		float strength;
		float from[3], to[3];	// colors at the left and the right
	} ribbon[WAVES_RIBBONS] = {
		{ 128,  26, 120, 30, 1.05f,  46, .19f, {  92,  70, 220 }, { 190,  60, 190 } },
		{ 214,  20, 130, 36, 0.85f, -38, .21f, { 200,  50, 170 }, { 110,  60, 210 } },
		{ 300,  16, 120, 30, 1.20f,  33, .22f, { 255,  80, 130 }, { 200,  50, 160 } },
		{ 372,  13, 105, 24, 0.95f, -29, .20f, { 255, 120,  90 }, { 255,  70, 130 } },
		{ 432,  10,  80, 17, 1.35f,  24, .20f, { 255, 178,  96 }, { 255, 112, 100 } },
	};
	const int n = strip / 2, below = strip & 1;
	const float a = WAVES_TURN(time, ribbon[n].seconds), b = WAVES_TURN(time, ribbon[n].seconds * -1.7f);
	const float glow = WAVES_TURN(time, 19 + 4 * n), shift = WAVES_TURN(time, 61 + 6 * n);
	int i, k;
	for (i = 0; i < WAVES_COLUMNS; i++)
	{
		const float u = i / (float)(WAVES_COLUMNS - 1), w = u * 6.2831853f * ribbon[n].length;
		const float crest = ribbon[n].y + ribbon[n].size * (sinf(w + a + n) + .45f * sinf(w * 1.9f + b + n * 2.1f));
		// the light swells and fades along the ribbon
		const float shine = .62f + .38f * sinf(u * 5.1f - glow + n * 1.3f);
		const float mix = .5f + .5f * sinf(u * 3.1f + shift + n);
		for (k = 0; k < 2; k++)
		{
			WaveCorner *c = &out[i * 2 + k];
			const int bright = k != below;	// the crest: lower edge of the upper strip, upper edge of the lower
			c->x = -8 + u * 656;
			c->y = bright ? crest : below ? crest + ribbon[n].down * (.75f + .25f * shine) : crest - ribbon[n].up;
			c->r = Waves_Byte(ribbon[n].from[0] + (ribbon[n].to[0] - ribbon[n].from[0]) * mix);
			c->g = Waves_Byte(ribbon[n].from[1] + (ribbon[n].to[1] - ribbon[n].from[1]) * mix);
			c->b = Waves_Byte(ribbon[n].from[2] + (ribbon[n].to[2] - ribbon[n].from[2]) * mix);
			c->a = bright ? Waves_Byte(255 * ribbon[n].strength * shine * light) : 0;
		}
	}
}

#endif
