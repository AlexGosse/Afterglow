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

// Bob Jenkins' lookup3 (public domain) over big-endian words. The value only
// names a texture while the game runs. hash.S has the PowerPC version.
#ifdef AG_GBI_PPC
extern "C" DWORD ag_hash( DWORD hash, const void *buffer, DWORD count );

DWORD Hash_Calculate( DWORD hash, void *buffer, DWORD count )
{
	return ag_hash( hash, buffer, count );
}
#else
static inline DWORD HashTurn( DWORD x, int n )
{
	return (x << n) | (x >> (32 - n));
}

DWORD Hash_Calculate( DWORD hash, void *buffer, DWORD count )
{
	const BYTE *p = (const BYTE*) buffer;
	DWORD a, b, c;

	a = b = c = 0xDEADBEEF + count + hash;
	if (count == 0)
		return c;
	for (;;)
	{
		DWORD word[3] = { 0, 0, 0 };
		const DWORD n = count < 12 ? count : 12;
		for (DWORD i = 0; i < n; i++)
			word[i >> 2] |= (DWORD) p[i] << (24 - 8 * (i & 3));
		a += word[0];
		b += word[1];
		c += word[2];
		if (count <= 12)
			break;
		a -= c; a ^= HashTurn( c, 4 );  c += b;
		b -= a; b ^= HashTurn( a, 6 );  a += c;
		c -= b; c ^= HashTurn( b, 8 );  b += a;
		a -= c; a ^= HashTurn( c, 16 ); c += b;
		b -= a; b ^= HashTurn( a, 19 ); a += c;
		c -= b; c ^= HashTurn( b, 4 );  b += a;
		p += 12;
		count -= 12;
	}
	c ^= b; c -= HashTurn( b, 14 );
	a ^= c; a -= HashTurn( c, 11 );
	b ^= a; b -= HashTurn( a, 25 );
	c ^= b; c -= HashTurn( b, 16 );
	a ^= c; a -= HashTurn( c, 4 );
	b ^= a; b -= HashTurn( a, 14 );
	c ^= b; c -= HashTurn( b, 24 );
	return c;
}
#endif
