# snes.c includes all other C sources
snes_SRC := snes.c color.S tiles.S
snes_CONLY := -std=gnu11
snes_FLAGS := -fdata-sections -Isnes
