/* Afterglow's band: plays a piece from recorded single notes and a score, so that repeated music costs nothing.
 * Plain C, no libraries but math.h; everything is mixed at 32 kHz in stereo, with a room around it.
 * The .agband file (made by bank.py) is read in place and must stay in memory while it plays. GPLv2. */
#ifndef __AGBAND_H__
#define __AGBAND_H__
int  AgBand_Open(const void *file, unsigned int size);	// 1 if usable; starts at the first round
/* An intro is a file of its own, whose rounds have four bars. Round 1 is the lead-in, played from its first note on; round 2
 * begins with the landing; the last round repeats until AgBand_Follow() gives the piece that takes over after its second or
 * fourth bar, from the given frame on, while everything that sounds rings out. The last two may be called while another thread renders. */
int  AgBand_Intro(const void *file, unsigned int size);
void AgBand_Land(void);				// skip what is left of the lead-in; nothing after it
int  AgBand_Follow(const void *file, unsigned int size, unsigned int from);	// 1 if usable; the intro's file must stay in memory too
void AgBand_Seek(int round, unsigned int frame);	// for previews; notes already sounding there are left out
void AgBand_Render(short *out, int frames);		// frames must be a multiple of 32; not from an interrupt (uses floats)
#ifdef AGBAND_TEST
extern int agbandSolo, agbandMost, agbandLost;		// only this instrument; most voices at once; notes that found no voice
extern float agbandRoom;
#endif
#endif
