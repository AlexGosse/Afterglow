# snes.c includes all other C sources
snes_SRC := snes.c color.S tiles.S audio.S cpu_fast.S mode7.S dma.S chip.S backgrounds.S windows.S
snes_CONLY := -std=gnu11
snes_FLAGS := -fdata-sections -Isnes
build/snes/snes.c.o: $(wildcard snes/*.h snes/*.c)
