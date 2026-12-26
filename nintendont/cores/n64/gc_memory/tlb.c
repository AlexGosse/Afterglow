/**
 * Mupen64 - tlb.c
 * Copyright (C) 2002 Hacktarux
 *
 * Mupen64 homepage: http://mupen64.emulation64.com
 * email address: hacktarux@yahoo.fr
 * 
 * If you want to contribute to the project please contact
 * me first (maybe someone is already making what you are
 * planning to do).
 *
 *
 * This program is free software; you can redistribute it and/
 * or modify it under the terms of the GNU General Public Li-
 * cence as published by the Free Software Foundation; either
 * version 2 of the Licence, or any later version.
 *
 * This program is distributed in the hope that it will be use-
 * ful, but WITHOUT ANY WARRANTY; without even the implied war-
 * ranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
 * See the GNU General Public Licence for more details.
 *
 * You should have received a copy of the GNU General Public
 * Licence along with this program; if not, write to the Free
 * Software Foundation, Inc., 675 Mass Ave, Cambridge, MA 02139,
 * USA.
 *
**/

#include <gctypes.h>
#include "memory.h"
#include "../r4300/r4300.h"
#include "../r4300/exception.h"
#include "../r4300/macros.h"
/* ram_size: n64.c */
#define MEM_SIZE ram_size
#define MEMMASK ram_mask
#define TOPOFMEM (0x80000000 + ram_size)


unsigned long virtual_to_physical_address(unsigned long vaddr, int w)
{
#ifdef USE_TLB_CACHE
	unsigned long e = (w == 1) ? TLBCache_get_w(vaddr >> 12)
                     : TLBCache_get_r(vaddr >> 12);

    if (!e) {
        TLB_refill_exception(vaddr, w);
        return 0;
    }
    return (e & TLB_PADDR_MASK) | (vaddr & 0xFFF) | 0x80000000;
#else
	unsigned long paddr = w==1 ? tlb_at(tlb_w, vaddr>>12) : tlb_at(tlb_r, vaddr>>12);
	if(paddr)
		return (paddr&0xFFFFF000)|(vaddr&0xFFF);

	// Make the game take a TLB Exception
	TLB_refill_exception(vaddr,w);
	return 0x00000000;
#endif
}

int probe_nop(unsigned long address)
{
	unsigned long *mem = fast_mem_access(address);
	return (mem != NULL) && (*mem == 0);
}
