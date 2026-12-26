/* Save states: the pieces of memory one after another, as this processor has them. A state only fits the same version. */
#define STATE_VERSION	1

typedef struct { char magic[8]; U32 version, order, romSize, total; } StateBegin;
typedef struct
{
	Regs r;
	I32 left, owed;
	U32 at;
	U8 wai, stp, nmi, irq, inIdle, four;
	U8 rest[2];
} StateCpu;

static struct { void *p; U32 size; } statePart[8];
static StateCpu stateCpu;

static U32 stateParts(void)
{
	U32 n = 0, i, total = sizeof(StateBegin);
#define PART(x, s)	statePart[n].p = (x), statePart[n++].size = (s)
	PART(&stateCpu, sizeof(stateCpu));
	PART(&S, sizeof(S));
	PART(&P, sizeof(P));
	PART(&A, sizeof(A));
	if (cart.chip != CHIP_NONE)
		PART(&D, sizeof(D));
	if (cart.sramSize != 0)
		PART(cart.sram, cart.sramSize);
#undef PART
	for (i = 0; i < n; i++)
		total += statePart[i].size;
	statePart[n].p = NULL;
	return total;
}

static U32 ag_state(U8 *to, U32 room)		/* gives the size, 0: no room */
{
	const U32 total = stateParts();
	StateBegin b = { "AGSNES", STATE_VERSION, 0x01020304, cart.romSize, total };
	U32 i;
	if (to == NULL)
		return total;
	if (room < total)
		return 0;
	stateCpu = (StateCpu){ C.r, C.left, spcOwed, C.at, C.wai, C.stp, C.nmi, C.irq, C.inIdle, cart.four };
	memcpy(to, &b, sizeof(b));
	to += sizeof(b);
	for (i = 0; statePart[i].p != NULL; to += statePart[i++].size)
		memcpy(to, statePart[i].p, statePart[i].size);
	return total;
}

static bool ag_setState(const U8 *from, U32 size)
{
	const U32 total = stateParts();
	StateBegin b;
	U32 i;
	if (size != total)
		return false;
	memcpy(&b, from, sizeof(b));
	if (memcmp(b.magic, "AGSNES", 7) != 0 || b.version != STATE_VERSION || b.order != 0x01020304 || b.romSize != cart.romSize || b.total != total)
		return false;
	from += sizeof(b);
	for (i = 0; statePart[i].p != NULL; from += statePart[i++].size)
		memcpy(statePart[i].p, from, statePart[i].size);
	C.r = stateCpu.r;
	C.left = stateCpu.left;
	C.at = stateCpu.at;
	spcOwed = stateCpu.owed;
	C.wai = stateCpu.wai;
	C.stp = stateCpu.stp;
	C.nmi = stateCpu.nmi;
	C.irq = stateCpu.irq;
	C.inIdle = stateCpu.inIdle;
	cart.four = stateCpu.four;
	fastPages();
	ppu_tables();
	return true;
}
