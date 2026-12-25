/* the file system library from WiiFlow asks for memory by these names */
#include <malloc.h>
void *MEM2_alloc(unsigned int s) { return memalign(32, s); }
void *MEM2_memalign(unsigned int a, unsigned int s) { return memalign(a < 32 ? 32 : a, s); }
void MEM2_free(void *p) { free(p); }
