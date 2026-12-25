#include <string.h>
#include <stdio.h>
#include "net.h"
enum { HEAD = 8, CONN = 0x91C, SSID = 0x7C4, SSID_LEN = 0x7E5, SEC = 0x7E9, KEY_LEN = 0x7ED, KEY_HEX = 0x7EE, KEY = 0x7F0 };
enum { WIRED = 1, AUTO_DNS = 2, AUTO_IP = 4, TESTED = 32, SELECTED = 128 };

static int be16(const unsigned char *p) { return p[0] << 8 | p[1]; }
static const unsigned char *conn(const unsigned char *c, int i) { return c + HEAD + i * CONN; }

/* one entry: length, strength, address (6), name length, name (32, zero filled), capabilities, ..., channel at 54,
   length of the extra information at 60, the information itself from 62 */
static int entry(const unsigned char *e)
{
	int i, n = be16(e + 10), ch = be16(e + 54);
	if (ch < 1 || ch > 14) ch = be16(e + 50); /* Dolphin leaves out four bytes before it */
	if (n < 1 || n > 32 || ch < 1 || ch > 14) return 0;
	for (i = 0; i < 32; i++)
		if ((i < n) != (e[12 + i] != 0)) return 0;
	return 1;
}

static int security(const unsigned char *e, const unsigned char *end)
{
	const unsigned char *p = e + 62, *q;
	int len = be16(e + 60), wpa = 0, i, n;
	if (len > 0 && p + len < end) end = p + len;
	for (; p + 2 <= end && p + 2 + p[1] <= end; p += 2 + p[1]) {
		if (p[0] == 48 && p[1] >= 12) { /* WPA2 or WPA3: group cipher, pairwise ciphers, ways to sign in */
			int aes = 0, psk = 0;
			q = p + 8; n = q[0] | q[1] << 8; q += 2;
			for (i = 0; i < n && q + 4 <= p + 2 + p[1]; i++, q += 4) if (q[3] == 4) aes = 1;
			if (q + 2 > p + 2 + p[1]) return SEC_WPA2;
			n = q[0] | q[1] << 8; q += 2;
			if (!n) return SEC_WPA2;
			for (i = 0; i < n && q + 4 <= p + 2 + p[1]; i++, q += 4) if (q[3] == 2) psk = 1;
			if (!psk) return SEC_WPA3; /* the Wii only knows the password kind */
			if (aes) return SEC_WPA2;
		}
		if (p[0] == 221 && p[1] >= 12 && !memcmp(p + 2, "\0\x50\xf2\1", 4)) {
			q = p + 12; n = q[0] | q[1] << 8; q += 2; wpa = SEC_WPA;
			for (i = 0; i < n && q + 4 <= p + 2 + p[1]; i++, q += 4) if (q[3] == 4) wpa = SEC_WPA_AES;
		}
	}
	if (wpa) return wpa;
	return be16(e + 44) & 0x10 ? SEC_ASK : SEC_OPEN;
}

int net_parse(const unsigned char *s, int size, Net *out, int max)
{
	int at[64], n = 0, i, j, k, count = 0;
	for (i = 2; i + 62 <= size && n < 64; i += 2)
		if (entry(s + i)) { at[n++] = i; i += 60; }
	for (i = 0; i < n; i++) {
		const unsigned char *e = s + at[i];
		int st = e[3], len = be16(e + 10);
		Net t;
		memset(&t, 0, sizeof t);
		memcpy(t.name, e + 12, len);
		t.len = len; t.slot = -1;
		t.bars = st >= 0xC4 ? 4 : st >= 0xB5 ? 3 : st >= 0xAB ? 2 : 1;
		t.sec = security(e, s + (i + 1 < n ? at[i + 1] : size));
		for (j = 0; j < count; j++) if (out[j].len == len && !memcmp(out[j].name, t.name, len)) break;
		if (j < count) { if (out[j].bars >= t.bars) continue; memmove(out + j, out + j + 1, (count - j - 1) * sizeof *out); count--; }
		for (j = 0; j < count && out[j].bars >= t.bars; j++);
		if (j >= max) continue;
		k = count < max ? count++ : max - 1;
		for (; k > j; k--) out[k] = out[k - 1];
		out[j] = t;
	}
	return count;
}

int cfg_valid(const unsigned char *c)
{
	int i, any = 0;
	for (i = 0; i < 3; i++) {
		const unsigned char *k = conn(c, i);
		if (k[SSID_LEN] > 32 || k[KEY_LEN] > 64) return 0;
		any |= k[0];
	}
	(void)any;
	return 1;
}
int cfg_selected(const unsigned char *c)
{
	int i;
	for (i = 0; i < 3; i++) if (conn(c, i)[0] & SELECTED) return i;
	return -1;
}
int cfg_find(const unsigned char *c, const char *name, int len)
{
	int i;
	for (i = 0; i < 3; i++) {
		const unsigned char *k = conn(c, i);
		if (k[0] && !(k[0] & WIRED) && k[SSID_LEN] == len && !memcmp(k + SSID, name, len)) return i;
	}
	return -1;
}
int cfg_place(const unsigned char *c, const char *name, int len)
{
	int i = cfg_find(c, name, len);
	if (i >= 0) return i;
	for (i = 0; i < 3; i++) if (conn(c, i)[0] == 0) return i;
	for (i = 2; i >= 0; i--) if (!(conn(c, i)[0] & SELECTED)) return i;
	return 2;
}
static int hex(const char *s) { for (; *s; s++) if (!strchr("0123456789abcdefABCDEF", *s)) return 0; return 1; }
const char *key_problem(const char *key, int sec)
{
	int n = strlen(key);
	if (sec == SEC_OPEN) return NULL;
	if (sec == SEC_WPA3) return "This network only allows WPA3, which the Wii can't use.";
	if (sec == SEC_WEP) return n == 5 || n == 13 || ((n == 10 || n == 26) && hex(key)) ? NULL : "This password has 5, 13, 10 or 26 characters.";
	if (sec == SEC_ASK && n == 5) return NULL;
	return n >= 8 && n <= 63 ? NULL : "A Wi-Fi password has 8 to 63 characters.";
}
void cfg_select(unsigned char *c, int slot)
{
	int i;
	for (i = 0; i < 3; i++) c[HEAD + i * CONN] &= ~SELECTED;
	c[HEAD + slot * CONN] |= SELECTED | TESTED;
	c[4] = c[HEAD + slot * CONN] & WIRED ? 2 : 1;
}
void cfg_save(unsigned char *c, int slot, const char *name, int len, const char *key, int sec)
{
	unsigned char *k = c + HEAD + slot * CONN;
	int n = strlen(key), i, j;
	if (sec == SEC_ASK) sec = n == 5 ? SEC_WEP : SEC_WPA2;
	memset(k, 0, CONN);
	k[0] = AUTO_IP | AUTO_DNS;
	memcpy(k + SSID, name, len);
	k[SSID_LEN] = len;
	if (sec == SEC_WEP) {
		unsigned char raw[13];
		int size = n == 5 || n == 10 ? 5 : 13;
		if (n > 13 || n == 10) {
			for (i = 0; i < size; i++) { unsigned v; sscanf(key + 2 * i, "%2x", &v); raw[i] = v; }
			k[KEY_HEX] = 1;
		} else memcpy(raw, key, size);
		k[SEC] = size == 5 ? SEC_WEP64 : SEC_WEP128;
		for (j = 0; j < 4; j++) memcpy(k + KEY + j * size, raw, size);
	} else {
		k[SEC] = sec;
		if (sec != SEC_OPEN) { k[KEY_LEN] = n; memcpy(k + KEY, key, n); }
	}
	cfg_select(c, slot);
}
