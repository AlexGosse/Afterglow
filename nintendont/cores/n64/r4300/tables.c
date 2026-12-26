/* See tables.h. GPLv2. */
#include <stdlib.h>
#include <string.h>
#include "ppc/Recompile.h"
#include "tables.h"

unsigned long table_empty[1024] __attribute__((aligned(32)));
unsigned long *tlb_r[1024], *tlb_w[1024];
PowerPC_block **block_table[1024];

static unsigned long *piece(unsigned long **at)
{
	if (*at == table_empty)
	{
		unsigned long *const p = calloc(1024, sizeof(*p));
		static unsigned long lost[1024];	/* never, with a few KB for each 4 MB that a game uses */
		*at = p != NULL ? p : lost;
	}
	return *at;
}

static void clear(unsigned long **table)
{
	int i;
	for (i = 0; i < 1024; i++)
		if (table[i] == NULL)
			table[i] = table_empty;
		else if (table[i] != table_empty)
			memset(table[i], 0, 4096);
}

unsigned long *tlb_slot(unsigned long **table, unsigned long page)
{
	return piece(&table[page >> 10]) + (page & 1023);
}

void block_set(unsigned long page, PowerPC_block *block)
{
	unsigned long **const at = (unsigned long**)&block_table[page >> 10];
	if (block != NULL || *at != table_empty)
		piece(at)[page & 1023] = (unsigned long)block;
}

void tables_clear(void)
{
	clear(tlb_r);
	clear(tlb_w);
}

void blocks_clear(void)
{
	clear((unsigned long**)block_table);
}
