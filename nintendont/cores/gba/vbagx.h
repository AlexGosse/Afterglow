/* what the engine wants to know of Visual Boy Advance GX's settings */
#ifndef _VBAGX_H_
#define _VBAGX_H_
struct SEmuSettings
{
	bool colorize;
	bool dynamicRecompilation;
	int offsetMinutesUtc;
};
extern struct SEmuSettings EmuSettings;
#endif
