#ifndef SOUND_H
#define SOUND_H
/* The menu's music and effects for these pages. Everything stays quiet when the files or the volumes say so. */
#ifdef __cplusplus
extern "C" {
#endif
typedef enum { SOUND_MOVE, SOUND_PICK, SOUND_BACK, SOUND_ERROR, SOUND_WAKE, SOUND_START } Sound;
void sound_open(void);        /* once the SD card is there; effects from here on */
void sound_music(void);       /* reads the music in the background and plays it */
void sound_toggle(void);      /* the music off or on, remembered for all pages */
void sound_play(Sound s);
void sound_rest(int resting); /* the music steps back while the screen rests */
void sound_duck(int other);   /* the music is silent while something else plays */
void sound_wait(void);        /* the SD card is free afterwards: before it is closed or the IOS restarts */
void sound_stop(void);        /* before another program starts */
#ifdef __cplusplus
}
#endif
#endif
