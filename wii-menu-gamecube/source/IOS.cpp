/*

priiloader(preloader mod) - A tool which allows to change the default boot up sequence on the Wii console

Copyright (C) 2013-2019  DacoTaco

This program is free software; you can redistribute it and/or
modify it under the terms of the GNU General Public License
as published by the Free Software Foundation version 2.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with this program; if not, write to the Free Software
Foundation, Inc., 51 Franklin Street, Fifth Floor, Boston, MA  02110-1301, USA.

*/

#include <stdio.h>
#include <stdlib.h>
#include <stdarg.h>
#include <unistd.h>
#include <malloc.h>
#include <string>
#include <vector>
#include <algorithm>

#include <gccore.h>
#include <ogc/machine/processor.h>

#include "IOS.hpp"
#include "gecko.h"

#ifndef ALIGN32
#define ALIGN32(x) (((x) + 31) & ~31)
#endif

//IOS Patches

//nand permissions : 42 8b d0 01 25 66 -> 42 8b e0 01 25 66
const IosPatch NandAccessPatcher = {
	//Pattern
	{
		0x42, 0x8B,
		0xD0, 0x01,
		0x25, 0x66
	},

	//Apply Patch
	[](u8* address) {
		gprintf("Found NAND Permission check @ 0x%X, patching...", address);
		WriteRegister8((u32)address + 2, 0xE0);
		WriteRegister8((u32)address + 3, 0x01);
	}
};

//Fakesign : 0x20, 0x07, 0x23, 0xA2  -> 0x20, 0x00, 0x23, 0xA2 || 0x20, 0x07, 0x4B, 0x0B -> 0x20, 0x00, 0x4B, 0x0B
const IosPatch FakeSignOldPatch = {
	//Pattern
	{
		0x20, 0x07,
		0x23, 0xA2
	},

	//Apply Patch
	[](u8* address)
	{
		gprintf("Found (old)fakesign check @ 0x%X, patching...", address);
		WriteRegister8((u32)address + 1, 0x00);
	}
};

const IosPatch FakeSignPatch = {
	//Pattern
	{
		0x20, 0x07,
		0x4B, 0x0B
	},

	//Apply Patch
	[](u8* address)
	{
		gprintf("Found fakesign check @ 0x%X, patching...", address);
		WriteRegister8((u32)address + 1, 0x00);
	}
};

//Es identify : D1 23 -> 00 00
const IosPatch EsIdentifyPatch = {
	//Pattern
	{
		0x68, 0x68,
		0x28, 0x03,
		0xD1, 0x23
	},

	//Apply Patch
	[](u8* address) {
		gprintf("Found EsIdentify check @ 0x%X, patching...", address);
		WriteRegister16((u32)address+4, 0);
	}
};

s8 PatchIOS(std::vector<IosPatch> patches)
{
	if (patches.size() == 0)
		return 0;

	//patching.
	/*TODO : according to sven writex is better then vu pointers (which failed before obviously) and even better would be to load ios(into memory) from nand,patch it, and let starlet load it
	(2:32:37 PM) sven_p:
		i've tried this a few days ago and the only stable thing seems to be to reload to a patched ios kernel
	(2:32:49 PM) sven_p:
		now i just kill ios, get a kernel from nand, patch it, and make starlet jump to it :)
	(2:33:47 PM) sven_p:
		in my experience: reload ios > write* >>> vu pointers
	(4:29:09 PM) sven_p:
		a) kill ios (disable irqs or something)
	(4:29:26 PM) sven_p:
		b) overwrite all thread contexts with a jump to 0x11000000 (or some other ptr in mem2)
	(4:29:32 PM) sven_p:
		c) load ios kernel from nand and apply patches*/

	if (ReadRegister32(0x0d800064) != 0xFFFFFFFF)
		return -1;

	if (ReadRegister16(0x0d8b420a))
		WriteRegister16(0x0d8b420a, 0); //there is more you can do to make more available but meh, not needed

	if (ReadRegister16(0x0d8b420a))
		return -2;

	//look in MEM2
	gprintf("Patching IOS in MEM2...");
	u32 patchesFound = 0;
	u8* mem_block = reinterpret_cast<u8*>(ReadRegister32(0x80003130));
	u32 mem_length = 0x93FFFFFF - (u32)mem_block;
	if(mem_length > 0x03FFFFFF)
		mem_length = 0x100;
	ICInvalidateRange(mem_block, mem_length);
	DCFlushRange(mem_block, mem_length);
	
	while ((u32)mem_block < 0x93FFFFFF)
	{
		auto iterator = std::find_if(patches.begin(), patches.end(), [&patchesFound, mem_block](const IosPatch& iosPatch)
		{
			s32 patchSize = iosPatch.Pattern.size();
			if (memcmp(mem_block, &iosPatch.Pattern[0], patchSize) != 0)
				return false;

			//Apply patch
			iosPatch.Patch(mem_block);

			//flush cache
			u8* address = (u8*)(((u32)mem_block) >> 5 << 5);
			DCFlushRange(address, (patchSize >> 5 << 5) + 64);
			ICInvalidateRange(address, (patchSize >> 5 << 5) + 64);
			patchesFound++;
			return true;
		});

		if (iterator != patches.end() && patchesFound == patches.size())
			break;

		mem_block++;
	}

	WriteRegister16(0x0d8b420a, 1);
	return patchesFound;
}