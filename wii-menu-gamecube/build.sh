#!/bin/sh
# Needs devkitPPC with libogc and libfat, and DEVKITPPC and DEVKITPRO set.
set -e
cd "$(dirname "$0")"; export PATH=$DEVKITPPC/bin:$DEVKITPRO/tools/bin:$PATH
make -C loader
mkdir -p out
( echo "static const unsigned char loader_bin[] __attribute__((aligned(32))) = {"; od -An -v -tu1 loader/loader.bin | sed 's/  */,/g;s/^,//;s/$/,/'; echo "};"; echo "#define loader_bin_size (sizeof loader_bin)" ) > source/loader_bin.h
powerpc-eabi-g++ -O2 -Wall -DGEKKO -mrvl -mcpu=750 -meabi -mhard-float -I$DEVKITPRO/libogc/include source/*.cpp -o out/boot.elf -L$DEVKITPRO/libogc/lib/wii -lfat -logc -lm
elf2dol out/boot.elf out/boot.dol
