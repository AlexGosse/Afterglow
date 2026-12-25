/* SHA-256, HMAC and X25519 for the connection to the computer. No Wii code, so it can be tested on a PC. */
#ifndef CRYPT_H
#define CRYPT_H
#include <stdint.h>
typedef struct { uint32_t h[8]; unsigned char b[64]; uint64_t n; } Sha;
void sha_start(Sha *s);
void sha_add(Sha *s, const void *d, unsigned n);
void sha_end(Sha *s, unsigned char out[32]);
void sha(const void *d, unsigned n, unsigned char out[32]);
void hmac_start(Sha *s, const unsigned char key[32]);
void hmac_end(Sha *s, const unsigned char key[32], unsigned char out[32]);
void hmac(const unsigned char key[32], const void *d, unsigned n, unsigned char out[32]);
void curve(unsigned char q[32], const unsigned char n[32], const unsigned char p[32]);
void curve_base(unsigned char q[32], const unsigned char n[32]);
int same32(const unsigned char *a, const unsigned char *b);
void to_hex(char *out, const unsigned char *d, int n);
int from_hex(unsigned char *out, const char *s, int n); /* 1 if s starts with n bytes in hex */
int from_base64(unsigned char *out, int cap, const char *s, int len); /* bytes, or -1 */
#endif
