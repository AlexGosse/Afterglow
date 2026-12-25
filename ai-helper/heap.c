/* The C library of this compiler asks the system for its first piece of memory in two steps, and forgets the
 * bytes that it skips in between. When a program ends at an unlucky address, the first malloc() fails and the
 * program stops on a black screen before main(). Starting where nothing has to be skipped avoids that.
 * build.py adds this file to every program. */
#include <reent.h>
#include <stdint.h>

void *__real__sbrk_r(struct _reent *r, ptrdiff_t n);
void *__wrap__sbrk_r(struct _reent *r, ptrdiff_t n)
{
	static int ready;
	if (!ready) {
		uintptr_t at = (uintptr_t)__real__sbrk_r(r, 0);
		ready = 1;
		if (at != (uintptr_t)-1 && __real__sbrk_r(r, (56 - at) & 63) == (void *)-1) return (void *)-1;
	}
	return __real__sbrk_r(r, n);
}
