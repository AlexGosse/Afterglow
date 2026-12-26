/* GPL v2 or later. Every line after the log in carries a number and a check value made with the shared key,
   so nobody else on the network can send this Wii a program. */
#include <gccore.h>
#include <network.h>
#include <malloc.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <dirent.h>
#include <errno.h>
#include <sys/stat.h>
#include <ogc/lwp_watchdog.h>
#include "link.h"
#include "crypt.h"

#define HOME   "sd:/menu_apps/Afterglow AI/"
#define LOGIN  HOME "login.txt"
#define PORT   4510
#define LINE   40000

Link link_now;
static mutex_t lock = LWP_MUTEX_NULL;
static lwp_t thread = LWP_THREAD_NULL;
static volatile int stop, want_install, want_forget, changing;
static char queue[4][420];
static int queued;
static char in[LINE], out[600];
static int in_have;
static unsigned char key[32], session[32];
static unsigned id, sent, got;
static char address[16];
static int sock = -1;

static struct { int part, size; unsigned char sum[32]; char before[700]; } job[FILES];
static struct { int part; char sums[700]; } need[FILES]; /* programs that stay, and the versions the new ones fit to */
static int needs;

void link_lock(void) { LWP_MutexLock(lock); }
void link_unlock(void) { LWP_MutexUnlock(lock); }
static void set(int state) { link_lock(); if (link_now.state != state) { link_now.state = state; link_now.changed = 1; } link_unlock(); }
static void result(const char *s, int bad) { link_lock(); snprintf(link_now.result, sizeof link_now.result, "%s", s); link_now.result_bad = bad; link_now.changed = 1; link_unlock(); }
static void copy(char *to, int cap, const char *s) { snprintf(to, cap, "%s", s ? s : ""); }

/* ---- sending and receiving ---- */
static int ready(int s, int ev, int ms) { struct pollsd p; p.socket = s; p.events = ev; p.revents = 0; return net_poll(&p, 1, ms) > 0 && (p.revents & (ev | POLLHUP | POLLERR)); }
static int put(const char *d, int n)
{
	int r;
	while (n) {
		if (!ready(sock, POLLOUT, 10000) || (r = net_send(sock, d, n > 4096 ? 4096 : n, 0)) <= 0) return 0;
		d += r; n -= r;
	}
	return 1;
}
/* 1 a whole line is in in[], 0 nothing yet, -1 the connection is gone. The line stays valid until the next call. */
static int line_used;
static int take(int ms)
{
	char *e;
	int r;
	if (line_used) { memmove(in, in + line_used, in_have - line_used); in_have -= line_used; line_used = 0; }
	for (;;) {
		if ((e = memchr(in, '\n', in_have))) { *e = 0; line_used = e + 1 - in; return 1; }
		if (in_have >= LINE - 1) return -1;
		if (!ready(sock, POLLIN, ms)) return 0;
		r = net_recv(sock, in + in_have, LINE - 1 - in_have > 8192 ? 8192 : LINE - 1 - in_have, 0);
		if (r <= 0) return -1;
		in_have += r;
	}
}
static void check(char way, unsigned n, const char *text, char hex[33])
{
	Sha s;
	unsigned char m[32];
	char h[16];
	int k = snprintf(h, sizeof h, "%c%u ", way, n);
	hmac_start(&s, session);
	sha_add(&s, h, k); sha_add(&s, text, strlen(text));
	hmac_end(&s, session, m);
	to_hex(hex, m, 16);
}
static int say(const char *text)
{
	char hex[33];
	int n;
	check('W', ++sent, text, hex);
	n = snprintf(out, sizeof out, "%s %s\n", hex, text);
	return n < (int)sizeof out && put(out, n);
}
/* like take, for checked lines; *text is what was said */
static int hear(int ms, char **text)
{
	char hex[33];
	int r = take(ms);
	if (r <= 0) return r;
	if (strlen(in) < 33 || in[32] != ' ') return -1;
	*text = in + 33;
	check('P', ++got, *text, hex);
	return memcmp(hex, in, 32) ? -1 : 1;
}

/* ---- finding the computer ---- */
static int look_for(const char *saved, int seconds, int *port, char *pc)
{
	struct sockaddr_in a, from;
	u32 one = 1, len, mine = net_gethostip();
	char b[96];
	int s = net_socket(AF_INET, SOCK_DGRAM, IPPROTO_IP), i, r, found = 0;
	if (s < 0) return 0;
	net_setsockopt(s, SOL_SOCKET, SO_BROADCAST, &one, sizeof one);
	for (i = 0; i < seconds * 2 && !found && !stop; i++) {
		int k;
		u32 to[3] = { 0xFFFFFFFF, mine | 0xFF, saved[0] ? ntohl(inet_addr(saved)) : 0 };
		for (k = 0; k < 3; k++) if (to[k]) {
			memset(&a, 0, sizeof a);
			a.sin_len = 8; a.sin_family = AF_INET; a.sin_port = htons(PORT); a.sin_addr.s_addr = htonl(to[k]);
			net_sendto(s, "AFTERGLOW?", 10, 0, (struct sockaddr *)&a, 8);
		}
		if (!ready(s, POLLIN, 500)) continue;
		len = 8; memset(&from, 0, sizeof from); from.sin_len = 8;
		r = net_recvfrom(s, b, sizeof b - 1, 0, (struct sockaddr *)&from, &len);
		if (r <= 0) { usleep(300000); continue; }
		b[r] = 0;
		pc[0] = 0;
		if (sscanf(b, "AFTERGLOW! %d %39[ -~]", port, pc) >= 1 && *port > 0 && *port < 65536) {
			u32 ip = ntohl(from.sin_addr.s_addr);
			snprintf(address, sizeof address, "%u.%u.%u.%u", (unsigned)(ip >> 24), (unsigned)(ip >> 16) & 255, (unsigned)(ip >> 8) & 255, (unsigned)ip & 255);
			found = 1;
		}
	}
	net_close(s);
	return found;
}
static int reach(int port)
{
	struct sockaddr_in a;
	memset(&a, 0, sizeof a);
	a.sin_len = 8; a.sin_family = AF_INET; a.sin_port = htons(port); a.sin_addr.s_addr = inet_addr(address);
	sock = net_socket(AF_INET, SOCK_STREAM, IPPROTO_IP);
	in_have = line_used = 0;
	return sock >= 0 && net_connect(sock, (struct sockaddr *)&a, 8) >= 0;
}

/* ---- log in ---- */
static void some_random(unsigned char d[32])
{
	/* the time of the presses and the network, counted in steps of 16 nanoseconds, and what the memory held */
	static unsigned char pool[32];
	Sha s;
	u64 t = gettime();
	unsigned char mac[6] = { 0 };
	int i;
	net_get_mac_address(mac);
	sha_start(&s);
	sha_add(&s, pool, 32); sha_add(&s, mac, 6); sha_add(&s, key, 32);
	for (i = 0; i < 64; i++) { sha_add(&s, &t, 8); usleep(50 + (t & 63)); t = gettime(); }
	sha_add(&s, (void *)0x80003100, 0x700);
	sha_end(&s, pool);
	sha(pool, 32, d);
}
static int read_login(char *saved)
{
	char hex[65] = "";
	FILE *f = fopen(LOGIN, "r");
	int ok = 0;
	saved[0] = 0; id = 0;
	if (!f) return 0;
	ok = fscanf(f, "%u %64s %15s", &id, hex, saved) >= 2 && strlen(hex) == 64 && from_hex(key, hex, 32);
	fclose(f);
	if (!ok) id = 0;
	return ok;
}
static void write_login(void)
{
	char hex[65];
	FILE *f;
	mkdir("sd:/menu_apps", 0777); mkdir("sd:/menu_apps/Afterglow AI", 0777);
	if ((f = fopen(LOGIN, "w"))) { to_hex(hex, key, 32); fprintf(f, "%u %s %s\n", id, hex, address); fclose(f); }
}
/* A new log in: both sides make a key together, and the person compares six digits on the TV and the computer.
   This Wii says first what it will send (as a check value), so nobody in between can pick a key that gives the same digits. */
static int new_login(void)
{
	unsigned char mine[32], pub[64], theirs[64], shared[32], m[32], all[97];
	char hex[129];
	int r;
	some_random(mine); some_random(pub + 32);
	curve_base(pub, mine);
	sha(pub, 64, m); to_hex(hex, m, 32);
	r = snprintf(out, sizeof out, "NEW %s\n", hex);
	if (!put(out, r) || take(8000) != 1 || strncmp(in, "KEY ", 4) || strlen(in) != 132 || !from_hex(theirs, in + 4, 64)) return 0;
	to_hex(hex, pub, 64);
	r = snprintf(out, sizeof out, "KEY %s\n", hex);
	if (!put(out, r)) return 0;
	curve(shared, mine, theirs);
	memset(mine, 0, 32);
	memcpy(all, "K", 1); memcpy(all + 1, shared, 32); memcpy(all + 33, pub, 64);
	{ Sha s; sha_start(&s); sha_add(&s, all, 97); sha_add(&s, theirs, 64); sha_end(&s, key);
	  all[0] = 'C'; sha_start(&s); sha_add(&s, all, 97); sha_add(&s, theirs, 64); sha_end(&s, m); }
	link_lock();
	snprintf(link_now.code, sizeof link_now.code, "%06u", ((unsigned)m[0] << 24 | m[1] << 16 | m[2] << 8 | m[3]) % 1000000);
	link_unlock();
	set(L_CODE);
	while (!stop) {
		r = take(300);
		if (r < 0) return 0;
		if (r == 1) {
			if (sscanf(in, "WELCOME %u", &id) != 1 || !id) return 0;
			write_login();
			return 1;
		}
	}
	return 0;
}
static int join(void)
{
	unsigned char a[32], b[33 + 32], m[32];
	char hex[65];
	int r;
	set(L_JOINING);
	some_random(a); to_hex(hex, a, 32);
	r = snprintf(out, sizeof out, "HI %u %s\n", id, hex);
	if (!put(out, r) || take(8000) != 1) return 0;
	if (!strcmp(in, "WHO")) return -1;
	if (strlen(in) != 3 + 64 + 1 + 64 || !from_hex(b + 33, in + 3, 32) || !from_hex(m, in + 68, 32)) return 0;
	memcpy(b + 1, a, 32);
	{ unsigned char c[32]; b[0] = 'P'; hmac(key, b, 65, c); if (!same32(c, m)) return -1; }
	b[0] = 'S'; hmac(key, b, 65, session);
	sent = got = 0;
	return say("READY 1");
}

/* ---- what the helper says ---- */
static char *field(char **p) { char *s = *p, *t; if (!s) return ""; if ((t = strchr(s, '\t'))) { *t = 0; *p = t + 1; } else *p = NULL; return s; }
static void obey(char *t)
{
	char *p = t, *w = field(&p);
	int i, n;
	link_lock();
	link_now.changed = 1;
	if (!strcmp(w, "STATE")) {
		n = atoi(field(&p)); if (n != link_now.job && n != J_IDLE) link_now.result[0] = 0;
		link_now.job = n; link_now.tool = atoi(field(&p)) == 1;
		link_now.have[0] = atoi(field(&p)); link_now.have[1] = atoi(field(&p)); copy(link_now.note, sizeof link_now.note, field(&p));
		if (link_now.job != J_READY) link_now.nfiles = 0;
	} else if (!strcmp(w, "MSG")) {
		int mid = atoi(field(&p));
		char *who = field(&p), *text = field(&p);
		Msg *m;
		for (i = 0; i < link_now.nmsg && link_now.msg[i].id != mid; i++);
		if (i == link_now.nmsg) {
			if (i == MSGS) { memmove(link_now.msg, link_now.msg + 1, sizeof(Msg) * (MSGS - 1)); i--; } else link_now.nmsg++;
		}
		m = &link_now.msg[i];
		m->id = mid; m->who = who[0]; copy(m->text, MSG_LEN, text);
		for (i = 0; m->text[i]; i++) if (m->text[i] == '\v') m->text[i] = '\n';
	} else if (!strcmp(w, "CLEAR")) link_now.nmsg = 0;
	else if (!strcmp(w, "QR")) {
		n = atoi(field(&p));
		link_now.qr_size = 0;
		copy(link_now.qr_title, 64, field(&p)); copy(link_now.qr_line[0], 64, field(&p)); copy(link_now.qr_line[1], 64, field(&p));
		if (n > 0 && n <= QR_MAX && p && (int)strlen(p) >= n * n) { for (i = 0; i < n * n; i++) link_now.qr[i / n][i % n] = p[i] == '1'; link_now.qr_size = n; }
		else if (n < 0) link_now.qr_size = -1; /* text without a picture */
	} else if (!strcmp(w, "JOB")) {
		link_now.job_id = atoi(field(&p)); copy(link_now.job_title, sizeof link_now.job_title, field(&p)); link_now.nfiles = 0; needs = 0;
	} else if (!strcmp(w, "NEED") && needs < FILES) {
		char *path = field(&p);
		for (i = 0; i < AI_FILES && strcmp(path, allowed[i]); i++);
		if (i < AI_FILES) { need[needs].part = i; copy(need[needs++].sums, sizeof need[0].sums, field(&p)); }
	} else if (!strcmp(w, "BACK") && link_now.nfiles < FILES) copy(link_now.files[link_now.nfiles++], 32, field(&p));
	else if (!strcmp(w, "FILE") && link_now.job_id > 0 && link_now.nfiles < FILES) {
		char *path = field(&p), *size = field(&p), *sum = field(&p), *before = field(&p), *name = field(&p);
		for (i = 0; i < AI_FILES && strcmp(path, allowed[i]); i++);
		n = atoi(size);
		if (i < AI_FILES && n > 0x100 && n <= 6 << 20 && strlen(sum) == 64 && from_hex(job[link_now.nfiles].sum, sum, 32)) {
			job[link_now.nfiles].part = i; job[link_now.nfiles].size = n;
			copy(job[link_now.nfiles].before, sizeof job[0].before, before);
			copy(link_now.files[link_now.nfiles++], 32, name);
		}
	}
	link_unlock();
}

/* ---- installing ---- */
static int fetch(int which, int size, const char *path, int *done, int total)
{
	static unsigned char b[24600];
	char ask[48], *t;
	FILE *f = fopen(path, "wb");
	int at = 0, ok = f != NULL, n, r, waited, gone = 0;
	while (ok && at < size) {
		snprintf(ask, sizeof ask, "GET\t%d\t%d", which, at);
		if (!say(ask)) { ok = 0; gone = 1; break; }
		for (n = -1, waited = 0; ok && n < 0;) {
			if (stop) { ok = 0; break; }
			r = hear(500, &t);
			if (r < 0 || (!r && ++waited > 40)) { ok = 0; gone = 1; }
			else if (r) {
				if (!strncmp(t, "DATA\t", 5)) {
					char *p = t + 5;
					int w = atoi(field(&p)), o = atoi(field(&p));
					if (w != which || o != at || !p || (n = from_base64(b, sizeof b, p, strlen(p))) <= 0 || n > size - at) { ok = 0; break; }
				} else obey(t);
			}
		}
		if (ok && fwrite(b, 1, n, f) != (size_t)n) ok = 0;
		if (ok) { at += n; *done += n; link_lock(); r = (int)((float)*done * 90 / total); if (r != link_now.percent) { link_now.percent = r; link_now.changed = 1; } link_unlock(); }
	}
	if (f && fclose(f)) ok = 0;
	return gone ? -1 : ok;
}
static const char *install(void)
{
	static char sums[FILES][65];
	char now[128], fresh[140], hex[65], want[65];
	int i, n, count, total = 0, done = 0, size, r, num, part[FILES], sizes[FILES];
	link_lock(); count = link_now.nfiles; num = link_now.job_id; link_unlock();
	if (!count) return "There is nothing to install.";
	/* only versions the helper knows may be replaced: a newer update must not get lost */
	for (i = 0; i < count; i++) {
		total += job[i].size;
		snprintf(now, sizeof now, "sd:%s", allowed[job[i].part]);
		if (!exists(now)) strcpy(hex, "none"); else if (!file_sum(now, hex, &size)) return "The SD card could not be read. Nothing was changed.";
		if (!strstr(job[i].before, hex)) return "This Wii has another version of Afterglow. Nothing was changed.";
	}
	for (i = 0; i < needs; i++) {
		snprintf(now, sizeof now, "sd:%s", allowed[need[i].part]);
		if (exists(now) && (!file_sum(now, hex, &size) || !strstr(need[i].sums, hex))) return "This Wii has another version of Afterglow. Nothing was changed.";
	}
	for (i = 0; i < count; i++) {
		snprintf(fresh, sizeof fresh, "sd:%s.new", allowed[job[i].part]);
		r = fetch(i, job[i].size, fresh, &done, total);
		to_hex(want, job[i].sum, 32);
		if (r != 1 || !file_sum(fresh, hex, &size) || size != job[i].size || strcmp(hex, want)) {
			for (n = 0; n <= i; n++) { snprintf(fresh, sizeof fresh, "sd:%s.new", allowed[job[n].part]); unlink(fresh); }
			return r < 0 ? "The connection was lost. Nothing was changed." : "It could not be saved; the card may be full. Nothing was changed.";
		}
	}
	/* everything is on the card and checked; now swap */
	for (i = 0; i < count; i++) { part[i] = job[i].part; sizes[i] = job[i].size; to_hex(sums[i], job[i].sum, 32); }
	return undo_swap(num, count, part, sizes, sums) ? NULL : "The card could not be written. Nothing was changed.";
}
static void do_install(void)
{
	const char *why;
	char t[48];
	int n, bad;
	link_lock(); link_now.installing = 1; link_now.percent = 0; n = link_now.job_id; link_now.changed = 1; link_unlock();
	changing = 1;
	if (n < 0) {                                /* the person asked for the version from before */
		const char *said = undo_last(&bad);
		why = bad ? said : NULL; n = undo_job();
	} else why = install();
	changing = 0;
	if (!why) { snprintf(t, sizeof t, "ON\t%d", n); say(t); }
	result(why ? why : "Done. You see it when you go back to the home screen.", why != NULL);
	link_lock(); link_now.installing = 0; if (!why) link_now.job = J_IDLE; link_now.changed = 1; link_unlock();
}

static void talk(void)
{
	char t[48], *text, one[420];
	int r, quiet = 0;
	snprintf(t, sizeof t, "ON\t%d", undo_job());
	if (!say(t)) return;
	set(L_READY);
	while (!stop) {
		if (want_forget) { want_forget = 0; say("BYE"); unlink(LOGIN); id = 0; memset(key, 0, 32); return; }
		if (want_install) { want_install = 0; do_install(); }
		one[0] = 0;
		link_lock();
		if (queued) { strcpy(one, queue[0]); memmove(queue[0], queue[1], sizeof queue - sizeof queue[0]); queued--; }
		link_unlock();
		if (one[0] && !say(one)) return;
		r = hear(one[0] ? 0 : 100, &text);
		if (r < 0) return;
		if (r) { quiet = 0; if (strcmp(text, "PING")) obey(text); }
		else if (++quiet > 200) return;           /* the helper calls every 5 seconds */
	}
}
/* net_init can miss its own wake-up call and then waits forever, so this asks for the state instead */
static int connect_wifi(char *ip, char *mask, char *gw)
{
	int i, r;
	for (i = 0; i < 300 && !stop; i++) {
		if (i % 100 == 0 && net_get_status() != -EBUSY) net_init_async(NULL, NULL);
		usleep(100000);
		if (!(r = net_get_status())) return if_config(ip, mask, gw, true, 5) >= 0;
		if (r != -EBUSY && i % 100 > 20) i += 99 - i % 100;
	}
	return 0;
}
static void *net_main(void *arg)
{
	char ip[16] = "", mask[16], gw[16], saved[16];
	int port, r;
	(void)arg;
	while (!stop) {
		if (!ip[0]) {
			set(L_START);
			if (!connect_wifi(ip, mask, gw)) { ip[0] = 0; net_deinit(); set(L_NO_WIFI); for (r = 0; r < 50 && !stop; r++) usleep(100000); continue; }
		}
		set(L_LOOKING);
		want_forget = want_install = 0;
		read_login(saved);
		link_lock(); queued = 0; link_unlock();
		if (!look_for(saved, 6, &port, link_now.pc)) continue;
		link_lock(); link_now.changed = 1; link_unlock();
		if (reach(port)) {
			r = id ? join() : new_login();
			if (r == -1) { id = 0; unlink(LOGIN); }  /* this computer doesn't know the Wii any more: log in again */
			else if (r && (sent || (net_close(sock), reach(port) && join() == 1))) talk();
		}
		if (sock >= 0) net_close(sock);
		sock = -1; sent = 0;
		link_lock(); link_now.installing = 0; link_now.qr_size = 0; link_unlock();
		for (r = 0; r < 10 && !stop; r++) usleep(100000);
	}
	net_deinit();
	return NULL;
}
int link_start(void)
{
	LWP_MutexInit(&lock, false);
	return LWP_CreateThread(&thread, net_main, NULL, NULL, 96 * 1024, 60) >= 0;
}
void link_send(const char *s) { link_lock(); if (queued < 4) copy(queue[queued++], sizeof queue[0], s); link_unlock(); }
void link_install(void) { want_install = 1; }
void link_forget(void) { want_forget = 1; }
int link_busy(void) { return changing || want_install; }
void link_stop(void) { stop = 1; if (thread != LWP_THREAD_NULL) LWP_JoinThread(thread, NULL); }
