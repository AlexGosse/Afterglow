# Builds the emulators' engines: one object file for each, for the menu to be linked with. See include/core.h.
#   make -C cores -j4
# Everything in an engine's file is private to it but its core_<name>, so the engines can't get in each other's way.
include $(DEVKITPPC)/wii_rules
ENGINES	:= nes $(patsubst %/engine.mk,%,$(wildcard snes/engine.mk gba/engine.mk n64/engine.mk))
HERE	:= $(CURDIR)
FLAGS	:= -O3 $(MACHDEP) $(AG_FLAGS) -DGEKKO -DHW_RVL -fomit-frame-pointer -fno-strict-aliasing -fno-common -ffunction-sections \
	-fno-asynchronous-unwind-tables -fno-unwind-tables -I$(HERE)/include -I$(LIBOGC_INC) -I$(DEVKITPRO)/portlibs/ppc/include -w
FLAGSXX	:= -fno-exceptions -fno-rtti -fno-threadsafe-statics

all: $(ENGINES:%=build/%.o)

define ENGINE
include $(1)/engine.mk
$(1)_OBJ := $$(patsubst %,build/$(1)/%.o,$$($(1)_SRC))
build/$(1)/%.c.o: $(1)/%.c
	@mkdir -p $$(@D); echo $(1)/$$*.c
	@$$(CC) $$(FLAGS) $$($(1)_FLAGS) $$($(1)_CONLY) -c $$< -o $$@
build/$(1)/%.cpp.o: $(1)/%.cpp include/core.h
	@mkdir -p $$(@D); echo $(1)/$$*.cpp
	@$$(CXX) $$(FLAGS) $$(FLAGSXX) $$($(1)_FLAGS) $$($(1)_FLAGSXX) -c $$< -o $$@
build/$(1)/%.S.o: $(1)/%.S
	@mkdir -p $$(@D); echo $(1)/$$*.S
	@$$(CC) $$(FLAGS) $$($(1)_FLAGS) $$($(1)_CONLY) -c $$< -o $$@
build/$(1).o: $$($(1)_OBJ) names.txt
	$$(CXX) $(MACHDEP) -nostdlib -r -Wl,--gc-sections -Wl,-u,core_$(1) -Wl,-e,core_$(1) -Wl,--force-group-allocation -o build/$(1)-all.o $$($(1)_OBJ) -lstdc++
	$$(OBJCOPY) --redefine-syms=names.txt --keep-global-symbol=core_$(1) -R .eh_frame -R .gcc_except_table -R '.debug*' build/$(1)-all.o $$@
endef
$(foreach e,$(ENGINES),$(eval $(call ENGINE,$(e))))

clean:
	rm -rf build
