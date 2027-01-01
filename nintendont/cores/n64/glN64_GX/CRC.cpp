/**
 * glN64_GX - CRC.cpp
 * Copyright (C) 2003 Orkin
 * Copyright (C) 2008, 2009 sepp256 (Port to Wii/Gamecube/PS3)
 *
 * glN64 homepage: http://gln64.emulation64.com
 * Wii64 homepage: http://www.emulatemii.com
 * email address: sepp256@gmail.com
 *
**/

#ifndef __LINUX__
# include <windows.h>
#else
# include "../main/winlnxdefs.h"
#endif // __LINUX__
#include "gbi_abi.h"

#define CRC32_POLYNOMIAL     0x04C11DB7

unsigned long CRCTable[ 256 * 4 ];

DWORD Reflect( DWORD ref, char ch )
{
     DWORD value = 0;

     // Swap bit 0 for bit 7
     // bit 1 for bit 6, etc.
     for (int i = 1; i < (ch + 1); i++)
     {
          if(ref & 1)
               value |= 1 << (ch - i);
          ref >>= 1;
     }
     return value;
}

void CRC_BuildTable()
{
    DWORD crc;

    for (int i = 0; i < 256; i++)
	{
        crc = Reflect( i, 8 ) << 24;
        for (int j = 0; j < 8; j++)
			crc = (crc << 1) ^ (crc & (1 << 31) ? CRC32_POLYNOMIAL : 0);
        
        CRCTable[i] = Reflect( crc, 32 );
    }

    for (int i = 0; i < 256; i++)
    {
        for (int j = 0; j < 3; j++)
            CRCTable[256 * (j + 1) + i] = (CRCTable[256 * j + i] >> 8) ^ CRCTable[CRCTable[256 * j + i] & 0xFF];
}
}

DWORD CRC_Calculate( DWORD crc, void *buffer, DWORD count )
{
    BYTE *p;
	DWORD orig = crc;

    p = (BYTE*) buffer;

    while (count > 3)
    {
        crc ^= *(unsigned int*) p; p += 4;
        crc = CRCTable[3 * 256 + (crc & 0xFF)]
            ^ CRCTable[2 * 256 + ((crc >> 8) & 0xFF)]
            ^ CRCTable[1 * 256 + ((crc >> 16) & 0xFF)]
            ^ CRCTable[0 * 256 + ((crc >> 24))];

        count -= 4;
    }

	while (count--) 
		crc = (crc >> 8) ^ CRCTable[(crc & 0xFF) ^ *p++];

    return crc ^ orig;
}

DWORD CRC_CalculatePalette( DWORD crc, void *buffer, DWORD count )
{
    BYTE *p;
	DWORD orig = crc;

    p = (BYTE*) buffer;
    while (count--)
	{
		crc = (crc >> 8) ^ CRCTable[(crc & 0xFF) ^ *p++];
		crc = (crc >> 8) ^ CRCTable[(crc & 0xFF) ^ *p++];

		p += 6;
	}

    return crc ^ orig;
}

// Each word turns the state a, b into b, a + word + (b turned left by 9). The end is that of
// Bob Jenkins' lookup3 (public domain). Words are big-endian. The value only names a texture
// while the game runs. hash.S has the PowerPC version.
#ifdef AG_GBI_PPC
extern "C" DWORD ag_hash( DWORD hash, const void *buffer, DWORD count );
extern "C" DWORD ag_hash_palette( DWORD hash, const void *palette, DWORD entries );
extern "C" DWORD ag_hash_rows( DWORD hash, const void *tmem, DWORD first, DWORD line, DWORD bytes, DWORD rows );

DWORD Hash_Calculate( DWORD hash, void *buffer, DWORD count )
{
	return ag_hash( hash, buffer, count );
}

DWORD Hash_Palette( DWORD hash, const void *palette, DWORD entries )
{
	return ag_hash_palette( hash, palette, entries );
}

DWORD Hash_Rows( DWORD hash, const void *tmem, DWORD first, DWORD line, DWORD bytes, DWORD rows )
{
	return ag_hash_rows( hash, tmem, first, line, bytes, rows );
}
#else
static inline DWORD HashTurn( DWORD x, int n )
{
	return (x << n) | (x >> (32 - n));
}

static inline void HashRow( DWORD *state, const BYTE *p, DWORD count )
{
	for (DWORD i = 0; i < count; i += 4)
	{
		DWORD word = 0;
		for (DWORD j = i; j < i + 4 && j < count; j++)
			word |= (DWORD) p[j] << (24 - 8 * (j & 3));
		const DWORD next = state[0] + word + HashTurn( state[1], 9 );
		state[0] = state[1];
		state[1] = next;
	}
}

static inline DWORD HashEnd( const DWORD *state )
{
	DWORD a = state[0], b = state[1], c = 0xDEADBEEF;

	c ^= b; c -= HashTurn( b, 14 );
	a ^= c; a -= HashTurn( c, 11 );
	b ^= a; b -= HashTurn( a, 25 );
	c ^= b; c -= HashTurn( b, 16 );
	a ^= c; a -= HashTurn( c, 4 );
	b ^= a; b -= HashTurn( a, 14 );
	c ^= b; c -= HashTurn( b, 24 );
	return c;
}

DWORD Hash_Calculate( DWORD hash, void *buffer, DWORD count )
{
	DWORD state[2] = { 0xDEADBEEF + hash + count, 0xDEADBEEF + hash + count + 1 };

	HashRow( state, (const BYTE*) buffer, count );
	return HashEnd( state );
}

// A palette in TMEM has one entry in each doubleword, and textures only use the first two bytes.
DWORD Hash_Palette( DWORD hash, const void *palette, DWORD entries )
{
	DWORD state[2] = { 0xDEADBEEF + hash + entries, 0xDEADBEEF + hash + entries + 1 };

	for (DWORD i = 0; i < entries; i++)
		HashRow( state, (const BYTE*) palette + 8 * i, 4 );
	return HashEnd( state );
}

// Rows of a texture in TMEM, which has 512 doublewords. first and line count doublewords.
// A row stops at the end of TMEM, and the next one may be back at its start.
DWORD Hash_Rows( DWORD hash, const void *tmem, DWORD first, DWORD line, DWORD bytes, DWORD rows )
{
	DWORD state[2] = { 0xDEADBEEF + hash + bytes, 0xDEADBEEF + hash + bytes + rows };

	for (; rows; rows--, first += line)
	{
		const DWORD offset = first & 0x1FF, room = (512 - offset) << 3;
		HashRow( state, (const BYTE*) tmem + (offset << 3), (bytes < room) ? bytes : room );
	}
	return HashEnd( state );
}
#endif
