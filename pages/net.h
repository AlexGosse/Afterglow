/* The Wii's saved Wi-Fi connections (/shared2/sys/net/02/config.dat) and the list of networks in range.
   No Wii code, so it can be tested on a PC. Layout as in Dolphin's WiiNetConfig.h. */
#ifndef NET_H
#define NET_H
#define CONFIG_SIZE 7004
#define MAX_NETS 24
enum { SEC_OPEN = 0, SEC_WEP64 = 1, SEC_WEP128 = 2, SEC_WPA = 4, SEC_WPA2 = 5, SEC_WPA_AES = 6, SEC_ASK = 100, SEC_WPA3 = 101, SEC_WEP = 102 };
typedef struct { char name[33]; int len, bars, sec, slot; } Net; /* slot: saved as connection 0 to 2, or -1 */
int net_parse(const unsigned char *scan, int size, Net *out, int max); /* strongest first */
int cfg_valid(const unsigned char *c);
int cfg_selected(const unsigned char *c);
int cfg_find(const unsigned char *c, const char *name, int len);
int cfg_place(const unsigned char *c, const char *name, int len); /* the connection to write: same name, empty, or one not in use */
const char *key_problem(const char *key, int sec);
void cfg_save(unsigned char *c, int slot, const char *name, int len, const char *key, int sec);
void cfg_select(unsigned char *c, int slot);
#endif
