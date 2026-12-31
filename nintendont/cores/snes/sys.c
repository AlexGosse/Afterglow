/* What the processor sees: memory, the counters of the picture, DMA, controllers; and the clock that drives it all. */

/* a program that runs where there is no plain memory: rare, so a copy of those 8 KB does */
static U8 codeRoom[0x2000 + 4];
COLD U8 *codeCopy(Cpu *c, U32 at)
{
	U32 i;
	const I32 left = c->left;
	/* only what can be read without anything happening */
	for (i = 0; i < 0x2000; i++)
	{
		const U32 a = (at & ~0x1FFFu) + i;
		codeRoom[i] = (a & 0xFF80) == 0x4300 || (a & 0xE000) == 0x6000 ? c->rdSlow(a) : a >> 8;
	}
	c->left = left;
	return codeRoom;
}

COLD U32 decimal(U32 a, U32 v, U32 *cv, bool byte)	/* cv: carry in and out, V, 0x100: minus, v is already turned around */
{
	const bool minus = *cv & 0x100;
	I32 r = 0, c = *cv & 1;
	U32 over;
	const int digits = byte ? 2 : 4;
	int i;
	for (i = 0; i < digits; i++)
	{
		const int sh = i * 4;
		I32 n = (a >> sh & 15) + (v >> sh & 15) + c;
		if (i == digits - 1)	/* V looks at the sum before the last correction */
		{
			const U32 sum = (U32)r | (U32)n << sh, sign = byte ? 0x80 : 0x8000;
			over = ~(a ^ v) & (a ^ sum) & sign;
		}
		if (minus)
		{
			c = n > 15;
			if (!c)
				n -= 6;
		}
		else
		{
			c = n > 9;
			if (c)
				n += 6;
		}
		r |= (n & 15) << sh;
	}
	*cv = c | (over ? F_V : 0);
	return r;
}

COLD void setFlags(Cpu *c, U32 f)
{
	if (c->r.e)
	{
		f |= F_M | F_X;
		c->r.s = 0x100 | (c->r.s & 0xFF);
	}
	if (f & F_X)
	{
		c->r.x &= 0xFF;
		c->r.y &= 0xFF;
	}
	c->r.p = f & 0xFF;
}

/* ---------------------------------------------------------------- time */
#define LINE	1364
static const U16 phaseAt[3] = { 536, 1104, LINE };

#if defined(__powerpc__) && (defined(HW_RVL) || defined(GEKKO)) && BIG && !defined(AFTERGLOW_PORTABLE)
#define PPC_SCHEDULE
/* Schedule the earlier of the horizontal IRQ and the next video
 * boundary. A tie belongs to the IRQ. Count from the actual clock
 * so a DMA or a long instruction keeps its overshoot. */
INLINE U32 nextEvent(U32 phase, U32 irq)
{
	U32 at;
	__asm__("slwi %0,%1,1\n\t"
	        "lhzx %0,%2,%0\n\t"
	        "cmplw %3,%0\n\t"
	        "bge 1f\n\t"
	        "mr %0,%3\n"
	        "1:"
	        : "=&r"(at) : "r"(phase), "b"(phaseAt), "r"(irq), "m"(phaseAt) : "cr0");
	return at;
}
#else
static void schedule(void)
{
	const U32 p = phaseAt[S.phase], at = S.irqAt < p ? S.irqAt : p;
	C.left += (I32)(at - C.at);
	C.at = at;
}
#endif

/* what was planned isn't right any more: have a look now */
static void hurry(void)
{
	C.at -= C.left;
	C.left = 0;
}

static bool onlyLine(void) { return (S.nmitimen & 0x30) == 0x20 && S.line == S.vtime; }

static void planIrq(bool wholeLine)	/* wholeLine: also what lies before now (a long DMA went over it) */
{
	U32 at = ~0u;
	if ((S.nmitimen & 0x10) && (!(S.nmitimen & 0x20) || S.line == S.vtime))
		at = S.htime * 4 + 14;
	else if (onlyLine())
		at = 10;
	S.irqAt = at < LINE && (wholeLine || at > now()) ? at : ~0u;
}

static void fireIrq(void)
{
	S.irqAt = ~0u;
	S.inIrq = 1;
	C.irq = 1;
}

static void hdma_begin(void);
static void hdma_run(void);

static U32 vblankLine(void) { return ppu_overscan() ? 240 : 225; }

#if defined(__powerpc__) && (defined(HW_RVL) || defined(GEKKO)) && BIG && !defined(AFTERGLOW_PORTABLE)
#define PPC_JOYPADS
#endif

static void readPads(void)
{
	S.joy[0] = cart.pad[0] >> 16;
#ifdef PPC_JOYPADS
	if (cart.four)
	{
		/* WRIO bit 7 selects the pair starting at byte 4 or 12.
		 * Only the high half of each serial word is transferred. */
		U32 offset, first, second;
		__asm__("rlwinm %0,%3,28,28,28\n\t"
		        "xori %0,%0,12\n\t"
		        "lhzx %1,%4,%0\n\t"
		        "lhzx %2,%5,%0"
		        : "=&r"(offset), "=&r"(first), "=r"(second)
		        : "r"(S.wrio), "b"(cart.pad), "b"(cart.pad+1), "m"(cart.pad));
		S.joy[1] = first;
		S.joy[3] = second;
	}
	else
	{
		S.joy[1] = cart.pad[1] >> 16;
		S.joy[3] = 0;
	}
	S.joy[2] = 0;
#else
	S.joy[1] = cart.four && !(S.wrio & 0x80) ? cart.pad[3] >> 16 : cart.pad[1] >> 16;
	S.joy[2] = 0;
	S.joy[3] = !cart.four ? 0 : S.wrio & 0x80 ? cart.pad[2] >> 16 : cart.pad[4] >> 16;
#endif
	S.joyAt[0] = S.joyAt[1] = 16;
}

static void newLine(void)
{
	U32 lines = cart.lines;
	S.clock += LINE;
	C.at -= LINE;		/* the line ended before now */
	S.phase = 0;
	if (ppu_interlace() && !ppu_oddField())
		lines++;
	if (++S.line >= lines)
	{
		S.line = 0;
		S.frame++;
		S.vblank = 0;
		S.inNmi = 0;
		ppu_frame();
		S.hdmaBegin = 1;
	}
	else if (!S.vblank && S.line >= 225 && S.line >= vblankLine())
	{
		S.vblank = 1;
		S.inNmi = 1;
		ppu_vblank();
		if (S.nmitimen & 1)
			readPads();
		if (S.nmitimen & 0x80)
			C.nmi = 1;
		cart.frameDone = true;
	}
	planIrq(true);
	if (S.hdmaBegin)
	{
		S.hdmaBegin = 0;
		hdma_begin();
	}
}

static void events(void)
{
	while (1)
	{
		const U32 t = now();
#ifdef PPC_SCHEDULE
		const U32 at = nextEvent(S.phase, S.irqAt);
		if (t < at)
		{
			C.left = (I32)(at - t);
			C.at = at;
			return;
		}
		if (S.irqAt == at)
			fireIrq();
		else
#else
		if (S.irqAt <= t && S.irqAt <= phaseAt[S.phase])
			fireIrq();
		else if (t >= phaseAt[S.phase])
#endif
			switch (S.phase)
			{
			case 0:
				S.phase = 1;
				C.left -= 40;		/* the memory is refreshed */
				if (!S.vblank && S.line > 0)
					ppu_line(S.line);
				break;
			case 1:
				S.phase = 2;
				if (!S.vblank && S.hdmaOn)
					hdma_run();
				break;
			default:
				newLine();
			}
#ifndef PPC_SCHEDULE
		else break;
#endif
	}
#ifndef PPC_SCHEDULE
	schedule();
#endif
}

/* ---------------------------------------------------------------- everything that isn't plain memory */
static U32 chip_read(U32 at);
static void chip_write(U32 at, U32 v);
static bool chip_there(U32 at);

static U32 padBit(int port)
{
	const U32 n = S.joyAt[port];
	U32 v;
	if (S.joyLatch)
	{
		if (port == 1 && cart.four)
			return 2;	/* that is how games find the adapter */
		return cart.pad[port] >> 31;
	}
#ifdef PPC_JOYPADS
	/* Rotate the next serial bit across the word boundary into bit zero.
	 * Both lanes on a multitap advance with the same clock. */
	S.joyAt[port] = n + 1;
	if (port == 1 && cart.four)
	{
		const int one = S.wrio & 0x80 ? 1 : 3;
		U32 second;
		if (n >= 16)
			return 3;
		__asm__("rlwnm %0,%2,%4,31,31\n\t"
		        "rlwnm %1,%3,%4,31,31\n\t"
		        "rlwimi %0,%1,1,30,30"
		        : "=&r"(v), "=&r"(second) : "r"(cart.pad[one]), "r"(cart.pad[one+1]), "r"(n+1));
	}
	else
	{
		if (n >= 16)
			return 1;
		__asm__("rlwnm %0,%1,%2,31,31" : "=r"(v) : "r"(cart.pad[port]), "r"(n+1));
	}
#else
	if (port == 1 && cart.four)
	{
		const int one = S.wrio & 0x80 ? 1 : 3;
		v = n < 16 ? (cart.pad[one] >> (31 - n) & 1) | (cart.pad[one + 1] >> (31 - n) & 1) << 1 : 3;
	}
	else
		v = n < 16 ? cart.pad[port] >> (31 - n) & 1 : 1;
	S.joyAt[port] = n + 1;
#endif
	return v;
}

static bool busBank(U32 at) { return !(at & 0x400000); }	/* 00-3F, 80-BF */

static U32 busB_read(U32 b, U32 bus)
{
	U32 v;
	if (b < 0x40)
		return ppu_read(b);
	if (b < 0x80)
		return apu_read(b & 3);
	if (b == 0x80)
	{
		v = S.wram[S.wramAt];
		S.wramAt = (S.wramAt + 1) & 0x1FFFF;
		return v;
	}
	return bus;
}

static void busB_write(U32 b, U32 v)
{
	if (b < 0x40)
		ppu_write(b, v);
	else if (b < 0x80)
		apu_write(b & 3, v);
	else switch (b)
	{
	case 0x80: S.wram[S.wramAt] = v; S.wramAt = (S.wramAt + 1) & 0x1FFFF; break;
	case 0x81: S.wramAt = (S.wramAt & 0x1FF00) | v; break;
	case 0x82: S.wramAt = (S.wramAt & 0x100FF) | v << 8; break;
	case 0x83: S.wramAt = (S.wramAt & 0x0FFFF) | (v & 1) << 16; break;
	}
}

static U32 dma_reg(U32 at)
{
	const Dma *const d = &S.dma[at >> 4 & 7];
	switch (at & 15)
	{
	case 0: return d->mode;
	case 1: return d->b;
	case 2: return d->aaddr & 0xFF;
	case 3: return d->aaddr >> 8;
	case 4: return d->abank;
	case 5: return d->size & 0xFF;
	case 6: return d->size >> 8;
	case 7: return d->ibank;
	case 8: return d->table & 0xFF;
	case 9: return d->table >> 8;
	case 10: return d->lines;
	case 11: case 15: return d->unused;
	}
	return at >> 8 & 0xFF;
}

/* the time isn't counted here */
static U32 readAny(U32 at)
{
	const U8 *const page = C.rd[at >> 13];
	const U32 a = at & 0xFFFF, bus = a >> 8;	/* the last byte that was on the bus: most often the address's */
	if (page != NULL)
		return page[a & 0x1FFF];
	if (chip_there(at))
		return chip_read(at);
	if (busBank(at) && a < 0x6000)
	{
		if (a >= 0x2100 && a < 0x2200)
			return busB_read(a & 0xFF, bus);
		if (a >= 0x4300 && a < 0x4380)
			return dma_reg(a);
		switch (a)
		{
		case 0x4016: return padBit(0) | (bus & 0xFC);
		case 0x4017: return padBit(1) | (bus & 0xE0) | 0x1C;
		case 0x4210: { const U32 v = 2 | S.inNmi << 7 | (bus & 0x70); S.inNmi = 0; return v; }
		case 0x4211: { const U32 v = S.inIrq << 7 | (bus & 0x7F); S.inIrq = 0; C.irq = 0; return v; }
		case 0x4212: { const U32 h = now(), from = vblankLine();
			return ((S.nmitimen & 1) && S.vblank && S.line - from < 3) | (h < 4 || h >= 1096) << 6 | S.vblank << 7 | (bus & 0x3E); }
		case 0x4213: return S.wrio;
		case 0x4214: return S.divR & 0xFF;
		case 0x4215: return S.divR >> 8;
		case 0x4216: return S.mulR & 0xFF;
		case 0x4217: return S.mulR >> 8;
		case 0x4218: case 0x421A: case 0x421C: case 0x421E: return S.joy[(a - 0x4218) >> 1] & 0xFF;
		case 0x4219: case 0x421B: case 0x421D: case 0x421F: return S.joy[(a - 0x4218) >> 1] >> 8;
		}
		return bus;
	}
	if (cart.sramSize != 0 && (cart.hi ? busBank(at) && a >= 0x6000 && a < 0x8000 : (at >> 16 & 0x70) == 0x70 && a < 0x8000))
		return cart.sram[(cart.hi ? (at >> 16 & 0x1F) << 13 | (a & 0x1FFF) : (at >> 16 & 0xF) << 15 | a) & cart.sramMask];
	return bus;
}

static void dma_start(U32 v);

static void fastPages(void)		/* the upper half of the banks is faster when a game asks for it */
{
	U32 i;
	for (i = 1024; i < 2048; i++)
		if ((i & 512) || (i & 4))
			C.cost[i] = S.fast ? 6 : 8;
}

static void writeAny(U32 at, U32 v)
{
	U8 *const page = C.wr[at >> 13];
	const U32 a = at & 0xFFFF;
	if (page != NULL)
	{
		page[a & 0x1FFF] = v;
		return;
	}
	if (chip_there(at))
	{
		chip_write(at, v);
		return;
	}
	if (busBank(at) && a < 0x6000)
	{
		if (a >= 0x2100 && a < 0x2200)
		{
			busB_write(a & 0xFF, v);
			return;
		}
		if (a >= 0x4300 && a < 0x4380)
		{
			Dma *const d = &S.dma[a >> 4 & 7];
			switch (a & 15)
			{
			case 0: d->mode = v; break;
			case 1: d->b = v; break;
			case 2: d->aaddr = (d->aaddr & 0xFF00) | v; break;
			case 3: d->aaddr = (d->aaddr & 0xFF) | v << 8; break;
			case 4: d->abank = v; break;
			case 5: d->size = (d->size & 0xFF00) | v; break;
			case 6: d->size = (d->size & 0xFF) | v << 8; break;
			case 7: d->ibank = v; break;
			case 8: d->table = (d->table & 0xFF00) | v; break;
			case 9: d->table = (d->table & 0xFF) | v << 8; break;
			case 10: d->lines = v; break;
			case 11: case 15: d->unused = v; break;
			}
			return;
		}
		switch (a)
		{
		case 0x4016:
			S.joyLatch = v & 1;
			if (v & 1)
				S.joyAt[0] = S.joyAt[1] = 0;
			break;
		case 0x4200:
		{
			const bool was = onlyLine();
			const U32 old = S.nmitimen;
			S.nmitimen = v;
			if (!(v & 0x30))
			{
				S.inIrq = 0;
				C.irq = 0;
			}
			if (!(old & 0x80) && (v & 0x80) && S.inNmi)
				C.nmi = 1;
			if ((old ^ v) & 0x30)
			{
				planIrq(false);
				if (!was && onlyLine() && S.irqAt == ~0u)
					fireIrq();
			}
			hurry();
			break;
		}
		case 0x4201:
			if (!(v & 0x80) && (S.wrio & 0x80))
				ppu_read(0x37);
			S.wrio = v;
			break;
		case 0x4202: S.mulA = v; break;
		case 0x4203: S.mulR = S.mulA * v; S.divR = v; break;
		case 0x4204: S.divA = (S.divA & 0xFF00) | v; break;
		case 0x4205: S.divA = (S.divA & 0xFF) | v << 8; break;
		case 0x4206:
			S.divR = v == 0 ? 0xFFFF : S.divA / v;
			S.mulR = v == 0 ? S.divA : S.divA % v;
			break;
		case 0x4207: case 0x4208: case 0x4209: case 0x420A:
		{
			const bool was = onlyLine();
			U16 *const t = a < 0x4209 ? &S.htime : &S.vtime, old = *t;
			*t = a & 1 ? (*t & 0x100) | v : (*t & 0xFF) | (v & 1) << 8;
			if (*t != old && (S.nmitimen & 0x30))
			{
				planIrq(false);
				if (!was && onlyLine() && S.irqAt == ~0u)
					fireIrq();
				hurry();
			}
			break;
		}
		case 0x420B: if (v) dma_start(v); break;
		case 0x420C: S.hdmaOn = v; break;
		case 0x420D:
			if ((v ^ S.fast) & 1)
			{
				S.fast = v & 1;
				fastPages();
			}
			break;
		}
		return;
	}
	if (cart.sramSize != 0 && (cart.hi ? busBank(at) && a >= 0x6000 && a < 0x8000 : (at >> 16 & 0x70) == 0x70 && a < 0x8000))
		cart.sram[(cart.hi ? (at >> 16 & 0x1F) << 13 | (a & 0x1FFF) : (at >> 16 & 0xF) << 15 | a) & cart.sramMask] = v;
}

static U32 mainRead(U32 at)
{
	C.left -= busBank(at) && (at & 0xFE00) == 0x4000 ? 12 : C.cost[at >> 13];
	return readAny(at);
}

static void mainWrite(U32 at, U32 v)
{
	C.left -= busBank(at) && (at & 0xFE00) == 0x4000 ? 12 : C.cost[at >> 13];
	writeAny(at, v);
}

/* ---------------------------------------------------------------- DMA */
static const U8 dmaTo[8][4] = { {0,0,0,0}, {0,1,0,1}, {0,0,0,0}, {0,0,1,1}, {0,1,2,3}, {0,1,0,1}, {0,0,0,0}, {0,0,1,1} };
static const U8 dmaLength[8] = { 1, 2, 2, 4, 4, 4, 2, 4 };

/* DMA can't reach the registers it is made of */
static bool dmaCan(U32 at)
{
	const U32 a = at & 0xFFFF;
	return !busBank(at) || !((a >= 0x2100 && a < 0x2200) || (a >= 0x4300 && a < 0x4380) || a == 0x420B || a == 0x420C);
}

static void dmaByte(U32 at, U32 b, bool back)
{
	if (back)
	{
		const U32 v = busB_read(b & 0xFF, 0);
		if (dmaCan(at))
			writeAny(at, v);
	}
	else
		busB_write(b & 0xFF, dmaCan(at) ? readAny(at) : 0);
}

static bool ppu_block(U32 b, U32 mode, const U8 *from, U32 n);

#if defined(__powerpc__) && (defined(HW_RVL) || defined(GEKKO)) && BIG && !defined(AFTERGLOW_PORTABLE)
#define PPC_DMA
extern void ag_dma_fill(U8 *ram, U32 byte, U32 n);

/* Visit the lowest numbered enabled channel first, including sparse masks.
 * DMA cannot write HDMAEN or the channel registers via the A bus. */
INLINE U32 hdmaNext(U32 *pending)
{
	U32 bit, index;
	__asm__("neg %0,%3\n\t"
	        "and %0,%0,%3\n\t"
	        "cntlzw %1,%0\n\t"
	        "xor %2,%3,%0\n\t"
	        "xori %1,%1,31"
	        : "=&r"(bit), "=&r"(index), "=r"(*pending) : "r"(*pending));
	return index;
}
#endif

static void dma_start(U32 on)
{
	const U32 before = C.nmi | C.irq;
	int i;
	C.left -= 8 + 8;
	for (i = 0; i < 8; i++)
	{
		Dma *const d = &S.dma[i];
		const I32 step = d->mode & 8 ? 0 : d->mode & 16 ? -1 : 1;
		const U8 *const to = dmaTo[d->mode & 7];
		U32 at = 0, todo = d->size == 0 ? 0x10000 : d->size;
		if (!(on >> i & 1))
			continue;
		C.left -= 8;
		while (todo > 0)
		{
			U32 n;
			const U8 *page = C.rd[(d->abank << 16 | d->aaddr) >> 13];
			if (C.left <= 0)
			{
				events();
				if (S.hdmaOn >> i & 1 && !S.vblank)	/* HDMA took the channel over */
					break;
			}
			n = (C.left + 7) >> 3;
			if (C.left <= 0)
				n = 1;
			if (n > todo)
				n = todo;
			if (!(d->mode & 0x80) && page != NULL && step >= 0)
			{
				const U32 off = d->aaddr & 0x1FFF;
				if (step > 0 && n > 0x2000 - off)
					n = 0x2000 - off;
#ifdef PPC_DMA
				/* An event can interrupt a group of four writes. Finish
				 * the partial group and resume blocks in the same slice.
				 * These ports never change DMA registers or timing. */
				if (step > 0 && at && n >= 7 &&
				    ((d->b == 0x18 && (d->mode & 7) == 1) ||
				     ((d->b == 0x04 || d->b == 0x22) && !(d->mode & 5))))
				{
					const U32 head = 4 - at, body = (n - head) & ~3u;
					U32 k;
					for (k = 0; k < head; k++)
						busB_write(d->b + to[at + k], page[off + k]);
					if (ppu_block(d->b, d->mode & 7, page + off + head, body))
						k += body;
					for (; k < n; k++)
						busB_write(d->b + to[(at + k) & 3], page[off + k]);
					at += n;
				}
				else
				/* Fixed source: even an aliased write to the source leaves
				 * that byte unchanged. Split at the 17-bit WRAM port wrap. */
				if (!step && d->b == 0x80 && !(d->mode & 5))
				{
					const U32 room = 0x20000 - S.wramAt, fill = page[off];
					ag_dma_fill(S.wram + S.wramAt, fill, n < room ? n : room);
					if (n > room)
						ag_dma_fill(S.wram, fill, n - room);
					S.wramAt = (S.wramAt + n) & 0x1FFFF;
					at += n;
				}
				else
#endif
				if (step > 0 && at == 0 && d->b == 0x80 && S.wramAt + n <= 0x20000 && (d->mode & 7) == 0 && page != C.rd[(0x7E0000 | S.wramAt) >> 13])
				{
					memcpy(S.wram + S.wramAt, page + off, n);
					S.wramAt = (S.wramAt + n) & 0x1FFFF;
				}
				else if (step > 0 && at == 0 && n >= 4 && ppu_block(d->b, d->mode & 7, page + off, n &= ~3))
					;
				else
				{
					U32 k;
					const U8 *p = page + off;
					for (k = 0; k < n; k++, p += step)
						busB_write((d->b + to[at++ & 3]) & 0xFF, *p);
				}
			}
			else
			{
				U32 k;
				for (k = 0; k < n; k++)
					dmaByte(d->abank << 16 | (U16)(d->aaddr + (I32)k * step), d->b + to[at++ & 3], d->mode & 0x80);
			}
			at &= 3;
			d->aaddr += (I32)n * step;
			todo -= n;
			C.left -= n * 8;
		}
		d->size = todo;
	}
	if ((C.nmi | C.irq) && !before)		/* it came meanwhile */
	{
		C.hold = 1;
		hurry();
	}
}

static U32 tableByte(Dma *d)
{
	C.left -= 8;
	return readAny(d->abank << 16 | d->table++);
}

static void hdma_begin(void)
{
	int i;
	for (i = 0; i < 8; i++)
	{
		Dma *const d = &S.dma[i];
		d->transfer = d->done = 0;
		if (!(S.hdmaOn >> i & 1))
			continue;
		d->table = d->aaddr;
		d->lines = tableByte(d);
		d->done = d->lines == 0;
		if (d->mode & 0x40)
		{
			d->size = tableByte(d);
			d->size |= tableByte(d) << 8;
		}
		d->transfer = 1;
	}
	if (S.hdmaOn)
		C.left -= 18;
}

static void hdma_run(void)
{
	int i, last = -1;
#ifdef PPC_DMA
	U32 pending = S.hdmaOn, active = pending;
	while (pending)
	{
		i = hdmaNext(&pending);
		Dma *const d = &S.dma[i];
		if (d->done)
		{
			active &= ~(1u << i);
			continue;
		}
#else
	for (i = 0; i < 8; i++)
	{
		Dma *const d = &S.dma[i];
		if (!(S.hdmaOn >> i & 1) || d->done)
			continue;
#endif
		last = i;
		if (d->transfer)
		{
			const U8 *const to = dmaTo[d->mode & 7];
			const U32 n = dmaLength[d->mode & 7];
			U32 k, at = d->mode & 0x40 ? d->ibank << 16 | d->size : d->abank << 16 | d->table;
			const U8 *const page = C.rd[at >> 13];
			C.left -= n * 8;
			if (page != NULL && !(d->mode & 0x80) && (at & 0x1FFF) + n <= 0x2000)
				for (k = 0; k < n; k++)
					busB_write((d->b + to[k]) & 0xFF, page[(at & 0x1FFF) + k]);
			else
				for (k = 0; k < n; k++)
					dmaByte((at & 0xFF0000) | ((at + k) & 0xFFFF), d->b + to[k], d->mode & 0x80);
			if (d->mode & 0x40)
				d->size += n;
			else
				d->table += n;
		}
	}
	if (last < 0)
		return;
	C.left -= 18;
#ifdef PPC_DMA
	while (active)
	{
		i = hdmaNext(&active);
		Dma *const d = &S.dma[i];
#else
	for (i = 0; i < 8; i++)
	{
		Dma *const d = &S.dma[i];
		if (!(S.hdmaOn >> i & 1) || d->done)
			continue;
#endif
		d->lines--;
		d->transfer = d->lines >> 7;
		C.left -= 8;
		if ((d->lines & 0x7F) == 0)
		{
			d->lines = readAny(d->abank << 16 | d->table++);
			if (d->mode & 0x40)
			{
				if (d->lines == 0 && i == last)
					d->size = tableByte(d) << 8;
				else
				{
					d->size = tableByte(d);
					d->size |= tableByte(d) << 8;
				}
			}
			d->done = d->lines == 0;
			d->transfer = 1;
		}
	}
}

/* ---------------------------------------------------------------- the cartridge */
static U32 mirror(U32 at, U32 size)	/* a cartridge whose size isn't a power of two repeats its last part */
{
	U32 base = 0, mask = 1u << 23;
	if (size == 0)
		return 0;
	while (at >= size)
	{
		while (!(at & mask))
			mask >>= 1;
		at -= mask;
		if (size > mask)
		{
			size -= mask;
			base += mask;
		}
		mask >>= 1;
	}
	return base + at;
}

enum { LOROM, HIROM, EXHIROM };

static int headerScore(const U8 *rom, U32 size, U32 at, int kind)
{
	const U8 *const h = rom + at;
	const U32 map = at + 0x40 <= size ? h[0x15] & ~0x10 : 0;
	U32 start, i;
	int n = 0;
	U8 op;
	if (at + 0x40 > size)
		return -100;
	start = LE16(h + 0x3C);
	if (start < 0x8000)
		return -50;
	op = rom[mirror(kind == LOROM ? start & 0x7FFF : (at & ~0xFFFFu) | start, size)];
	if (op == 0x78 || op == 0x18 || op == 0x38 || op == 0x9C || op == 0x4C || op == 0x5C) n += 8;
	if (op == 0xC2 || op == 0xE2 || op == 0xA9 || op == 0xA2 || op == 0xA0 || op == 0x20 || op == 0x22 || op == 0xAD || op == 0xAE) n += 4;
	if (op == 0x00 || op == 0xFF || op == 0x02 || op == 0xDB || op == 0x42) n -= 8;
	if ((LE16(h + 0x1C) ^ LE16(h + 0x1E)) == 0xFFFF && LE16(h + 0x1C) != 0 && LE16(h + 0x1E) != 0) n += 6;
	if (map == (kind == LOROM ? 0x20 : kind == HIROM ? 0x21 : 0x25)) n += 4;
	if (kind == LOROM && (map == 0x22 || map == 0x23)) n += 3;
	if (h[0x1A] == 0x33) n += 2;
	if (h[0x17] >= 7 && h[0x17] <= 13) n++;
	if (h[0x18] <= 8) n++;
	if (h[0x19] < 14) n++;
	for (i = 0; i < 21; i++)
		if (h[i] != 0 && (h[i] < 0x20 || h[i] == 0x7F))
			n--;
	return n;
}

static void mapPages(int kind)
{
	U32 i;
	for (i = 0; i < 2048; i++)
	{
		const U32 at = i << 13, bank = at >> 16, a = at & 0xFFFF, low = bank & 0x7F;
		U8 *r = NULL, *w = NULL;
		C.cost[i] = bank >= 0x80 && S.fast && ((bank & 0x40) || a >= 0x8000) ? 6 : 8;
		if (low < 0x40 && a >= 0x2000 && a < 0x6000)
			C.cost[i] = 6;
		if (bank == 0x7E || bank == 0x7F)
			r = w = S.wram + (at & 0x1FFFF);
		else if (low < 0x40 && a < 0x2000)
			r = w = S.wram;
		else if (low < 0x40 && a < 0x8000)
		{
			if (a == 0x6000 && kind != LOROM && cart.sramSize >= 0x2000 && (kind == HIROM ? low >= 0x20 : bank >= 0x80))
				r = w = cart.sram + (((low & 0x1F) << 13) & cart.sramMask);
		}
		else if (kind == LOROM)
		{
			const U32 from = low << 15 | (a & 0x7FFF);
			if (a < 0x8000 && low >= 0x70 && cart.sramSize != 0)
			{
				if (cart.sramSize >= 0x2000)
					r = w = cart.sram + (((low & 0xF) << 15 | a) & cart.sramMask);
			}
			else
				r = cart.rom + mirror(from, cart.romSize);
		}
		else if (kind == HIROM)
			r = cart.rom + mirror((low & 0x3F) << 16 | a, cart.romSize);
		else
			r = cart.rom + mirror((bank & 0x80 ? 0 : 0x400000) | (low & 0x3F) << 16 | a, cart.romSize);
		if (chip_there(at))
			r = w = NULL;
		C.rd[i] = r;
		C.wr[i] = w;
	}
}

static void sys_reset(void)
{
	int i;
	const bool fresh = S.frame == 0;
	if (fresh)
		memset(S.wram, 0x55, sizeof(S.wram));
	memset((U8*)&S + sizeof(S.wram), 0, sizeof(S) - sizeof(S.wram));
	S.irqAt = ~0u;
	S.wrio = 0xFF;
	S.htime = S.vtime = 0x1FF;
	S.mulA = 0xFF;
	S.divA = 0xFFFF;
	for (i = 0; i < 8; i++)
		memset(&S.dma[i], 0xFF, 11);
	fastPages();
	C.at = phaseAt[0];
	C.left = C.at - 186;
	cpu_reset(&C);
}
