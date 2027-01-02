#!/usr/bin/env bash
# Run in a fresh devkitPro PPC container from the Afterglow checkout.
set -euo pipefail
# Make's wii_rules adds this path only inside make, not for direct tools.
export PATH="${DEVKITPPC:-${DEVKITPRO:-/opt/devkitpro}/devkitPPC}/bin:$PATH"
root=$PWD
# Reference builds retain the original C paths for differential testing.
# Select the same architecture guards with devkitPPC and Clang.
ppc_flags=-D__powerpc__=1
ag_flags=
if [[ ${AFTERGLOW_PORTABLE:-0} == 1 ]]; then
  ag_flags=-DAFTERGLOW_PORTABLE
fi
version=$(awk '/^\+#define UPDATE_NUMBER/ {gsub(/"/,"",$3);print $3}' nintendont/start-menu.patch)
[[ $version =~ ^[0-9]{1,4}$ ]]
mkdir build-menu
cd build-menu
git clone -q --depth 1 -b v1.13.3 https://github.com/project-slippi/Nintendont.git menu
cd menu
test "$(git rev-parse HEAD)" = bea169ecd170f9b49b73c49e831189afd0dc8c9b
git apply --whitespace=nowarn "$root/nintendont/start-menu.patch"
# Look for the places to patch in a GameCube game with ARM assembly. Reference builds keep the C search.
patch_scan() {
  [[ -z $ag_flags ]] || return 0
  cp "$root"/nintendont/arm/PatchScan{.c,.h,Asm.S} kernel/
  sed -i 's/\r$//' kernel/Patch.c
  git apply --whitespace=nowarn "$root/nintendont/arm/patch-scan.patch"
  # Where the game lies on the drive, read in large parts.
  cp "$root"/nintendont/arm/FatMap{.c,.h,Asm.S} kernel/
  git apply --whitespace=nowarn "$root/nintendont/arm/fat-map.patch"
  local more="PatchScan.o PatchScanAsm.o FatMap.o FatMapAsm.o"
  sed -i "s/ Patch\.o / Patch.o $more /;s/\tPatch\.o /\tPatch.o $more /" kernel/Makefile
  test "$(grep -c "$more" kernel/Makefile)" = 1
}
# What the menu has read and Nintendont for the other GameCube games needs again stays in memory.
keep() {
  [[ -z $ag_flags ]] || return 0
  cp "$root"/nintendont/loader-parts/keep.h loader/include/
  cp "$root"/nintendont/loader-parts/keep.c loader/source/
  sed -i 's/\r$//' loader/source/{main,Patches}.c
  git apply --whitespace=nowarn "$root/nintendont/loader-parts/keep-ios.patch" "$root/nintendont/loader-parts/$1"
}
patch_scan
keep menu.patch
# Build the last Wii loading stage from the same pinned WiiFlow revision as the games menu.
git init -q "$root/build-menu/flow"
(
  cd "$root/build-menu/flow"
  git fetch --depth=1 -q https://github.com/Fledge68/WiiFlow_Lite.git 69c0d4d61984f4ed6fca51b4520320cadfac960d
  git checkout -q --detach FETCH_HEAD
  test "$(git rev-parse HEAD)" = 69c0d4d61984f4ed6fca51b4520320cadfac960d
  git apply --whitespace=nowarn "$root/menu/afterglow-menu.patch"
  sed -i 's/\r$//' source/menu/menu_game_boot.cpp source/gui/video.cpp
  git apply --whitespace=nowarn "$root/nintendont/game-transition.patch"
  sed -i 's/\r$//' source/gui/texture.cpp
  git apply --whitespace=nowarn "$root/nintendont/games-ppc.patch"
  # Share the launcher geometry with WiiFlow. Keep the original reference header.
  if [[ -z $ag_flags ]]; then
    cp "$root/build-menu/menu/loader/include/"{pipes,sky,calm}.h source/menu/
    cp "$root"/nintendont/ppc/{text_metrics,text_emit,nine_grid,game_dots,game_shelf,shelf_nav,game_titles,game_fav_line,game_input,game_tiles,game_words,calm_step}.S source/gui/
    cp "$root"/nintendont/ppc/audio.S source/gui/ag_pcm.S
    sed -i '/^CFLAGS[[:space:]]*=/a CFLAGS += -D__powerpc__=1 -DAG_GAME_PCM_PPC' Makefile.main
    sed -i '/^CXXFLAGS[[:space:]]*=/a CXXFLAGS += -DAG_GAME_TEXT_PPC -DAG_GAME_GRID_PPC -DAG_GAME_DOTS_PPC -DAG_GAME_SHELF_PPC -DAG_GAME_TITLES_PPC -DAG_GAME_INPUT_PPC' Makefile.main
    cp "$root"/nintendont/ppc/pipe_{ring,project,emit}.S "$root"/nintendont/ppc/sky_{strip,row}.S source/gui/
  fi
  if [[ -n $ag_flags ]]; then
    sed -i "/^CXXFLAGS[[:space:]]*=/a CXXFLAGS += $ag_flags" Makefile.main
  fi
  cp "$root"/menu/images/*.png data/images/
  mkdir -p data/effects out
  cp "$root"/menu/effects/* data/effects/
  cp "$root/build-menu/menu/loader/include/waitdots.h" resources/wiiflow_game_booter/source/waitdots.h
  # The moving background behind the cover of a Wii game that starts, in all three programs.
  for to in source/menu resources/wiiflow_game_booter/source; do
    cp "$root"/build-menu/menu/loader/include/waitsky.h "$root"/build-menu/menu/loader/source/waitsky.c "$to/"
  done
  cp "$root/build-menu/menu/loader/include/sky.h" resources/wiiflow_game_booter/source/
  cd resources/wiiflow_game_booter
  sed -i 's/\r$//' source/main.cpp source/disc.h source/disc.c source/apploader.c homemenu/payload.c
  git -C ../.. apply --whitespace=nowarn --directory=resources/wiiflow_game_booter "$root/nintendont/launch-video.patch"
  if [[ -n $ag_flags ]]; then
    sed -i "/^CXXFLAGS[[:space:]]*=/a CXXFLAGS += $ag_flags" Makefile
  else
    # The same for Wii games, in PowerPC assembly.
    cp "$root"/nintendont/booter/GameScan.{S,h} source/
    cp "$root"/nintendont/ppc/sky_{strip,row}.S source/
    sed -i 's/\r$//' source/{apploader,homemenu,patchcode,videopatch}.c
    git -C ../.. apply --whitespace=nowarn --directory=resources/wiiflow_game_booter "$root/nintendont/booter/game-scan.patch"
  fi
  sed -i "/^CFLAGS[[:space:]]*=/a CFLAGS += $ppc_flags $ag_flags" Makefile
  # Favor compact code in the memory-limited pause screen. Keep the original linker size assertion.
  sed -i 's/gcc -Os /gcc -Oz -Wl,-Map=home.map /' homemenu/make.sh
  bash -e homemenu/make.sh || { grep -E '^\.all|_end =' homemenu/home.map || true; exit 1; }
  test -s homemenu/payload.bin
  make -j4
  test -s booter.bin
  mkdir -p "$root/card/apps/wiiflow/bins"
  cp booter.bin "$root/card/apps/wiiflow/bins/ext_booter.bin"
  cd ../..
  make -k -j4 -f Makefile.main CC="powerpc-eabi-gcc -std=gnu17"
  cp out/boot.dol "$root/card/apps/wiiflow/games.dol"
)
cp -r "$root/nintendont/cores" .
# The loader flattens all source directories into one object directory.
for asm in "$root"/nintendont/ppc/*.S; do
  name=${asm##*/}
  for other in loader/{source,source/unzip,pages,bearssl}/"${name%.S}".{c,cpp,s,S} common/config/"${name%.S}".{c,cpp,s,S}; do
    if [[ -f $other ]]; then
      echo "Loader object collision between $asm and $other" >&2
      exit 1
    fi
  done
  cp "$asm" loader/source/
done
cp "$root"/nintendont/start-menu-data/* loader/data/
# Keep the shipped booter for the portable comparison. The loader embeds
# this file as data, so a change to its source needs an explicit rebuild.
if [[ ${AFTERGLOW_PORTABLE:-0} != 1 ]]; then
  (
    cd loader/booter
    powerpc-eabi-gcc -mcpu=750 -meabi -nostdlib -nostartfiles -Wl,--build-id=none \
      -T link.ld crt0.s "$root/nintendont/booter/launch.S" -o booter.elf
    powerpc-eabi-objcopy -O binary -j .text booter.elf ../data/booter.bin
    test -s ../data/booter.bin
  )
fi
asset() {
  curl -fsSL --retry 3 "https://raw.githubusercontent.com/Fledge68/WiiFlow_Lite/69c0d4d61984f4ed6fca51b4520320cadfac960d/data/$1" -o "loader/data/$2"
  test "$(git hash-object "loader/data/$2")" = "$3"
}
asset wfstub.bin menu_stub.bin 6c1e3eb544abcb57425413065aac6d6726205e96
asset images/player1_point.png pointer1.png 73ce749c69d53ad6164016f426091ad51c09b9f0
asset images/player2_point.png pointer2.png ac67f4e5e010681140eb13cac217ed66cf3f4e3b
asset images/player3_point.png pointer3.png 2c0d538930cdeddf7dfbde4f00327337715f0e3e
asset images/player4_point.png pointer4.png 4d8d0d027efe3b2538512eed9fbb3367a0e50ae8
# Reading the menu's own PNGs would hold up its first picture. Reference builds keep them.
packed=
if [[ -z $ag_flags ]]; then
  python3 "$root/nintendont/pack-pictures.py" loader/data
  packed="-DAG_PACKED -DAG_BAND"
fi
git add -Af
git -c user.name=Afterglow -c user.email=build@localhost commit -qm "Afterglow $version"
git tag "v1.13.3-afterglow$version"
make -C cores -j4 AG_FLAGS="$ppc_flags $ag_flags"
make -j4 EXTRA="${EXTRA:-} $ppc_flags $ag_flags $packed"
mkdir -p "$root/card/apps/wiiflow/cores"
cp loader/loader.dol "$root/card/apps/wiiflow/boot.dol"
for core in nes snes n64 gba; do
  cp "loader/cores-out/$core.core" "$root/card/apps/wiiflow/cores/"
done
# GameCube games other than Melee start in a Nintendont of their own.
git init -q "$root/build-menu/gamecube"
cd "$root/build-menu/gamecube"
git fetch --depth=1 -q https://github.com/FIX94/Nintendont.git 7a183459939653cb7bcf59ab137c2758a9f9fae0
git checkout -q --detach FETCH_HEAD
test "$(git rev-parse HEAD)" = 7a183459939653cb7bcf59ab137c2758a9f9fae0
git apply --whitespace=nowarn "$root/nintendont/gamecube-fast-start.patch"
patch_scan
[[ -n $ag_flags ]] || sed -i 's/\r$//' loader/source/{global,font}.c loader/include/global.h
keep gamecube.patch
[[ -n $ag_flags ]] || cp "$root"/nintendont/ppc/{keep_copy,ios_scan}.S loader/source/
git add -Af
git -c user.name=Afterglow -c user.email=build@localhost commit -qm "Afterglow $version"
make -j4
mkdir -p "$root/card/apps/nintendont"
cp loader/loader.dol "$root/card/apps/nintendont/boot.dol"
# Slippi Online starts in a program of its own, made from SlippWii. It is not built in parts at the same time: its
# Makefile compiles files that are still being made then.
git init -q "$root/build-menu/online"
cd "$root/build-menu/online"
git fetch --depth=1 -q https://github.com/2gifts/SlippWii.git 5b9f8e34d61bdf01c3ee403c8c884816455c0d02
git checkout -q --detach FETCH_HEAD
test "$(git rev-parse HEAD)" = 5b9f8e34d61bdf01c3ee403c8c884816455c0d02
git apply --whitespace=nowarn "$root/nintendont/slippi-online/slippi-online.patch"
cp "$root/nintendont/slippi-online/background.png" Nintendont/loader/data/
git add -Af
git -c user.name=Afterglow -c user.email=build@localhost commit -qm "Afterglow $version"
git tag "afterglow$version"
make -C Nintendont -j1
# SlippWii's own checks (tools/build.sh): the kernel's memcpy() doesn't return what C says, and a loader whose BSS starts
# 0x60 bytes behind a whole KB hangs the Wii, so that one is moved.
python3 tools/check_kernel_memcpy.py Nintendont/kernel/kernel.elf
bss() { python3 -c "import struct;d=open('Nintendont/loader/loader.dol','rb').read();print(struct.unpack('>I',d[0xD8:0xDC])[0]%0x400)"; }
if [[ $(bss) == 96 ]]; then
  head -c 32 /dev/zero > Nintendont/loader/data/zz_pad.bin
  make -C Nintendont/loader -j1
  test "$(bss)" != 96
fi
cp Nintendont/loader/loader.dol "$root/card/apps/wiiflow/bins/slippi-online.dol"
