/* The sound: a processor of its own (SPC700) with 64 KB and the chip with eight voices (S-DSP). Both run only when the
 * main processor looks at them or the picture is finished, the voices one after another for as long as nothing changes. */
#include "gauss.h"

typedef struct
{
	U16 pitch, count, block, env, hidden;	/* count: 12 bits between samples; hidden: the envelope before it was cut */
	U8 at, state, delay, header;		/* at: which 2 bytes of the block are next (1 3 5 7) */
	U8 kon, bufAt;
	I16 out;
	I16 buf[24];				/* the last 12 samples, twice */
} Voice;
enum { ATTACK, DECAY, SUSTAIN, RELEASE };

typedef struct
{
	U8 ram[0x10000 + 16];
	U8 dsp[128];
	Voice v[8];
	U8 behindRom[64];		/* what is in ram there while the ROM is seen */
	U32 clock;			/* SPC700 clocks, wraps around */
	U32 dspClock;			/* the sound is made until then */
	U32 part;			/* of a clock, << 20 */
	U64 seen;			/* master clocks */
	U32 a, x, y, sp, pc, psw;
	U8 in[4], out[4], stopped, control, dspAt, timerOut[3], timerTarget[3], timerDiv[3];
	U32 timerSeen[3];
	U32 counter;
	U32 even;
	U16 noise, echoAt, echoLen;
	I16 fir[2][16];			/* the last 8, twice */
	U8 firAt;
} Apu;
static Apu A;
static U32 apuRate;			/* SPC clocks for a master clock, << 20 */

#define SOUND_MAX 2048
static I16 made[SOUND_MAX][2];
static U32 madeN;

static const U8 bootRom[64] = {
	0xCD,0xEF,0xBD,0xE8,0x00,0xC6,0x1D,0xD0,0xFC,0x8F,0xAA,0xF4,0x8F,0xBB,0xF5,0x78,0xCC,0xF4,0xD0,0xFB,0x2F,0x19,0xEB,0xF4,0xD0,0xFC,0x7E,0xF4,0xD0,0x0B,0xE4,0xF5,
	0xCB,0xF4,0xD7,0x00,0xFC,0xD0,0xF3,0xAB,0x01,0x10,0xEF,0x7E,0xF4,0x10,0xEB,0xBA,0xF6,0xDA,0x00,0xBA,0xF4,0xC4,0xF4,0xDD,0x5D,0xD0,0xDB,0x1F,0x00,0x00,0xC0,0xFF };

/* ---------------------------------------------------------------- the chip */
#define COUNTER 30720
static const U16 rates[32] = { 0, 2048, 1536, 1280, 1024, 768, 640, 512, 384, 320, 256, 192, 160, 128, 96, 80, 64, 48, 40, 32, 24, 20, 16, 12, 10, 8, 6, 5, 4, 3, 2, 1 };
static const U16 rateOff[32] = { 0, 0, 1040, 536, 0, 1040, 536, 0, 1040, 536, 0, 1040, 536, 0, 1040, 536, 0, 1040, 536, 0, 1040, 536, 0, 1040, 536, 0, 1040, 536, 0, 1040, 536, 0 };

INLINE I32 clamp(I32 v) { return UNLIKELY(v != (I16)v) ? v < 0 ? -0x8000 : 0x7FFF : v; }
/* in how many samples a rate's time has come, 0: now */
INLINE U32 dueIn(U32 counter, U32 rate) { return rate == 0 ? ~0u : (counter + rateOff[rate]) % rates[rate]; }

#if defined(__powerpc__) && (defined(HW_RVL) || defined(GEKKO)) && BIG && !defined(AFTERGLOW_PORTABLE)
#define AG_PPC_DSP
extern void ag_snes_brr(I16 *, U32, U32);
extern void ag_snes_echo(U8 *, U16 *, const I32 (*)[32], const I32 (*)[32], I16 (*)[2], U32, U32, const U8 *);
#endif

INLINE void decode(Voice *v)
{
	const U32 h = v->header;
	const U32 bytes = A.ram[(U16)(v->block + v->at)] << 8 | A.ram[(U16)(v->block + v->at + 1)];
	I16 *const b = v->buf + v->bufAt;
#ifdef AG_PPC_DSP
	ag_snes_brr(b, bytes, h);
#else
	const U32 shift = h >> 4;
	I32 old = b[11] >> 1, older = b[10] >> 1;
	int i;
	for (i = 0; i < 4; i++)
	{
		I32 s = (I32)(bytes << (16 + i * 4)) >> 28;
		s = shift <= 12 ? (s << shift) >> 1 : (s >> 3) << 11;
		switch (h >> 2 & 3)
		{
		case 1: s += old + (-old >> 4); break;
		case 2: s += 2 * old + ((-3 * old) >> 5) - older + (older >> 4); break;
		case 3: s += 2 * old + ((-13 * old) >> 6) - older + ((3 * older) >> 4); break;
		}
		s = (I16)(clamp(s) * 2);
		b[i] = s;
		b[i + 12] = s;		/* for bufAt 0 to 8 both lie in the 24 */
		older = old;
		old = s >> 1;
	}
#endif
	v->bufAt = v->bufAt == 8 ? 0 : v->bufAt + 4;
}

/* which rate the envelope goes at, in its state */
INLINE U32 envRate(const Voice *v, const U8 *r)
{
	if (v->state == RELEASE)
		return 31;
	if (r[5] & 0x80)
		return v->state == ATTACK ? (r[5] & 15) * 2 + 1 : v->state == DECAY ? (r[5] >> 4 & 7) * 2 + 16 : r[6] & 31;
	return r[7] & 0x80 ? r[7] & 31 : 31;
}

#ifdef AG_PPC_DSP
_Static_assert(__builtin_offsetof(Voice, env) == 6 && __builtin_offsetof(Voice, hidden) == 8 &&
               __builtin_offsetof(Voice, state) == 11 && ATTACK == 0 && DECAY == 1 &&
               SUSTAIN == 2 && RELEASE == 3, "audio.S envelope layout");
extern void ag_snes_env(Voice *, const U8 *, U32);
#define envStep ag_snes_env

/* The DSP computes a hidden envelope every sample, even when the rate
 * clock holds the audible level. Batch only if the state cannot change
 * before the next clock, and bent gain keeps the same increment. */
INLINE bool stableEnvelope(const Voice *v, const U8 *r)
{
	const U32 e = v->env;
	if (r[5] & 0x80)
	{
		if (v->state == ATTACK) return e + ((r[5] & 15) == 15 ? 1024 : 32) <= 0x7ff;
		if (v->state == DECAY) return ((e - ((e + 255) >> 8)) >> 8) != r[6] >> 5;
		return v->state == SUSTAIN;
	}
	if (v->state != SUSTAIN) return false;
	if (r[7] < 0xe0) return true;
	const bool low = v->hidden < 0x600;
	return low == (e + (low ? 32 : 8) < 0x600);
}
#else
static void envStep(Voice *v, const U8 *r, bool now_)	/* once a sample; now_: its time has come */
{
	I32 e = v->env;
	U32 level = r[6] >> 5;
	if (v->state == RELEASE)
	{
		v->env = e < 8 ? 0 : e - 8;
		return;
	}
	if (r[5] & 0x80)
	{
		if (v->state == ATTACK)
			e += (r[5] & 15) == 15 ? 1024 : 32;
		else
			e -= ((e - 1) >> 8) + 1;
	}
	else
	{
		const U32 g = r[7];
		level = g >> 5;
		if (!(g & 0x80))
			e = (g & 0x7F) << 4;
		else switch (g >> 5 & 3)
		{
		case 0: e -= 32; break;
		case 1: e -= ((e - 1) >> 8) + 1; break;
		case 2: e += 32; break;
		case 3: e += v->hidden < 0x600 ? 32 : 8; break;
		}
	}
	if (v->state == DECAY && (U32)(e >> 8) == level)
		v->state = SUSTAIN;
	v->hidden = e;
	if ((U32)e > 0x7FF)
	{
		e = e < 0 ? 0 : 0x7FF;
		if (v->state == ATTACK)
			v->state = DECAY;
	}
	if (now_)
		v->env = e;
}
#endif

#define RUN 32
/* On Broadway dcbz clears eight complete cache lines per stereo buffer. */
static I32 mix[2][RUN] __attribute__((aligned(32)));
static I32 echo[2][RUN] __attribute__((aligned(32)));
static I16 noises[RUN], voiceOut[2][RUN];
#ifdef AG_PPC_DSP
extern U32 ag_snes_prepare(I32 (*)[RUN], I32 (*)[RUN], I16 *, U32, U32, U32, U32);
extern void ag_snes_mix(const I16 *, U32, I32 (*)[RUN], I32 (*)[RUN], I32, I32);
extern U64 ag_snes_gauss(const I16 *, U32, U32, U32, const I16 *, I16 *, U32, U32);
extern U64 ag_snes_gauss_mod(const I16 *, U32, U32, U32, const I16 *, I16 *, U32, const I16 *);
extern U64 ag_snes_noise(const I16 *, U32, U32, U32, I16 *, U32, U32);
extern U64 ag_snes_noise_mod(const I16 *, U32, U32, U32, I16 *, U32, U32, const I16 *);
#endif

INLINE void advanceBlock(Voice *v, const U8 *r, U32 bit)
{
	decode(v);
	if (v->at >= 7)
	{
		if (v->header & 1)
		{
			const U32 dir = (A.dsp[0x5D] << 8) + r[4] * 4 + 2;
			v->block = A.ram[dir & 0xFFFF] | A.ram[(dir + 1) & 0xFFFF] << 8;
			A.dsp[0x7C] |= bit;
		}
		else
			v->block += 9;
		v->at = 1;
	}
	else
		v->at += 2;
}

static void voiceRun(int n, U32 count, bool noise, const I16 *mod, I16 *outs)
{
	Voice *const v = &A.v[n];
	U8 *const r = &A.dsp[n << 4];
	const U32 bit = 1u << n;
	const I32 vl = (I8)r[0], vr = (I8)r[1];
	const bool off = A.dsp[0x5C] & bit, reset = A.dsp[0x6C] & 0x80, wet = A.dsp[0x4D] & bit;
	U32 i, rate = envRate(v, r), due = dueIn(A.counter, rate), even = A.even, state = v->state;
	I32 s = 0;
	if (v->env == 0 && v->state == RELEASE && v->delay == 0 && !v->kon)
	{
		/* silent until the next key */
		memset(outs, 0, count * 2);
		v->out = 0;
		r[8] = r[9] = 0;
		return;
	}
	i = 0;
#ifdef AG_PPC_DSP
	/* Direct gain takes effect after one sample. Otherwise stop at
	 * the next envelope tick or BRR refill, whichever comes first. */
	const bool direct = !((r[5] | r[7]) & 0x80);
	if (count >= 2 && !off && !reset && !v->kon && !v->delay &&
		v->pitch <= 0x3FFF && (!direct || state == ATTACK || state == SUSTAIN))
	{
		while (i < count)
		{
			v->header = A.ram[v->block];
			if ((v->header & 3) == 1 || (!direct && !stableEnvelope(v, r)))
				break;
			const U32 span = !direct && due < count - i ? due + 1 : count - i;
			const U32 next = direct ? r[7] << 4 : v->env;
			/* Noise replaces the sample but still consumes the BRR stream. */
			U64 result;
			if (mod)
				result = noise
					? ag_snes_noise_mod(noises + i, v->count, v->pitch, v->env, outs + i, span, next, mod + i)
					: ag_snes_gauss_mod(v->buf + v->bufAt, v->count, v->pitch,
						v->env | (next << 16), gauss, outs + i, span, mod + i);
			else
				result = noise
					? ag_snes_noise(noises + i, v->count, v->pitch, v->env, outs + i, span, next)
					: ag_snes_gauss(v->buf + v->bufAt, v->count, v->pitch, v->env, gauss, outs + i, span, next);
			const U32 done = result >> 32;
			i += done;
			if (direct)
				v->hidden = v->env = next;
			else
			{
				envStep(v, r, done > due);
				due = done > due ? rates[rate] - 1u : due - done;
			}
			if (result & 0x10000)
				advanceBlock(v, r, bit);
			v->count = (U16)result;
		}
		if (i == count)
			s = outs[i - 1];
	}
#endif
	for (; i < count; i++, even ^= 1)
	{
		U32 pitch = v->pitch;
		if (mod != NULL)
			pitch += ((mod[i] >> 5) * (I32)pitch) >> 10;
		v->header = A.ram[v->block];
		if (UNLIKELY(v->delay != 0))
		{
			if (v->delay == 5)
			{
				const U32 dir = (A.dsp[0x5D] << 8) + r[4] * 4;
				v->block = A.ram[dir & 0xFFFF] | A.ram[(dir + 1) & 0xFFFF] << 8;
				v->at = 1;
				v->bufAt = 0;
				v->header = 0;
				A.dsp[0x7C] &= ~bit;
			}
			v->env = v->hidden = 0;
			v->delay--;
			v->count = v->delay > 0 && v->delay < 4 ? 0x4000 : 0;
			pitch = 0;
		}
		if (v->env == 0)
			s = 0;
		else if (noise)
			s = (((I16)(noises[i] * 2) * v->env) >> 11) & ~1;
		else
		{
			const I16 *const b = v->buf + v->bufAt + (v->count >> 12);
			const U32 f = v->count >> 4 & 0xFF;
			s = ((gauss[255 - f] * b[0]) >> 11) + ((gauss[511 - f] * b[1]) >> 11) + ((gauss[256 + f] * b[2]) >> 11);
			s = clamp((I16)s + ((gauss[f] * b[3]) >> 11)) & ~1;
			s = ((s * v->env) >> 11) & ~1;
		}
		if (reset || (v->header & 3) == 1)
		{
			v->state = RELEASE;
			v->env = 0;
		}
		if (even)
		{
			if (off)
				v->state = RELEASE;
			if (v->kon)
			{
				v->delay = 5;
				v->state = ATTACK;
				v->kon = 0;
			}
		}
		if (v->state != state)
		{
			state = v->state;
			rate = envRate(v, r);
			due = dueIn((A.counter + COUNTER - i) % COUNTER, rate);
		}
		if (v->delay == 0)
		{
			envStep(v, r, due == 0);
			if (v->state != state)
			{
				state = v->state;
				rate = envRate(v, r);
				due = dueIn((A.counter + COUNTER - i) % COUNTER, rate);
				if (due == 0)
					due = rates[rate];
			}
		}
		due = due == 0 ? rates[rate] - 1u : due - 1;
		if (v->count >= 0x4000)
			advanceBlock(v, r, bit);
		pitch += v->count & 0x3FFF;
		v->count = pitch > 0x7FFF ? 0x7FFF : pitch;
		outs[i] = s;
#ifndef AG_PPC_DSP
		if (s != 0)
		{
			const I32 l = (s * vl) >> 7, q = (s * vr) >> 7;
			mix[0][i] = clamp(mix[0][i] + l);
			mix[1][i] = clamp(mix[1][i] + q);
			if (wet)
			{
				echo[0][i] = clamp(echo[0][i] + l);
				echo[1][i] = clamp(echo[1][i] + q);
			}
		}
#endif
	}
#ifdef AG_PPC_DSP
	/* The 11-bit envelope keeps the voice samples in signed 16-bit range.
	 * Only the next voice can observe the updated mix and echo buffers. */
	ag_snes_mix(outs, count, mix, wet ? echo : NULL, vl, vr);
#endif
	v->out = s;
	r[8] = v->env >> 4;
	r[9] = s >> 8;
}

static void echoRun(U32 count)
{
#ifdef AG_PPC_DSP
	const U32 room = SOUND_MAX - madeN;
	_Static_assert(RUN == 32 && __builtin_offsetof(Apu, fir) == __builtin_offsetof(Apu, echoAt) + 4 &&
		__builtin_offsetof(Apu, firAt) == __builtin_offsetof(Apu, echoAt) + 68, "echo buffer layout");
	ag_snes_echo(A.ram, &A.echoAt, mix, echo, made + madeN, room, count, A.dsp);
	madeN += count < room ? count : room;
#else
	const I32 ml = (I8)A.dsp[0x0C], mr = (I8)A.dsp[0x1C], el = (I8)A.dsp[0x2C], er = (I8)A.dsp[0x3C], fb = (I8)A.dsp[0x0D];
	const bool mute = A.dsp[0x6C] & 0x40, write = !(A.dsp[0x6C] & 0x20);
	I32 c[8];
	U32 i, k;
	int s;
	for (k = 0; k < 8; k++)
		c[k] = (I8)A.dsp[k << 4 | 15];
	for (i = 0; i < count; i++)
	{
		const U32 at = ((A.dsp[0x6D] << 8) + A.echoAt) & 0xFFFF;
		I32 sum[2];
		A.firAt = (A.firAt + 1) & 7;
		for (s = 0; s < 2; s++)
		{
			U8 *const p = A.ram + ((at + s * 2) & 0xFFFF);
			I16 *const f = A.fir[s] + A.firAt;
			I32 t;
			f[0] = f[8] = (I16)LE16(p) >> 1;
			t = ((f[1] * c[0]) >> 6) + ((f[2] * c[1]) >> 6) + ((f[3] * c[2]) >> 6) + ((f[4] * c[3]) >> 6) + ((f[5] * c[4]) >> 6) + ((f[6] * c[5]) >> 6) + ((f[7] * c[6]) >> 6);
			sum[s] = clamp((I16)t + ((f[8] * c[7]) >> 6)) & ~1;
			if (write)
				PUT16(p, (U16)(clamp(echo[s][i] + (I16)((sum[s] * fb) >> 7)) & ~1));
		}
		if (madeN < SOUND_MAX)
		{
			made[madeN][0] = mute ? 0 : clamp(((mix[0][i] * ml) >> 7) + ((sum[0] * el) >> 7));
			made[madeN][1] = mute ? 0 : clamp(((mix[1][i] * mr) >> 7) + ((sum[1] * er) >> 7));
			madeN++;
		}
		if (A.echoAt == 0)
			A.echoLen = (A.dsp[0x7D] & 15) * 2048;
		A.echoAt += 4;
		if (A.echoAt >= A.echoLen)
			A.echoAt = 0;
	}
#endif
}

INLINE void dspPrepare(U32 count)
{
	const U32 rate = A.dsp[0x6C] & 31;
	U32 due = dueIn(A.counter, rate), z = A.noise;
#ifdef AG_PPC_DSP
	_Static_assert(sizeof(mix) == 256 && sizeof(echo) == 256, "audio.S stereo buffer sizes");
	A.noise = ag_snes_prepare(mix, echo, noises, count, z, due, rates[rate]);
#else
	U32 i;
	memset(mix, 0, sizeof(mix));
	memset(echo, 0, sizeof(echo));
	for (i = 0; i < count; i++)
	{
		noises[i] = z;
		if (due == 0)
		{
			z = z >> 1 | ((z ^ z >> 1) & 1) << 14;
			due = rates[rate];
		}
		due--;
	}
	A.noise = z;
#endif
}

static void dspRun(U32 count)
{
	const U32 noise = A.dsp[0x3D], mod = A.dsp[0x2D] & ~1u;
	int n;
	dspPrepare(count);
	for (n = 0; n < 8; n++)
		voiceRun(n, count, noise >> n & 1, mod >> n & 1 ? voiceOut[(n - 1) & 1] : NULL, voiceOut[n & 1]);
	echoRun(count);
	A.counter = (A.counter + COUNTER - count) % COUNTER;
	A.even ^= count & 1;
}

static void dspSync(U32 clock)
{
	I32 n = (I32)(clock - A.dspClock) >> 5;
	while (n > 0)
	{
		const U32 k = n > RUN ? RUN : n;
		dspRun(k);
		A.dspClock += k << 5;
		n -= k;
	}
}

static void dspWrite(U32 at, U32 v, U32 clock)
{
	if (at >= 0x80)
		return;
	dspSync(clock);
	A.dsp[at] = v;
	switch (at & 15)
	{
	case 2: case 3:
		if (at < 0x80)
			A.v[at >> 4].pitch = (A.dsp[at & 0x72] | A.dsp[(at & 0x72) | 1] << 8) & 0x3FFF;
		break;
	case 12:
		if (at == 0x4C)
		{
			int i;
			for (i = 0; i < 8; i++)
				A.v[i].kon = v >> i & 1;
		}
		else if (at == 0x7C)
			A.dsp[0x7C] = 0;
		break;
	}
}

/* ---------------------------------------------------------------- its processor's registers */
static void timerSync(int i, U32 clock)
{
	const int sh = i == 2 ? 4 : 7;
	const U32 n = (clock >> sh) - (A.timerSeen[i] >> sh);
	A.timerSeen[i] = clock;
	if (n != 0 && (A.control >> i & 1))
	{
		const U32 target = A.timerTarget[i] ? A.timerTarget[i] : 256;
#ifdef AG_PPC_DSP
		/* A new target can be below the current divider. In that case
		 * the timer must wrap once before the next match can count.
		 * Most polls need no division. Share one quotient for the
		 * four-bit output and the remaining divider ticks. */
		U32 d, ticks, consumed, out = A.timerOut[i];
		__asm__("cmplw %4,%6\n\t"
		        "add %0,%4,%5\n\t"
		        "blt 1f\n\t"
		        "cmplwi %0,256\n\t"
		        "blt 2f\n\t"
		        "addi %0,%0,-256\n"
		        "1: cmplw %0,%6\n\t"
		        "blt 2f\n\t"
		        "bgt 3f\n\t"
		        "li %0,0\n\t"
		        "addi %3,%3,1\n\t"
		        "b 4f\n"
		        "3: divwu %1,%0,%6\n\t"
		        "mullw %2,%1,%6\n\t"
		        "add %3,%3,%1\n\t"
		        "subf %0,%2,%0\n\t"
		        "4: clrlwi %3,%3,28\n"
		        "2:"
		        : "=&b"(d), "=&r"(ticks), "=&r"(consumed), "+b"(out)
		        : "r"(A.timerDiv[i]), "r"(n), "r"(target) : "cr0");
		A.timerOut[i] = out;
#else
		U32 d = A.timerDiv[i] + n;
		if (A.timerDiv[i] >= target)	/* the target was put below it: once around */
		{
			if (d < 256 + target)
			{
				A.timerDiv[i] = d;
				if (d < 256)
					return;
				A.timerDiv[i] = d - 256;
				return;
			}
			d -= 256;
		}
		if (d >= target)
		{
			A.timerOut[i] = (A.timerOut[i] + d / target) & 15;
			d %= target;
		}
#endif
		A.timerDiv[i] = d;
	}
}

static U32 ioRead(U32 at, U32 clock)
{
	switch (at)
	{
	case 0xF2: return A.dspAt;
	case 0xF3:
		if ((A.dspAt & 0x0F) == 8 || (A.dspAt & 0x0F) == 9 || (A.dspAt & 0x7F) == 0x7C)
			dspSync(clock);
		return A.dsp[A.dspAt & 0x7F];
	case 0xF4: case 0xF5: case 0xF6: case 0xF7: return A.in[at - 0xF4];
	case 0xF8: case 0xF9: return A.ram[at];
	case 0xFD: case 0xFE: case 0xFF:
	{
		U32 v;
		timerSync(at - 0xFD, clock);
		v = A.timerOut[at - 0xFD];
		A.timerOut[at - 0xFD] = 0;
		return v;
	}
	}
	return 0;
}

static void seeRom(bool yes)
{
	if (yes == (A.control >> 7))
		return;
	if (yes)
	{
		memcpy(A.behindRom, A.ram + 0xFFC0, 64);
		memcpy(A.ram + 0xFFC0, bootRom, 64);
	}
	else
		memcpy(A.ram + 0xFFC0, A.behindRom, 64);
}

static void ioWrite(U32 at, U32 v, U32 clock)
{
	int i;
	if (at >= 0xFFC0)
	{
		if (A.control & 0x80)
			A.behindRom[at - 0xFFC0] = v;
		else
			A.ram[at] = v;
		return;
	}
	A.ram[at] = v;
	switch (at)
	{
	case 0xF1:
		for (i = 0; i < 3; i++)
		{
			timerSync(i, clock);
			if (!(A.control >> i & 1) && (v >> i & 1))
				A.timerDiv[i] = A.timerOut[i] = 0;
		}
		if (v & 0x10) A.in[0] = A.in[1] = 0;
		if (v & 0x20) A.in[2] = A.in[3] = 0;
		seeRom(v >> 7);
		A.control = v & 0x87;
		break;
	case 0xF2: A.dspAt = v; break;
	case 0xF3: dspWrite(A.dspAt, v, clock); break;
	case 0xF4: case 0xF5: case 0xF6: case 0xF7: A.out[at - 0xF4] = v; break;
	case 0xFA: case 0xFB: case 0xFC:
		timerSync(at - 0xFA, clock);
		A.timerTarget[at - 0xFA] = v;
		break;
	}
}

#include "spc.h"

static void apu_sync(void)
{
	const U64 t = S.clock + now();
	const U64 d = t - A.seen;
	if ((I32)now() < 0 || t <= A.seen)
		return;
	A.seen = t;
	{
		const U64 n = d * apuRate + A.part;
		const I32 clocks = (I32)(n >> 20) ;
		A.part = n & 0xFFFFF;
		spcGo(clocks);
	}
}

static U32 apu_read(U32 port)
{
	apu_sync();
	return A.out[port];
}

static void apu_write(U32 port, U32 v)
{
	apu_sync();
	A.in[port] = v;
}

static void apu_reset(void)
{
	memset(&A, 0, sizeof(A));
	memcpy(A.ram + 0xFFC0, bootRom, 64);
	A.control = 0x80;
	A.pc = 0xFFC0;
	A.sp = 0xFF;
	A.psw = 2;
	A.noise = 0x4000;
	A.even = 1;
	A.dsp[0x6C] = 0xE0;
	A.dsp[0x7C] = 0xFF;
	A.seen = S.clock + (now() > 0x7FFFFFFF ? 0 : now());
	madeN = 0;
	spcOwed = 0;
}
