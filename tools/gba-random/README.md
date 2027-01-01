# Random Thumb programs for the Game Boy Advance translator

`gen.py SEED COUNT UNALIGNED > /dev/null` writes `t.s` with COUNT random Thumb functions: loads from the cartridge and the work RAM (with UNALIGNED 1 also from odd addresses), shifts, arithmetic, flags and branches. `main.c` runs each of them three times and shows, for each one, a small colored block made from its registers, flags and memory, and above them one number for everything so far and one for the time.

    python3 gen.py 1 400 0
    arm-none-eabi-gcc -DN=400 -mthumb -mthumb-interwork -mcpu=arm7tdmi -O2 -specs=gba.specs main.c t.s -o r.elf
    arm-none-eabi-objcopy -O binary r.elf r.gba

Run it in Dolphin with the menu as it is, and with a build whose `useJIT` in `GBA-thumb.cpp` is always false. The blocks and the white and red rows 1, 3 and 5 must be the same. Rows 2, 4 and 6 are the time, which the translator counts about 1% differently.
