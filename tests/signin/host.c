// The Wii's side of "Sign in from a PC" (pages/up_signin.c) as a program for a computer: host PORT FOLDER
// The digits that the TV would show come on the standard output as "digits 123456". Ends once a login has arrived.
#include "up_files.h"
#include "up_signin.h"
#include <arpa/inet.h>
#include <dirent.h>
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <unistd.h>
static int sock;
void up_random(unsigned char d[32])
{
	FILE *f = fopen("/dev/urandom", "rb");
	if (!f || fread(d, 1, 32, f) != 32)
		abort();
	fclose(f);
}
int up_open(const char *p, int w) { return open(p, w ? O_WRONLY | O_CREAT | O_TRUNC : O_RDONLY, 0600); }
int up_read(int f, void *d, int n) { return read(f, d, n); }
int up_write(int f, const void *d, int n) { return !getenv("FULL") && write(f, d, n) == n; }
int up_close(int f) { return close(f) == 0; }
int up_rename(const char *a, const char *b) { return access(b, F_OK) && rename(a, b) == 0; }
int up_remove(const char *p) { return remove(p) == 0; }
int up_mkdir(const char *p) { return mkdir(p, 0700) == 0; }
int up_stat(const char *p, unsigned *size)
{
	struct stat s;
	if (stat(p, &s))
		return 0;
	if (size)
		*size = s.st_size;
	return S_ISDIR(s.st_mode) ? 2 : 1;
}
static int rd(void *c, void *b, int n) { return recv(sock, b, n > 7 ? 7 : n, 0); } // in small pieces, as a network may
static int wr(void *c, const void *b, int n) { return send(sock, b, n, 0); }
static void digits(const char *six) { printf("digits %s\n", *six ? six : "-"); }
int main(int argc, char **argv)
{
	struct sockaddr_in a = {.sin_family = AF_INET, .sin_port = htons(atoi(argv[1])), .sin_addr.s_addr = htonl(INADDR_LOOPBACK)};
	const Io io = {.rd = rd, .wr = wr, .root = argv[2]};
	Signin s = {.digits = digits};
	int one = 1, l = socket(AF_INET, SOCK_STREAM, 0);
	signal(SIGPIPE, SIG_IGN);
	setlinebuf(stdout);
	setsockopt(l, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
	if (bind(l, (struct sockaddr *)&a, sizeof a) || listen(l, 2))
		return 1;
	puts("ready");
	for (int done = 0; !done;)
	{
		sock = accept(l, NULL, NULL);
		done = up_signin(&io, &s);
		close(sock);
	}
	return 0;
}
