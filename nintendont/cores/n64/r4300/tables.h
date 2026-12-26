/* What there is for each page of the N64's 4 GB: where it really lies (the TLB) and its recompiled code. Wii64 has these as
 * flat arrays of 12 MB. Here they are in pieces of 1024 pages, and all the pieces that a game doesn't use, which is nearly
 * all of them, are the same empty one. GPLv2. */
#ifndef TABLES_H
#define TABLES_H
extern unsigned long *tlb_r[1024], *tlb_w[1024];
extern struct _PowerPC_block **block_table[1024];
extern unsigned long table_empty[1024];
#define tlb_at(t, page)	((t)[(page) >> 10][(page) & 1023])
#define block_at(page)	(block_table[(page) >> 10][(page) & 1023])
unsigned long *tlb_slot(unsigned long **table, unsigned long page);	/* to write one that isn't 0 */
static inline void tlb_zero(unsigned long **table, unsigned long page)
{
	if (table[page >> 10] != table_empty)
		table[page >> 10][page & 1023] = 0;
}
void block_set(unsigned long page, struct _PowerPC_block *block);
void tables_clear(void);	/* the TLB */
void blocks_clear(void);
#endif
