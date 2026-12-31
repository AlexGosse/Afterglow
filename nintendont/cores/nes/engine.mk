F	:= fceultra
nes_SRC	:= nes.cpp kernels.S filter.S sound_fast.S video.S bus.S $(patsubst nes/%,%,$(wildcard nes/$F/*.cpp nes/$F/boards/*.cpp nes/$F/boards/*.c nes/$F/input/*.cpp nes/$F/utils/*.cpp nes/$F/utils/*.c))
nes_FLAGS := -DFCEUGX -DFORMAT_PAL8 -DFRAMESKIP -DPSS_STYLE=1 -DPATH_MAX=1024 -DHAVE_ASPRINTF -Ines/fceultra
nes_FLAGSXX := -Wno-narrowing
build/nes/nes.cpp.o: nes/expand.h
build/nes/nes.cpp.o build/nes/fceultra/filter.cpp.o build/nes/fceultra/sound.cpp.o build/nes/fceultra/ppu.cpp.o: nes/kernels.h
build/nes/fceultra/x6502.cpp.o: nes/cpu.h
build/nes/fceultra/boards/vrc2and4.cpp.o build/nes/fceultra/boards/vrc6.cpp.o build/nes/fceultra/boards/vrc7.cpp.o: nes/vrc_irq.h nes/kernels.h
build/nes/fceultra/ppu.cpp.o: nes/fceultra/pputile.inc
build/nes/fceultra/boards/mmc5.cpp.o build/nes/fceultra/boards/vrc6.cpp.o build/nes/fceultra/boards/n106.cpp.o build/nes/fceultra/boards/69.cpp.o: nes/kernels.h
