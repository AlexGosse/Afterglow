/* Draws Afterglow's sky (loader/include/sky.h of the menu) into a picture, for slippi-online's screens:
 *     cc -I<menu>/loader/include background.c -lm -o background && ./background sky.ppm
 * A still of the "Sunset coast" that the menu shows, so that the next program goes on with the same picture. GPLv2. */
#include <stdio.h>
#include <string.h>
#include "sky.h"
#define W 640
#define H 480
static float pic[H][W][3];

static float edge(SkyCorner a, SkyCorner b, float x, float y)
{
	return (b.x - a.x) * (y - a.y) - (b.y - a.y) * (x - a.x);
}

static void strip(const SkyCorner *c, int n, bool add)
{
	int i, x, y;
	for (i = 0; i + 2 < n; i++)
	{
		const SkyCorner p = c[i], q = c[i + 1], r = c[i + 2];
		const float all = edge(p, q, r.x, r.y);
		const float l = fminf(p.x, fminf(q.x, r.x)), t = fminf(p.y, fminf(q.y, r.y));
		const float e = fmaxf(p.x, fmaxf(q.x, r.x)), b = fmaxf(p.y, fmaxf(q.y, r.y));
		if (fabsf(all) < 1e-6f)
			continue;
		for (y = l < W ? (int)fmaxf(0, floorf(t)) : H; y < H && y <= b; y++)
			for (x = (int)fmaxf(0, floorf(l)); x < W && x <= e; x++)
			{
				const float px = x + .5f, py = y + .5f;
				const float u = edge(q, r, px, py) / all, v = edge(r, p, px, py) / all, w = 1 - u - v;
				const float a = (u * p.a + v * q.a + w * r.a) / 255;
				const float is[3] = { u * p.r + v * q.r + w * r.r, u * p.g + v * q.g + w * r.g, u * p.b + v * q.b + w * r.b };
				int k;
				if (u < 0 || v < 0 || w < 0 || (w == 0 && i + 3 < n))
					continue;
				for (k = 0; k < 3; k++)
					pic[y][x][k] = fminf(255, add ? pic[y][x][k] + is[k] * a : pic[y][x][k] * (1 - a) + is[k] * a);
			}
	}
}

int main(int argc, char **argv)
{
	FILE *f = argc > 1 ? fopen(argv[1], "wb") : NULL;
	int x, y, k;
	if (f == NULL)
		return 1;
	Sky_Draw(20, 1, strip);
	fprintf(f, "P6\n%d %d\n255\n", W, H);
	for (y = 0; y < H; y++)
		for (x = 0; x < W; x++)
			for (k = 0; k < 3; k++)
				fputc((int)(pic[y][x][k] + .5f), f);
	return fclose(f) != 0;
}
