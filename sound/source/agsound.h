/* Afterglow's sound player: the band (agband.c) and up to four effects at once, on libogc's audio DMA alone.
 * No ASND, no files. The effects are .agsnd files made by pack.py, the music is the .agband file made by bank.py,
 * all played straight from memory; that memory must stay valid (and may lie anywhere) until AgSound_Stop.
 * Don't use it in a program that also runs ASND, such as WiiFlow. GPLv2, like the rest of the start menu. */
#ifndef __AGSOUND_H__
#define __AGSOUND_H__

/* sd:/wiiflow/sound.txt, read by every page: "music=50" and "effects=80", 0 to 100, 0 is off.
 * Without the file, or for a line that is missing, the defaults below count.
 * "chosen=1" says that the file is from update 15 or later. Up to then the menu could forget that the music was turned on
 * again, so a "music=0" without that line doesn't count: the music is on until it's turned off once more. */
#define AGSOUND_SETTINGS "/wiiflow/sound.txt"
#define AGSOUND_MUSIC_DEFAULT	50
#define AGSOUND_EFFECTS_DEFAULT	80

void AgSound_Volumes(int music, int effects);			// 0 to 100, at any time, also before Start
void AgSound_ReadSettings(const char *text, int size);		// the content of the settings file; sets the volumes
int  AgSound_Chosen(void);					// 0 if the file that was read has no "chosen=1": it should be written anew
int  AgSound_WriteSettings(char *text, int size);		// fills in the file's new content, returns its length

void AgSound_Start(void);					// after AUDIO_Init; effects work from here on
int  AgSound_Music(const void *agband, unsigned int size, int fade_ms);	// 1 if the file is usable; fades in; once per Start
							// while the intro plays: the tune joins within 4.5 s, on the beat, without a fade
int  AgSound_Intro(const void *agband, unsigned int size);	// music for the opening, at once; repeats its end until AgSound_Music
void AgSound_IntroLand(void);				// the opening was skipped or is over: the landing comes now, if it hasn't yet
void AgSound_MusicLevel(int percent, int ms);			// 25 for the screen saver, 100 to come back, 0 before a game
int  AgSound_Effect(const void *agsnd, unsigned int size);	// plays at once; the oldest effect gives way to a fifth
/* A game in the menu (play.c): more() adds its next frames, 32 kHz stereo, to sum. Called from an interrupt; NULL ends it. */
void AgSound_Stream(int (*more)(int *sum, int frames));
void AgSound_Stop(void);					// silent at once, returns within a few ms; call before any other program or game starts

void AgSound_Mix(short *out, int frames);			// fills in stereo at 32 kHz; only for tests
/* microseconds that the longest piece of music took to calculate; each lasts 16000 */
unsigned int AgSound_Longest(void);
#endif
