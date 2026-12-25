/* X25519 follows TweetNaCl (public domain, Bernstein and others). GPL v2 or later. */
#include <string.h>
#include "crypt.h"

static const uint32_t K[64] = {
	0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
	0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
	0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
	0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2 };
#define R(x, n) ((x) >> (n) | (x) << (32 - (n)))
static void block(Sha *s, const unsigned char *p)
{
	uint32_t w[64], v[8], a, b;
	int i;
	for (i = 0; i < 16; i++, p += 4) w[i] = (uint32_t)p[0] << 24 | p[1] << 16 | p[2] << 8 | p[3];
	for (; i < 64; i++) w[i] = w[i-16] + w[i-7] + (R(w[i-15], 7) ^ R(w[i-15], 18) ^ w[i-15] >> 3) + (R(w[i-2], 17) ^ R(w[i-2], 19) ^ w[i-2] >> 10);
	memcpy(v, s->h, 32);
	for (i = 0; i < 64; i++) {
		a = v[7] + (R(v[4], 6) ^ R(v[4], 11) ^ R(v[4], 25)) + ((v[4] & v[5]) ^ (~v[4] & v[6])) + K[i] + w[i];
		b = (R(v[0], 2) ^ R(v[0], 13) ^ R(v[0], 22)) + ((v[0] & v[1]) ^ (v[0] & v[2]) ^ (v[1] & v[2]));
		memmove(v + 1, v, 28);
		v[4] += a; v[0] = a + b;
	}
	for (i = 0; i < 8; i++) s->h[i] += v[i];
}
void sha_start(Sha *s)
{
	static const uint32_t h[8] = { 0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19 };
	memcpy(s->h, h, 32);
	s->n = 0;
}
void sha_add(Sha *s, const void *d, unsigned n)
{
	const unsigned char *p = d;
	unsigned have = s->n & 63, take;
	s->n += n;
	if (have) {
		take = 64 - have < n ? 64 - have : n;
		memcpy(s->b + have, p, take);
		p += take; n -= take;
		if (have + take < 64) return;
		block(s, s->b);
	}
	for (; n >= 64; p += 64, n -= 64) block(s, p);
	memcpy(s->b, p, n);
}
void sha_end(Sha *s, unsigned char out[32])
{
	uint64_t bits = s->n * 8;
	unsigned char z[72] = { 0x80 }, len[8];
	int i, have = s->n & 63;
	for (i = 0; i < 8; i++) len[i] = bits >> (56 - 8 * i);
	sha_add(s, z, (have < 56 ? 56 : 120) - have);
	sha_add(s, len, 8);
	for (i = 0; i < 32; i++) out[i] = s->h[i / 4] >> (24 - 8 * (i % 4));
}
void sha(const void *d, unsigned n, unsigned char out[32]) { Sha s; sha_start(&s); sha_add(&s, d, n); sha_end(&s, out); }
void hmac_start(Sha *s, const unsigned char key[32])
{
	unsigned char p[64];
	int i;
	for (i = 0; i < 64; i++) p[i] = (i < 32 ? key[i] : 0) ^ 0x36;
	sha_start(s); sha_add(s, p, 64);
}
void hmac_end(Sha *s, const unsigned char key[32], unsigned char out[32])
{
	unsigned char p[64], in[32];
	int i;
	sha_end(s, in);
	for (i = 0; i < 64; i++) p[i] = (i < 32 ? key[i] : 0) ^ 0x5c;
	sha_start(s); sha_add(s, p, 64); sha_add(s, in, 32); sha_end(s, out);
}
void hmac(const unsigned char key[32], const void *d, unsigned n, unsigned char out[32]) { Sha s; hmac_start(&s, key); sha_add(&s, d, n); hmac_end(&s, key, out); }
int same32(const unsigned char *a, const unsigned char *b) { int i, d = 0; for (i = 0; i < 32; i++) d |= a[i] ^ b[i]; return !d; }

typedef int64_t gf[16];
static void carry(gf o)
{
	int i;
	int64_t c;
	for (i = 0; i < 16; i++) {
		o[i] += 1LL << 16;
		c = o[i] >> 16;
		o[(i + 1) * (i < 15)] += c - 1 + 37 * (c - 1) * (i == 15);
		o[i] -= c * 65536;
	}
}
static void swap(gf p, gf q, int b)
{
	int64_t t, c = ~((int64_t)b - 1);
	int i;
	for (i = 0; i < 16; i++) { t = c & (p[i] ^ q[i]); p[i] ^= t; q[i] ^= t; }
}
static void pack(unsigned char *o, const gf n)
{
	int i, j, b;
	gf m, t;
	memcpy(t, n, sizeof t);
	carry(t); carry(t); carry(t);
	for (j = 0; j < 2; j++) {
		m[0] = t[0] - 0xffed;
		for (i = 1; i < 15; i++) { m[i] = t[i] - 0xffff - ((m[i-1] >> 16) & 1); m[i-1] &= 0xffff; }
		m[15] = t[15] - 0x7fff - ((m[14] >> 16) & 1);
		b = (m[15] >> 16) & 1;
		m[14] &= 0xffff;
		swap(t, m, 1 - b);
	}
	for (i = 0; i < 16; i++) { o[2*i] = t[i] & 0xff; o[2*i+1] = t[i] >> 8; }
}
static void add(gf o, const gf a, const gf b) { int i; for (i = 0; i < 16; i++) o[i] = a[i] + b[i]; }
static void sub(gf o, const gf a, const gf b) { int i; for (i = 0; i < 16; i++) o[i] = a[i] - b[i]; }
static void mul(gf o, const gf a, const gf b)
{
	int64_t t[31] = { 0 };
	int i, j;
	for (i = 0; i < 16; i++) for (j = 0; j < 16; j++) t[i+j] += a[i] * b[j];
	for (i = 0; i < 15; i++) t[i] += 38 * t[i+16];
	memcpy(o, t, sizeof(gf));
	carry(o); carry(o);
}
static void invert(gf o, const gf i)
{
	gf c;
	int a;
	memcpy(c, i, sizeof c);
	for (a = 253; a >= 0; a--) { mul(c, c, c); if (a != 2 && a != 4) mul(c, c, i); }
	memcpy(o, c, sizeof c);
}
void curve(unsigned char q[32], const unsigned char n[32], const unsigned char p[32])
{
	static const gf k121665 = { 0xdb41, 1 };
	unsigned char z[32];
	gf x, a = { 1 }, b, c = { 0 }, d = { 1 }, e, f;
	int i, r;
	memcpy(z, n, 32);
	z[31] = (n[31] & 127) | 64;
	z[0] &= 248;
	for (i = 0; i < 16; i++) x[i] = p[2*i] + ((int64_t)p[2*i+1] << 8);
	x[15] &= 0x7fff;
	memcpy(b, x, sizeof b);
	for (i = 254; i >= 0; i--) {
		r = (z[i >> 3] >> (i & 7)) & 1;
		swap(a, b, r); swap(c, d, r);
		add(e, a, c); sub(a, a, c); add(c, b, d); sub(b, b, d);
		mul(d, e, e); mul(f, a, a); mul(a, c, a); mul(c, b, e);
		add(e, a, c); sub(a, a, c); mul(b, a, a); sub(c, d, f);
		mul(a, c, k121665); add(a, a, d); mul(c, c, a); mul(a, d, f);
		mul(d, b, x); mul(b, e, e);
		swap(a, b, r); swap(c, d, r);
	}
	invert(c, c);
	mul(a, a, c);
	pack(q, a);
}
void curve_base(unsigned char q[32], const unsigned char n[32]) { static const unsigned char nine[32] = { 9 }; curve(q, n, nine); }

void to_hex(char *out, const unsigned char *d, int n) { static const char h[] = "0123456789abcdef"; while (n--) { *out++ = h[*d >> 4]; *out++ = h[*d++ & 15]; } *out = 0; }
static int nibble(char c) { return c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : -1; }
int from_hex(unsigned char *out, const char *s, int n)
{
	int i, a, b;
	for (i = 0; i < n; i++) {
		if ((a = nibble(s[2*i])) < 0 || (b = nibble(s[2*i+1])) < 0) return 0;
		out[i] = a << 4 | b;
	}
	return 1;
}
int from_base64(unsigned char *out, int cap, const char *s, int len)
{
	static signed char t[256];
	int i, n = 0, bits = 0;
	uint32_t v = 0;
	if (!t['B']) { memset(t, -1, sizeof t); for (i = 0; i < 64; i++) t[(unsigned char)"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"[i]] = i; }
	while (len && s[len-1] == '=') len--;
	for (i = 0; i < len; i++) {
		int d = t[(unsigned char)s[i]];
		if (d < 0) return -1;
		v = v << 6 | d; bits += 6;
		if (bits >= 8) { bits -= 8; if (n == cap) return -1; out[n++] = v >> bits; }
	}
	return n;
}
