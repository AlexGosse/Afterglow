#!/usr/bin/env bash
# Run after build-menu.sh in the devkitPPC container. Keep generated code
# separate from hand-written sources, the SD card and signed releases.
set -euo pipefail
# Make's wii_rules adds this path only inside make, not for direct tools.
export PATH="${DEVKITPPC:-${DEVKITPRO:-/opt/devkitpro}/devkitPPC}/bin:$PATH"
out=out/assembly
mkdir -p "$out"
listing() {
  local name=$1 elf=$2
  test -s "$elf"
  powerpc-eabi-objdump -drC "$elf" > "$out/$name.dis"
  powerpc-eabi-size -A "$elf" > "$out/$name.size"
  powerpc-eabi-nm -SC --size-sort "$elf" > "$out/$name.symbols"
}
listing menu build-menu/menu/loader/loader.elf
listing games build-menu/flow/out/boot.elf
listing starter build-menu/flow/resources/wiiflow_game_booter/booter.elf
for core in nes snes gba n64; do
  listing "$core" "build-menu/menu/cores/build/$core-all.o"
done
