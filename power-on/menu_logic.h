/* Input and settings logic, kept free of hardware access so it can be tested on a PC. */
#ifndef MENU_LOGIC_H
#define MENU_LOGIC_H
#define CHOICES 4	/* 0 = Games on top, 1-3 = the row under it */
#define KEY_LEFT   1
#define KEY_RIGHT  2
#define KEY_UP     4
#define KEY_DOWN   8
#define KEY_SELECT 16
#define KEY_CYCLE  32	/* POWER button: step through everything */

/* data: first word of a GameCube controller reply. Bit 31 is the error flag; a real
   controller always sets 0x0080 in the button half. */
static inline unsigned pad_to_keys(unsigned data)
{
	unsigned b = data >> 16, k = 0;
	int x = (int)((data >> 8) & 0xff), y = (int)(data & 0xff);
	if ((data & 0x80000000u) || !(b & 0x0080))
		return 0;
	if ((b & 0x0001) || x < 64)  k |= KEY_LEFT;
	if ((b & 0x0002) || x > 192) k |= KEY_RIGHT;
	if ((b & 0x0004) || y < 64)  k |= KEY_DOWN;
	if ((b & 0x0008) || y > 192) k |= KEY_UP;
	if (b & 0x1100)              k |= KEY_SELECT;	/* A or START */
	return k;
}

/* below: which tile in the lower row to return to when moving down */
static inline int move_choice(int sel, unsigned pressed, int below)
{
	if (pressed & KEY_CYCLE) return (sel + 1) % CHOICES;
	if (pressed & KEY_UP)    return 0;
	if (sel == 0)
		return pressed & KEY_DOWN ? below : 0;
	if ((pressed & KEY_LEFT) && sel > 1)            return sel - 1;
	if ((pressed & KEY_RIGHT) && sel < CHOICES - 1) return sel + 1;
	return sel;
}

static inline int hex_digit(char c)
{
	if (c >= '0' && c <= '9') return c - '0';
	if (c >= 'a' && c <= 'f') return c - 'a' + 10;
	if (c >= 'A' && c <= 'F') return c - 'A' + 10;
	return -1;
}

static inline int line_end(char c) { return !c || c == '\r' || c == '\n'; }

/* Finds "key" at the start of a line, followed by a channel ID: either four
   characters (DWFA) or eight hex digits (af1bf516). */
static inline int parse_title(const char *s, const char *key, unsigned *out)
{
	while (*s) {
		const char *p = s, *k = key;
		while (*k && *p == *k) { p++; k++; }
		if (!*k) {
			unsigned v = 0;
			int i;
			for (i = 0; i < 8 && hex_digit(p[i]) >= 0; i++)
				v = v << 4 | (unsigned)hex_digit(p[i]);
			if (i == 8 && line_end(p[8])) {
				*out = v;
				return 1;
			}
			for (v = 0, i = 0; i < 4; i++) {
				if (p[i] < 0x21 || p[i] > 0x7e) return 0;
				v = v << 8 | (unsigned char)p[i];
			}
			if (!line_end(p[4])) return 0;
			*out = v;
			return 1;
		}
		while (*s && *s != '\n') s++;
		if (*s) s++;
	}
	return 0;
}

/* Reads "autostart=N" (1 to 60 half seconds); 0 means off. */
static inline int parse_autostart(const char *s)
{
	const char *key = "autostart=";
	while (*s) {
		const char *p = s, *k = key;
		while (*k && *p == *k) { p++; k++; }
		if (!*k) {
			int v = 0, n = 0;
			while (n < 2 && p[n] >= '0' && p[n] <= '9') v = v * 10 + p[n++] - '0';
			return n && line_end(p[n]) && v <= 60 ? v : 0;
		}
		while (*s && *s != '\n') s++;
		if (*s) s++;
	}
	return 0;
}
#endif
