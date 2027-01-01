gba_SRC := gba.cpp arm.S thumb.S stereo.S blip.S video.S affine.S tiles.S objects.S gb_objects.S gb_render.S gb_palette.S sgb.S $(patsubst gba/%,%,$(filter-out %/gbDis.cpp %/gbPrinter.cpp %/Patch.cpp %/memfile.cpp,$(wildcard gba/vba/*.cpp gba/vba/common/*.cpp \
	gba/vba/common/*.c gba/vba/apu/*.cpp gba/vba/gb/*.cpp gba/vba/gba/*.cpp gba/vba/gba/*.S)))
gba_FLAGS := -DVBAGX -D__ppc__ -DNO_PNG -DHAVE_ZUTIL_H -DBLARGG_NONPORTABLE -DBLARGG_BIG_ENDIAN -DBLARGG_CPU_POWERPC \
	-fdata-sections -Igba -Igba/vba
build/gba/tiles.S.o build/gba/affine.S.o: gba/blend.inc
gba_FLAGSXX := -Wno-register -Wno-reorder
# as upstream: these are big, and -O3 makes them too big for the processor's cache
build/gba/vba/gba/GBA.cpp.o: gba_FLAGSXX += -O2
build/gba/vba/gba/GBA-arm.cpp.o build/gba/vba/gba/GBA-thumb.cpp.o: gba_FLAGSXX += -O2 -fno-unroll-loops
