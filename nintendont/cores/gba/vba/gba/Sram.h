#ifndef SRAM_H
#define SRAM_H

void sramWrite(u32 address, u8 byte);
void sramDelayedWrite(u32 address, u8 byte);

#endif // SRAM_H
