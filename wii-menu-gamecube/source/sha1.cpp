#include <string.h>
#include "sha1.h"
static inline u32 rol(u32 x, int n) { return (x << n) | (x >> (32 - n)); }
static void block(u32 s[5], const u8 *p)
{
	u32 w[80];
	for (int i = 0; i < 16; i++, p += 4)
		w[i] = (u32)p[0] << 24 | (u32)p[1] << 16 | (u32)p[2] << 8 | p[3];
	for (int i = 16; i < 80; i++) w[i] = rol(w[i-3] ^ w[i-8] ^ w[i-14] ^ w[i-16], 1);
	u32 a = s[0], b = s[1], c = s[2], d = s[3], e = s[4];
	for (int i = 0; i < 80; i++) {
		u32 f, k;
		if (i < 20)      { f = (b & c) | (~b & d);          k = 0x5a827999; }
		else if (i < 40) { f = b ^ c ^ d;                   k = 0x6ed9eba1; }
		else if (i < 60) { f = (b & c) | (b & d) | (c & d); k = 0x8f1bbcdc; }
		else             { f = b ^ c ^ d;                   k = 0xca62c1d6; }
		u32 t = rol(a, 5) + f + e + k + w[i];
		e = d; d = c; c = rol(b, 30); b = a; a = t;
	}
	s[0] += a; s[1] += b; s[2] += c; s[3] += d; s[4] += e;
}
void calc_sha1(const u8 *data, u32 len, u8 out[20])
{
	u32 s[5] = { 0x67452301, 0xefcdab89, 0x98badcfe, 0x10325476, 0xc3d2e1f0 };
	u8 tail[128] = { 0 };
	u32 full = len & ~63u, rest = len - full, n = rest < 56 ? 64 : 128;
	for (u32 i = 0; i < full; i += 64) block(s, data + i);
	memcpy(tail, data + full, rest);
	tail[rest] = 0x80;
	tail[n-5] = len >> 29; tail[n-4] = len >> 21; tail[n-3] = len >> 13; tail[n-2] = len >> 5; tail[n-1] = len << 3;
	for (u32 i = 0; i < n; i += 64) block(s, tail + i);
	for (int i = 0; i < 20; i++) out[i] = s[i / 4] >> (24 - 8 * (i % 4));
}
