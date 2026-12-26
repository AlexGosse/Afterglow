/* Keeps a TV from burning in: the layout drifts slowly while the menu is in use, and
 * after three minutes without input the logo bounces around a black screen, like on old
 * DVD players: straight lines, and another color each time it hits an edge. After five minutes of that the
 * pipes of pipes.h take over, five minutes later the logo again, and so on.
 * No console code in here, so that it can be tested on a PC.
 * Licensed like the rest of Nintendont: GPLv2. */
#ifndef __CALM_H__
#define __CALM_H__

#include <math.h>
#include <stdbool.h>

#define CALM_AFTER	180.f	// seconds without input, unless Calm.after is changed
#define CALM_TURN	300.f	// then the logo and the pipes take turns, this many seconds each
#define CALM_SWITCH	1.f	// seconds to fade out and to fade in between them
#define CALM_FADE	1.f	// seconds to black
#define CALM_WAKE	.3f	// seconds back to the menu
#define CALM_SPEED_X	66.f	// pixels a second; not the same, so that it doesn't keep to one path
#define CALM_SPEED_Y	54.f
#define CALM_EDGE	32.f	// it turns this far from the picture's edge, where a TV cuts off a little
#define CALM_LIGHT	.8f	// brightness of the logo
#define CALM_COLORS	6
#define CALM_SHIFT	4.f	// the layout moves by this many pixels at most
#define CALM_MOVED	12.f	// a hand that holds a Wii Remote still moves the pointer less

typedef struct
{
	double time;	// seconds since the start; a float would stop counting after a few days
	float idle;	// seconds since the last input
	float dark;	// 0: the menu, 1: only the logo
	int dx, dy;	// where the layout is now, in whole pixels so that text stays sharp
	float tint;	// brightness of the background
	bool pipes;	// whose turn it is on the black screen: the logo (false) or the pipes
	float show;	// 0 to 1: brightness of the one whose turn it is
	float x, y, vx, vy;	// the logo's upper left corner and its direction
	float w, h;	// the logo's size
	int color;	// which color it has now, see Calm_Color()
	unsigned int seed;
	float after;	// seconds without input until the screen saver
	int which;	// 0: they take turns, 1: only the logo, 2: only the pipes
} Calm;

static inline float Calm_Random(Calm *c)
{
	c->seed = c->seed * 1103515245u + 12345u;
	return ((c->seed >> 16) & 0x7FFF) / 32768.f;
}

static inline void Calm_Init(Calm *c, unsigned int seed, float w, float h)
{
	const Calm start = { .tint = 1, .w = w, .h = h, .seed = seed, .after = CALM_AFTER };
	*c = start;
}

/* the logo's color now, brightness included: k is 0 for red, 1 for green, 2 for blue */
static inline unsigned char Calm_Color(const Calm *c, int k)
{
	static const unsigned char sunset[CALM_COLORS][3] = {
		{ 255, 196, 92 }, { 255, 98, 120 }, { 164, 112, 255 },
		{ 255, 138, 76 }, { 232, 84, 200 }, { 255, 168, 140 } };
	return (unsigned char)(sunset[c->color][k] * CALM_LIGHT);
}

static inline void Calm_Bounce(float *at, float *speed, float low, float high, bool *hit)
{
	if (*at < low)
	{
		*at = low + low - *at;
		*speed = -*speed;
		*hit = true;
	}
	else if (*at > high)
	{
		*at = high + high - *at;
		*speed = -*speed;
		*hit = true;
	}
}

/* Once per frame, with the seconds since the last one. True if this frame's input only
 * woke the screen, so that the menu must not act on it. */
static inline bool Calm_Step(Calm *c, float dt, bool input)
{
	const float right = 640 - CALM_EDGE - c->w, bottom = 480 - CALM_EDGE - c->h;
	const bool resting = c->idle >= c->after;

	if (dt < 0 || dt > .25f)	// a long wait for the drive is no reason to jump
		dt = .25f;
	c->time += dt;
	// Two cycles of different length, so that the path doesn't repeat for an hour.
	c->dx = (int)floorf(CALM_SHIFT * sinf((float)c->time * 6.2831853f / 240.f) + .5f);
	c->dy = (int)floorf(CALM_SHIFT * sinf((float)c->time * 6.2831853f / 307.f) + .5f);
	c->tint = .95f + .05f * cosf((float)c->time * 6.2831853f / 45.f);

	if (input)
		c->idle = 0;
	else
		c->idle += dt;
	if (c->idle >= c->after)
	{
		if (!resting && c->dark <= 0)
		{
			c->x = CALM_EDGE + Calm_Random(c) * (right - CALM_EDGE);
			c->y = CALM_EDGE + Calm_Random(c) * (bottom - CALM_EDGE);
			c->vx = Calm_Random(c) < .5f ? -CALM_SPEED_X : CALM_SPEED_X;
			c->vy = Calm_Random(c) < .5f ? -CALM_SPEED_Y : CALM_SPEED_Y;
		}
		c->dark += dt / CALM_FADE;
		if (c->dark > 1)
			c->dark = 1;
	}
	else if (c->dark > 0)
	{
		c->dark -= dt / CALM_WAKE;
		if (c->dark < 0)
			c->dark = 0;
	}
	if (c->idle >= c->after)
	{
		float turn;
		while (c->idle >= c->after + 2 * CALM_TURN)	// both had their turn: the logo again
			c->idle -= 2 * CALM_TURN;
		turn = c->idle - c->after;
		c->pipes = turn >= CALM_TURN;
		if (c->pipes)
			turn -= CALM_TURN;
		if (c->which != 0)	// always the same one: it only fades in
		{
			c->pipes = c->which == 2;
			c->show = turn < CALM_SWITCH && c->show < 1 ? turn / CALM_SWITCH : 1;
		}
		else
			c->show = turn < CALM_SWITCH ? turn / CALM_SWITCH : turn > CALM_TURN - CALM_SWITCH ? (CALM_TURN - turn) / CALM_SWITCH : 1;
	}
	if (c->dark > 0)
	{
		bool hit = false;
		c->x += c->vx * dt;
		c->y += c->vy * dt;
		Calm_Bounce(&c->x, &c->vx, CALM_EDGE, right, &hit);
		Calm_Bounce(&c->y, &c->vy, CALM_EDGE, bottom, &hit);
		if (hit)
			c->color = (c->color + 1) % CALM_COLORS;
	}
	return input && resting;
}

#endif
