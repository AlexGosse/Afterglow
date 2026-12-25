/* The second screen saver: pipes that grow through a black room, in the colors of the sunset.
 * Plain C that only calculates. It gives triangle strips in screen pixels with a depth, so a menu
 * that draws in 2D can draw them too; it only has to turn on the depth test.
 * Every scene ends after PIPES_SCENE seconds and the next one is seen from elsewhere, because
 * a pipe stands still once it is there, and a still picture is what burns in.
 * Licensed like the rest of Nintendont: GPLv2. */
#ifndef __PIPES_H__
#define __PIPES_H__

#include <math.h>
#include <string.h>

#define PIPES_SIDES	12	// a multiple of 4, so that the pieces meet without a gap
#define PIPES_CORNERS	(PIPES_SIDES * 2 + 2)	// of one strip
#define PIPES_STRIPS	1400	// kept for one scene, 26 corners of 16 bytes each
#define PIPES_LIVE	3	// pipes that grow at the same time
#define PIPES_GROWING	(PIPES_LIVE * 10)	// strips of their unfinished pieces
#define PIPES_X	14	// the room, in cells
#define PIPES_Y	11
#define PIPES_Z	11
#define PIPES_RADIUS	.21f
#define PIPES_BALL	.33f
#define PIPES_SPEED	5.5f	// cells a second
#define PIPES_SCENE	40.f	// seconds until a scene fades out
#define PIPES_FADE	1.2f
#define PIPES_COLORS	6

typedef struct { float x, y, z; unsigned char r, g, b, a; } PipeCorner;	// z: 0 far to 1 near

typedef struct
{
	int cell[3];
	int in, out;	// directions 0 to 5: axis * 2, plus 1 if it goes down that axis; -1: none, an end
	int ball;	// a round joint instead of a bend
	float done;	// how much of this piece is there, 0 to 1
	int color, length;
	int live;
} Pipe;

typedef struct
{
	PipeCorner kept[PIPES_STRIPS][PIPES_CORNERS];
	PipeCorner growing[PIPES_GROWING][PIPES_CORNERS];
	int keptCount, growingCount;	// strips to draw
	float light;	// 0 to 1: cover the picture with black for the rest
	Pipe pipe[PIPES_LIVE];
	unsigned char used[PIPES_X][PIPES_Y][PIPES_Z];
	float time;	// of this scene
	float turn[3][3];	// from the room to the viewer
	int color;
	unsigned int seed;
	int on;
} Pipes;

static inline int Pipes_Random(Pipes *p, int n)
{
	p->seed = p->seed * 1103515245u + 12345u;
	return (int)(((p->seed >> 16) & 0x7FFF) * (unsigned int)n >> 15);
}

static inline float Pipes_Axis(int dir, int axis)
{
	return dir >= 0 && dir >> 1 == axis ? (dir & 1 ? -1.f : 1.f) : 0.f;
}

/* one corner, from a place and a direction it faces, both in the room */
static inline void Pipes_Corner(const Pipes *p, PipeCorner *c, const float at[3], const float n[3], int color)
{
	static const float sunset[PIPES_COLORS][3] = {
		{ 255, 176, 60 }, { 244, 62, 104 }, { 128, 76, 240 }, { 255, 108, 48 }, { 214, 52, 178 }, { 255, 132, 116 } };
	const float room[3] = { PIPES_X * .5f, PIPES_Y * .5f, PIPES_Z * .5f };
	const float distance = 17;
	float v[3], f[3], depth, soft, shine, far_;
	int i, k;
	for (i = 0; i < 3; i++)
	{
		v[i] = f[i] = 0;
		for (k = 0; k < 3; k++)
		{
			v[i] += p->turn[i][k] * (at[k] + .5f - room[k]);
			f[i] += p->turn[i][k] * n[k];
		}
	}
	depth = distance - v[2];	// the room's far corners are at 27, its near ones at 6
	if (depth < 2)
		depth = 2;
	c->x = 320 + v[0] * 660 / depth;
	c->y = 240 - v[1] * 660 / depth;
	c->z = 2 / depth;	// this way it stays right between the corners
	// the light comes from the upper left, behind the viewer
	soft = f[0] * -.42f + f[1] * .60f + f[2] * .68f;
	shine = f[0] * -.23f + f[1] * .33f + f[2] * .916f;	// halfway between the light and the viewer
	soft = soft > 0 ? soft : 0;
	shine = shine > 0 ? shine : 0;
	shine *= shine;
	shine *= shine;
	shine *= shine;
	shine *= shine;
	shine *= shine;
	far_ = 1.3f - depth * .033f;	// what is further away is darker
	far_ = far_ > 1 ? 1 : far_ < .25f ? .25f : far_;
	for (i = 0; i < 3; i++)
	{
		float l = (sunset[color][i] * (.2f + .9f * soft) + 190 * shine) * far_;
		(&c->r)[i] = l > 255 ? 255 : (unsigned char)l;
	}
	c->a = 255;
}

/* where to put the next strip; NULL when there is no room left */
static inline PipeCorner *Pipes_Strip(Pipes *p, int keep)
{
	if (keep)
		return p->keptCount < PIPES_STRIPS ? p->kept[p->keptCount++] : NULL;
	return p->growingCount < PIPES_GROWING ? p->growing[p->growingCount++] : NULL;
}

/* a strip between two rings, each with a middle, two directions for its edge, a radius and how far it faces forward */
typedef struct { float at[3], u[3], v[3], ahead[3], radius, lean; } PipeRing;

static inline void Pipes_Band(Pipes *p, const PipeRing *a, const PipeRing *b, int color, int keep)
{
	PipeCorner *c = Pipes_Strip(p, keep);
	int i, k, n;
	if (c == NULL)
		return;
	for (i = 0; i <= PIPES_SIDES; i++)
	{
		const float w = (i % PIPES_SIDES) * 6.2831853f / PIPES_SIDES, s = sinf(w), t = cosf(w);
		for (n = 0; n < 2; n++)
		{
			const PipeRing *r = n ? b : a;
			const float side = sqrtf(1 - r->lean * r->lean);
			float at[3], face[3];
			for (k = 0; k < 3; k++)
			{
				const float out = r->u[k] * t + r->v[k] * s;
				at[k] = r->at[k] + out * r->radius;
				face[k] = out * side + r->ahead[k] * r->lean;
			}
			Pipes_Corner(p, c++, at, face, color);
		}
	}
}

static inline void Pipes_Straight(Pipes *p, const int cell[3], int dir, float from, float to, int cap, int color, int keep)
{
	PipeRing a, b;
	int k;
	for (k = 0; k < 3; k++)
	{
		const float d = Pipes_Axis(dir, k);
		a.at[k] = cell[k] + d * from;
		b.at[k] = cell[k] + d * to;
		a.u[k] = b.u[k] = k == ((dir >> 1) + 1) % 3;
		a.v[k] = b.v[k] = k == ((dir >> 1) + 2) % 3;
		a.ahead[k] = b.ahead[k] = d;
	}
	a.radius = b.radius = PIPES_RADIUS;
	a.lean = b.lean = 0;
	Pipes_Band(p, &a, &b, color, keep);
	if (cap)	// closes the end that still grows
	{
		a = b;
		a.lean = b.lean = 1;
		b.radius = 0;
		Pipes_Band(p, &a, &b, color, keep);
	}
}

static inline void Pipes_Bend(Pipes *p, const int cell[3], int in, int out, float to, int cap, int color, int keep)
{
	const int parts = 3;
	PipeRing a, b;
	float d1[3], d2[3];
	int i, k;
	for (k = 0; k < 3; k++)
	{
		d1[k] = Pipes_Axis(in, k);
		d2[k] = Pipes_Axis(out, k);
	}
	for (i = 0; i <= parts; i++)
	{
		const float w = i * to / parts * 1.5707963f, s = sinf(w), t = cosf(w);
		for (k = 0; k < 3; k++)
		{
			b.u[k] = d1[k] * s - d2[k] * t;
			b.v[k] = d1[(k + 1) % 3] * d2[(k + 2) % 3] - d1[(k + 2) % 3] * d2[(k + 1) % 3];
			b.at[k] = cell[k] + (d2[k] - d1[k]) * .5f + b.u[k] * .5f;
			b.ahead[k] = d1[k] * t + d2[k] * s;
		}
		b.radius = PIPES_RADIUS;
		b.lean = 0;
		if (i > 0)
			Pipes_Band(p, &a, &b, color, keep);
		a = b;
	}
	if (cap)
	{
		a.lean = b.lean = 1;
		b.radius = 0;
		Pipes_Band(p, &a, &b, color, keep);
	}
}

static inline void Pipes_Ball(Pipes *p, const int cell[3], float size, int color, int keep)
{
	const int parts = 5;
	PipeRing a, b;
	int i, k;
	for (i = 0; i <= parts; i++)
	{
		const float w = i * 3.1415927f / parts;
		b.lean = i == 0 ? -1 : i == parts ? 1 : -cosf(w);
		b.radius = i == 0 || i == parts ? 0 : sinf(w) * PIPES_BALL * size;
		for (k = 0; k < 3; k++)
		{
			b.at[k] = cell[k] + (k == 1 ? b.lean * PIPES_BALL * size : 0);
			b.u[k] = k == 2;
			b.v[k] = k == 0;
			b.ahead[k] = k == 1;
		}
		if (i > 0)
			Pipes_Band(p, &a, &b, color, keep);
		a = b;
	}
}

/* one cell of a pipe, as far as it has grown */
static inline void Pipes_Piece(Pipes *p, const Pipe *q, int keep)
{
	const float d = q->done;
	const int cap = !keep;
	if (q->in >= 0 && q->out >= 0 && !q->ball)
	{
		if (q->in == q->out)
			Pipes_Straight(p, q->cell, q->in, -.5f, d - .5f, cap, q->color, keep);
		else
			Pipes_Bend(p, q->cell, q->in, q->out, d, cap, q->color, keep);
		return;
	}
	// up to the middle, a ball there, and on
	if (q->in >= 0)
		Pipes_Straight(p, q->cell, q->in, -.5f, d < .5f ? d - .5f : 0, cap && d < .5f, q->color, keep);
	if (q->in < 0 || d > .3f)
	{
		const float size = q->in < 0 ? d * 3 : (d - .3f) * 4;
		Pipes_Ball(p, q->cell, size > 1 ? 1 : size, q->color, keep);
	}
	if (q->out >= 0 && d > .5f)
		Pipes_Straight(p, q->cell, q->out, 0, d - .5f, cap, q->color, keep);
}

static inline int Pipes_Free(const Pipes *p, const int cell[3], int dir)
{
	const int size[3] = { PIPES_X, PIPES_Y, PIPES_Z };
	int c[3], k;
	for (k = 0; k < 3; k++)
	{
		c[k] = cell[k] + (int)Pipes_Axis(dir, k);
		if (c[k] < 0 || c[k] >= size[k])
			return 0;
	}
	return !p->used[c[0]][c[1]][c[2]];
}

/* where a pipe leaves the cell it has just entered */
static inline void Pipes_Choose(Pipes *p, Pipe *q)
{
	int i, n = 0, way[6];
	q->out = -1;
	q->ball = 0;
	if (q->length >= 70)	// long enough
		return;
	if (q->in >= 0 && Pipes_Random(p, 100) < 66 && Pipes_Free(p, q->cell, q->in))
	{
		q->out = q->in;
		return;
	}
	for (i = 0; i < 6; i++)
		if (Pipes_Free(p, q->cell, i))	// back is never free
			way[n++] = i;
	if (n > 0)
	{
		q->out = way[Pipes_Random(p, n)];
		q->ball = q->out != q->in && Pipes_Random(p, 4) == 0;
	}
}

static inline void Pipes_New(Pipes *p, Pipe *q)
{
	int i;
	q->live = 0;
	for (i = 0; i < 50; i++)
	{
		q->cell[0] = Pipes_Random(p, PIPES_X);
		q->cell[1] = Pipes_Random(p, PIPES_Y);
		q->cell[2] = Pipes_Random(p, PIPES_Z);
		if (p->used[q->cell[0]][q->cell[1]][q->cell[2]])
			continue;
		q->in = -1;
		q->length = 0;
		Pipes_Choose(p, q);
		if (q->out < 0)
			continue;
		p->used[q->cell[0]][q->cell[1]][q->cell[2]] = 1;
		q->done = 0;
		q->color = p->color;
		p->color = (p->color + 1) % PIPES_COLORS;
		q->live = 1;
		return;
	}
}

static inline void Pipes_Scene(Pipes *p)
{
	const float a = (Pipes_Random(p, 1000) / 1000.f - .5f) * 1.5f + Pipes_Random(p, 4) * 1.5707963f;
	const float b = (Pipes_Random(p, 1000) / 1000.f - .5f) * .9f;
	const float sa = sinf(a), ca = cosf(a), sb = sinf(b), cb = cosf(b);
	const float turn[3][3] = { { ca, 0, sa }, { sb * sa, cb, -sb * ca }, { -cb * sa, sb, cb * ca } };
	int i;
	memcpy(p->turn, turn, sizeof(turn));
	memset(p->used, 0, sizeof(p->used));
	p->keptCount = p->growingCount = 0;
	p->time = 0;
	p->light = 0;
	p->color = Pipes_Random(p, PIPES_COLORS);
	for (i = 0; i < PIPES_LIVE; i++)
		Pipes_New(p, &p->pipe[i]);
}

static inline void Pipes_Start(Pipes *p, unsigned int seed)
{
	p->seed = seed;
	p->on = 1;
	Pipes_Scene(p);
}

/* Once per frame, with the seconds since the last one. Then draw kept[0 to keptCount] and growing[0 to growingCount]. */
static inline void Pipes_Step(Pipes *p, float dt)
{
	// a scene also ends when the next pieces might not fit any more
	const float end = PIPES_SCENE - PIPES_FADE;
	int i, k;
	if (dt < 0 || dt > .1f)
		dt = .1f;
	p->time += dt;
	if (p->time < end && p->keptCount > PIPES_STRIPS - PIPES_GROWING)
		p->time = end;
	if (p->time >= PIPES_SCENE)
		Pipes_Scene(p);
	p->light = p->time > end ? (PIPES_SCENE - p->time) / PIPES_FADE : 1;
	p->growingCount = 0;
	for (i = 0; i < PIPES_LIVE; i++)
	{
		Pipe *const q = &p->pipe[i];
		if (!q->live)
		{
			Pipes_New(p, q);
			continue;
		}
		if (p->time < end)
			q->done += dt * PIPES_SPEED;
		if (q->done >= 1)
		{
			const float more = q->done - 1;
			q->done = 1;
			Pipes_Piece(p, q, 1);
			if (q->out < 0)
			{
				Pipes_New(p, q);
				continue;
			}
			for (k = 0; k < 3; k++)
				q->cell[k] += (int)Pipes_Axis(q->out, k);
			p->used[q->cell[0]][q->cell[1]][q->cell[2]] = 1;
			q->in = q->out;
			q->length++;
			q->done = more;
			Pipes_Choose(p, q);
		}
		Pipes_Piece(p, q, 0);
	}
}

#endif
