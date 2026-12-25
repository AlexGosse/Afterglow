/* Afterglow's band: plays a piece from recorded single notes and a score, so that repeated music costs nothing.
 * Plain C, no libraries but math.h; everything is mixed at 32 kHz in stereo, with a room around it.
 * The .agband file (made by bank.py) is read in place and must stay in memory while it plays. GPLv2. */
#ifndef __AGBAND_H__
#define __AGBAND_H__
int  AgBand_Open(const void *file, unsigned int size);	// 1 if usable; starts at the first round
void AgBand_Seek(int round, unsigned int frame);	// for previews; notes already sounding there are left out
void AgBand_Render(short *out, int frames);		// frames must be a multiple of 32; not from an interrupt (uses floats)
#ifdef AGBAND_TEST
extern int agbandSolo, agbandMost, agbandLost;		// only this instrument; most voices at once; notes that found no voice
extern float agbandRoom;
#endif
#endif
