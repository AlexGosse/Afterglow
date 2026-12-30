/* Comes before everything else in this engine (engine.mk). Small pieces of memory go to main memory, which is faster, while
 * there is room: the recompiler looks at them all the time. GPLv2. */
#if !defined(ENGINE_N64_H) && !defined(__ASSEMBLER__)
#define ENGINE_N64_H
#include <stdlib.h>
#include <malloc.h>
#include <string.h>
#ifdef __cplusplus
extern "C" {
#endif
void *N64_Malloc(size_t size);
void *N64_Calloc(size_t n, size_t size);
void N64_Picture(void);		/* the picture in the graphics chip is finished: show it, and empty the chip */
void N64_Vertical(void);	/* the N64's TV has drawn one: this turn is over */
extern unsigned int code_size;	/* for recompiled code */
extern void *code_place;
#ifdef __cplusplus
}
#endif
#define malloc(size) N64_Malloc(size)
#define calloc(n, size) N64_Calloc(n, size)
#endif
