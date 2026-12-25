#ifndef START_H
#define START_H
/* Starts another program from the SD card, with the arguments from the meta.xml beside it. Call look_stop() first.
   Only comes back if the program can't be read, and then the card is still open; the Homebrew Channel is what exit() leads to. */
void start_program(const char *path);
#endif
