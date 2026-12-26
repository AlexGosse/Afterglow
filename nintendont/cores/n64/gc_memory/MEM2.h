/* The places in the Wii's second memory that Wii64 has at fixed addresses, here at the end of what the menu leaves to an
 * engine while a game runs (ENGINE_ROOM_END in loader/include/engine.h, less its last MB). Core.fixed tells how much it is.
 * The game itself is at the start, and what is between is for Core_Alloc(). GPLv2. */
#ifndef MEM2_H
#define MEM2_H
#define MB (1024*1024)
#define KB (1024)
#define FIXED_HI		0x92D00000

#define INVCODE_SIZE		(1*MB)
#define INVCODE_LO		(FIXED_HI - INVCODE_SIZE)
#define RECOMPMETA_SIZE		(3*MB)
#define RECOMPMETA_LO		(INVCODE_LO - RECOMPMETA_SIZE)
#define FLASHRAM_SIZE		(128*KB)
#define FLASHRAM_LO		(RECOMPMETA_LO - FLASHRAM_SIZE)
#define SRAM_SIZE		(32*KB)
#define SRAM_LO			(FLASHRAM_LO - SRAM_SIZE)
#define MEMPACK_SIZE		(128*KB)
#define MEMPACK_LO		(SRAM_LO - MEMPACK_SIZE)
#define RECOMP_CACHE_HEAP_SCRATCH_SIZE (64*KB)
#define RECOMP_CACHE_HEAP_SCRATCH_LO (MEMPACK_LO - RECOMP_CACHE_HEAP_SCRATCH_SIZE)
/* glN64_GX's copy of the depth for the games that look at it: 320 x 240, and the table that converts it */
#define DEPTHCOPY_BUF_SIZE	(320*240*2)
#define DEPTHCOPY_LUT_SIZE	(65536*2)
#define DEPTHCOPY_BUF_LO	(RECOMP_CACHE_HEAP_SCRATCH_LO - DEPTHCOPY_BUF_SIZE)
#define DEPTHCOPY_LUT_LO	(DEPTHCOPY_BUF_LO - DEPTHCOPY_LUT_SIZE)
#define TEXCACHE_SIZE		(8*MB)
#define TEXCACHE_LO		((char*)((DEPTHCOPY_LUT_LO - TEXCACHE_SIZE) & ~31))
#define FIXED_SIZE		(FIXED_HI - (unsigned long)TEXCACHE_LO)
#endif
