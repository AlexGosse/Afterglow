/* if_config() alone can wait forever: libogc's net_init() starts its work and only then goes to sleep, so it can miss
   the moment when the work is done, and it also sleeps when the work could not be started. This one has a time limit. */
#ifndef NETUP_H
#define NETUP_H
#include <network.h>
#include <errno.h>
#include <unistd.h>
static s32 net_up(char *ip, char *mask, char *gw)
{
	s32 r = net_init_async(NULL, NULL);
	int i;
	if (r < 0 && r != -EBUSY) return r;
	for (i = 0; (r = net_get_status()) == -EBUSY; i++) {
		if (i == 300) { net_deinit(); return -ETIMEDOUT; } /* 30 seconds */
		usleep(100000);
	}
	return r < 0 ? r : if_config(ip, mask, gw, true, 20); /* the network is up, so this doesn't sleep any more */
}
#endif
