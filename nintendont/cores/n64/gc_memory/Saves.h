/* What the game keeps itself, for n64.c. */
#ifndef SAVES_H
#define SAVES_H
#include <stdbool.h>
extern bool sramWritten, flashramWritten, eepromWritten, mempakWritten;
extern unsigned char eeprom[0x800];
extern unsigned char rumbling[4];
void init_eeprom(void);
void format_mempacks(void);
void reset_flashram(void);
#endif
