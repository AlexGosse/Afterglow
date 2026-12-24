#ifndef PROTO_H
#define PROTO_H
/* Text command line from the PC, then raw data for PUT. Every reply is one line: "OK ..." or "ERR ...".
   AUTH <token>                       must come first
   PUT <size> <crc32hex> <path>       writes path.part, reads it back, then puts it in place
   CRC <path>                         size and crc32 of a file
   GET <path>                         "OK size crc32" line, then the file's bytes
   MOVE <from>\t<to>                  rename, never over an existing file
   DEL <path>                         delete one file or an empty folder
   LIST <path>                        "D name" / "F size name" lines, then OK
   BYE                                back to the Homebrew Channel */
#include <stdint.h>
uint32_t crc32_add(uint32_t c, const void *p, unsigned n);
/* Accepts only absolute SD paths without "..", quotes or control characters. */
int path_ok(const char *p);
/* Reads commands from io until it closes. Returns 1 for BYE, 0 when the link drops. */
typedef struct { int (*rd)(void *, void *, int); int (*wr)(void *, const void *, int); void *ctx; const char *root, *token; void (*say)(const char *); } Io;
int serve(const Io *io);
#endif
