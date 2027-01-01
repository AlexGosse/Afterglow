# Wii assembly migration

## First PowerPC routines

This branch contains a partial migration. Update 36 is the reference release. The following synthetic tests run big-endian PowerPC instructions in Unicorn. The counts compare the C or C++ reference compiled with Zig 0.13.0 against the candidate. They do not predict Wii milliseconds or frames per second. Caches, memory stalls and device I/O can change results on hardware.

| Routine and test input | Reference instructions | Candidate instructions |
|---|---:|---:|
| Pause blur, 68 × 36 pixels | 132,383 | 22,265 |
| One 480-line fade step | 2,304,008 | 1,920,006 |
| GX RGB565 upload, 256 × 4 | 1,241 | 987 |
| GX RGB555 upload, 256 × 4 | 4,832 | 4,060 |
| NES palette, 256 × 240 | 261,125 | 215,047 |
| SNES plain palette line, 256 pixels | 1,093 | 883 |
| GBA stereo swap, 533 pairs | 1,869 | 1,678 |
| N64 word reversal, 1 KiB | 794 | 650 |
| N64 adjacent byte swaps, 1 KiB | 1,950 | 1,286 |
| Menu cover, 112 × 156, including header | 333,872 | 82,600 |
| WiiFlow RGBA8 conversion, 112 × 156, either direction | 316,699 | 77,718 |
| WiiFlow RGB565 conversion, 112 × 156 | 281,759 | 86,458 |
| PCM gain, clipping and channel order, 512 frames | 14,129 | 11,810 |

The audio comparison covers steady gain and packing. Effects, decoding and device I/O run outside that benchmark. Additional checks cover controller masks and 112 × 84 save-state thumbnails. No performance estimate has been made for those two routines.

The blur includes a C algorithm change. It caches three rows of tile sums in 3,840 bytes of static memory. Assembly computes those sums once per tile. The fade grows from 92 to 424 bytes of code in the isolated test. Its display waits stay the same. The N64 routines only run on byte-swapped images.

Run `python tools/assembly/check.py` with Zig 0.13.0 on PATH or set `ZIG` to its executable. Python needs `unicorn==2.1.4` and `pyelftools==0.33`. Inputs are synthetic. No games are required.

The [comparison workflow](../.github/workflows/assembly.yml) builds two independent trees in the release container. Set `AFTERGLOW_PORTABLE=1` before running `bash nintendont/build-menu.sh` in a fresh checkout for the C paths. The default selects the new PowerPC paths. Run `bash tools/assembly/listings.sh` in the same container to collect disassembly, symbol and section reports under `out/assembly`. Generated listings are for inspection. The workflow has no release step. Keep each menu with its own four core files.

## N64 recompiler

The default build runs the whole MIPS to PowerPC translator in assembly. `recompile_alu.S` holds the integer opcodes, `recompile_mem.S` loads and stores, `recompile_cop1.S` floating point and `recompile_flow.S` branches, COP0 and the opcode tables. Shared macros sit in `recompile.inc`. The rest of `MIPS-to-PPC.c` from `extractUpper16` on is the portable reference. Both must emit the same words, so change them together.

`tests/cores/n64_recompile.py` translates generated guest functions with both versions and compares every emitted word and the translator state. The counts below cover 15 functions per row and include the unchanged C passes around the translator.

| Generated guest code | C instructions | Assembly instructions |
|---|---:|---:|
| Integer | 1,140,766 | 671,654 |
| Loads and stores | 3,426,489 | 1,836,277 |
| Floating point | 1,028,806 | 677,462 |
| COP0 | 671,429 | 428,114 |
| Branches | 2,551,655 | 1,546,674 |
| Mixed | 1,998,077 | 1,249,655 |

These instructions run when a game reaches code for the first time or again after it was dropped. They do not run on every frame, so they affect hitches and not the steady frame rate.

Four corrections apply to both versions:

- A run of accesses ends at the end of the function instead of reading past it.
- Runs at negative offsets are merged, and a run no longer continues from `0x7ffc` to `0x8000`.
- `SC` writes 0 to its register when the link was lost.
- `DDIV` stores the corrected sign of the remainder.

The dispatcher keeps 256 recent entry points with their code address. A function return that cannot be linked then skips the page's function tree. Freeing or compiling any function drops all entries. In `tests/cores/n64_dispatch.py`, 1,500 returns into 24 functions take 310,453 instructions instead of 372,166, including the modeled guest code. When six pages compete for the same entries the count rises from 307,073 to 327,137. A return without an interrupt, a pending link or a changed page runs the recent entry directly. The entries use 4 KiB of memory.

`n64.core` shrinks from 499,232 to 475,328 bytes. None of this has been measured on a Wii.

### Triangles and the texture hash

Each texture is found again by a hash of its data. `glN64_GX/hash.S` uses lookup3, which has no multiplications, in place of xxHash. The values are only compared with each other while a game runs. The C++ version in `CRC.cpp` gives the same values.

`triangle.S` also decides whether a triangle uses the game's own projection and sends the finished vertices to the graphics chip. The projection test stops at the first vertex that settles it. `OGL_DrawTriangles()` sets the vertex layout only after something else has changed it, so any other code that sets a layout has to call `OGL_ClearVtxDesc()` first. `tests/cores/n64_draw.py` checks that, the hash and the order of everything that reaches the chip.

| Input | C++ instructions | Assembly instructions |
|---|---:|---:|
| 255 vertices with the game's projection, both textures | 35,147 | 5,120 |
| 255 vertices without it, both textures | 38,475 | 8,183 |
| 128 triangles added, both textures | 89,792 | 53,951 |

In Dolphin, which models instruction times only roughly, one picture of Goose 64 takes 8% less work than in Update 44 and one of a program with 100 turning cubes 12% less. That includes the dispatcher above. Times on a Wii are not known.

## N64 game loading

An N64 game starts after its first 1,088 KiB, which covers the 1 MiB that every game copies at the start. Before, games of up to 16 MiB were read completely first and bigger ones by 4 MiB. The main thread then reads the rest in pieces of 64 KiB while the game runs, and serves a piece that the game needs at once in between. Each of the first 256 pieces has its own place in the cache, so a game of up to 16 MiB is read once and its file is closed. If a piece cannot be read, the game sees zeros there, as bigger games already did.

In Dolphin with a simulated 10 MB/s card, opening an 8 MiB file until the game runs takes 170 ms instead of 966 ms. The work besides reading is about 50 ms of that. Times on a Wii are not known. `tests/cores/n64_stream.py` runs the menu code and `cartridge.S` together with requests and reading ahead in random order.

## Wii and GameCube game loading

Before a game runs, its whole program is searched for places to patch. For a GameCube game, Melee included, Nintendont's kernel does that on the Wii's 243 MHz ARM processor. For a Wii game the starter does it on the PowerPC, once for each kind of patch. Nearly every word is nothing to patch, so assembly now passes over those. The C code still judges and patches every place that is left.

- [PatchScanAsm.S](../nintendont/arm/PatchScanAsm.S) and [PatchScan.c](../nintendont/arm/PatchScan.c) skip by a table of the first words that `Patch.c`, `PatchTimers.c` and `PatchWidescreen.c` compare with. **Add to `First[]` when one of them looks for a new first word**, or that patch is never found. `MPattern`, which counts what a function consists of, is assembly too, and a table of known functions replaces most of the list searches. A second look in assembly drops what only resembles a first word. `li rX,0` and `li rX,8`, which are in nearly every function, have rules of their own there, tied to `CheckFor()` in `PatchTimers.c` and to the card patches. A function is counted only if one of its length is looked for.
- [GameScan.S](../nintendont/booter/GameScan.S) holds the searches for Wii games. It asks the cache for the next lines early, never for any behind the section.

Instructions for a 5.3 MB program (Afterglow's own `games.dol`), run from the built programs in Unicorn:

| Search | Before | After |
|---|---:|---:|
| Melee's kernel | 404.5 million | 24.5 million |
| Kernel for other GameCube games | 391.5 million | 23.3 million |
| Wii game, usual settings | 278.0 million | 49.7 million |

For 512 KB of it, with one setting each for Wii games: a forced video mode 215.6 to 6.0 million, the deflicker filter 166.1 to 9.3 million, cheats 31.4 to 2.1 million. At one instruction and two more cycles for each jump, the ARM part is about 2.5 s before and 0.14 s after. That is an estimate. None of this has been timed on a Wii, and reading the game from the drive takes as long as before.

`tests/cores/game_scan.py` checks the assembly against plain models. The complete old and new programs were also compared with more than 2,600 generated game programs, in which nearly all patterns that the C code knows were planted at random places. The second look was compared with the original C once more: some 1,500 generated programs, every known function on its own, and two programs for each of the 100 or so game IDs that have rules of their own in the source. Memory and results were the same each time. Reference builds leave both patches out.

Before it reads a game's first byte, the kernel follows the game's clusters through the drive's table, which used to take one request for each 512 bytes of it. [FatMap.c](../nintendont/arm/FatMap.c) reads 16 KB at a time, and [FatMapAsm.S](../nintendont/arm/FatMapAsm.S) passes over entries in a row, eight at once. It gives up, and FatFs does it as before, when the drive isn't FAT32, when a read fails, or when the chain is damaged or in more than 2,046 pieces.

| A full disc image, clusters of 32 KB | Before | After |
|---|---:|---:|
| Requests to the drive, image in one piece | 342 | 12 |
| Requests, in more than one piece | 684 | 12 |
| Instructions, in one piece | 4.9 million | 0.11 million |

How long a request takes depends on the drive. At 0.5 to 1 ms each this saves 0.2 to 0.7 s, which is a guess until it is timed on a Wii. The tables were compared with those of FatFs in the built kernels for some 370 generated chains, and `tests/cores/game_scan.py` checks them against a plain model.

GameCube games other than Melee start in a Nintendont of their own, which used to fetch again what the menu had fetched already. [keep.c](../nintendont/loader-parts/keep.c) leaves it in memory now:

- IOS 58's kernel, which is otherwise found and read in the Wii's internal memory. The copy counts only if it has the hash and version that the installed IOS 58 states at that moment.
- The Wii's font, 320 KB from a chip on a serial line. At that line's 32 MHz it takes 80 ms at the least.

[keep_copy.S](../nintendont/ppc/keep_copy.S) copies them and adds them up in two sums. If anything differs they are read as before, so a start without the menu works too. The menu gains as well when it starts again without the power having been off. Two searches and a clearing of 16 MB in that Nintendont are assembly now:

| Work, in PowerPC instructions | Before | After |
|---|---:|---:|
| Search for five places in IOS 58, per MB | 7.4 million | 0.9 million |
| Search for file access, per 64 KB | 0.46 million | 0.12 million |
| Clearing the 16 MB for the GameCube's sound memory | 7.3 million | 2.1 million |
| Font and background picture of its own menu, for a game that starts by itself | 56.5 million | 0 |

The font and the picture are for that Nintendont's menu and its error messages. They are unpacked when something is drawn for the first time, which in an ordinary start is never. It then also skips drawing two black frames over frame buffers that are still black, which is 33 ms at 60 Hz. A game on the SD card no longer waits for the USB drive either, which took up to 10 seconds if none was connected. What the menu read of the game is checked with the cache asked for its next lines early; the sum is the same.

Clearing no longer makes the cache read the 16 MB first. Melee's start has that too. How long the Wii needs to read IOS 58 isn't known here, so neither is the whole gain. `tests/cores/keep.py` damages the copies in every part and expects it to be noticed. The old and new searches gave the same patched system in the built programs, with the patterns and pieces of them planted at random places. The patches are left out of reference builds.

## Startup

The start menu used to read its 17 pictures from PNG files before it could show anything. `nintendont/pack-pictures.py` now packs them during the build, already in the graphics chip's own 4x4 tiles, and `unpack.S` unpacks them there. `boot.dol` grows by about 190 KB, which has to be read from the card first.

Before the drives can be used, two searches go over the Wii's system software: 6 MB for the place that checks file access, and IOS 58 for five places to patch. [ios_scan.S](../nintendont/ppc/ios_scan.S) passes over what begins like none of them. It takes the words it looks for from the patterns in `main.c` and `Patches.c`, so there is no second list to keep up to date. The C code still compares and patches.

| Work | Before | After |
|---|---:|---:|
| Reading the pictures, in Dolphin | 188.6 ms | 8.2 ms |
| Search for file access, 64 KB without a match | 459,337 instructions | 124,934 |
| Search in IOS 58, 64 KB without a match | 951,559 instructions | 184,389 |

The pictures are the same in every pixel. Dolphin can't run the searches, and it counts no time for waiting for memory. Times on a Wii are not known. `tests/cores/startup.py` covers all three routines. Reference builds keep the PNGs and the C searches.

The startup screens hide loading and nothing else. The opening animation keeps its sun on screen until the favorite and the games list are loaded, for 3 seconds at most, because looking for a USB drive that isn't there takes longer. A button still skips it. In Dolphin a start that is loaded in time takes as long as before, and one without a USB drive shows the home screen 2.3 seconds later. The power-on screen loads nothing while it waits, so the menu cuts `autostart` in `/bootmii/games.cfg` from 2 to 9 seconds to 1, once. `/wiiflow/power_on_wait.txt` holds the former value, and a value set afterwards stays. `tests/cores/power_on_wait.py` covers this.

## Menu music

`nintendont/ppc/band.S` plays the menu's music with paired singles, two samples or both channels at a time. One picture's worth of music takes an estimated 170, 329 and 365 thousand cycles for three scenes, against 583, 1,184 and 1,340 thousand before. The samples differ from the same calculation in C by 1 at most. Against the old integer version they differ by up to 48 of 32,768, because that one rounded down. `tests/cores/band.py` covers this.

Unicorn knows no paired singles. `tests/ppc/gekko.py` is a model of the Wii's processor that runs them and estimates cycles. It also turns these instructions into words for Zig's assembler, which doesn't know them either.

## Game Boy Advance

`cores/gba/arm.S` runs ARM code in the work RAM and the BIOS, where games keep their sound mixers. The registers, flags and the time stay in registers until the next event. Code there doesn't use the cartridge's prefetch queue, so each fetch has a fixed time. What it leaves to the C++ handlers is found out before anything has changed: status registers, devices, writes to the program counter and pages with translated Thumb code. ARM code in the cartridge still runs the old way. `tests/cores/gba_arm_run.py` runs random programs with and without it and compares registers, flags, time and memory after each event.

Translated Thumb code (`JITCompiler.cpp`) can read from the cartridge now. The table of memory pages had no entry for the region at 0x08000000, so that reads of the clock in some cartridges were noticed. Translated code stopped at every read through a register there and the plain handlers took over. Now only halfword reads near 0x080000C4 look for the clock. A test program of ours that looks up maps and tables in the cartridge needs 7.2 instead of 10.2 ms per picture in Dolphin. Random programs (`tools/gba-random`) also showed four older mistakes in translated code, which are fixed: shifts by a register with amounts above 63, the carry after large ASR and ROR, the N and Z flags after a shift by 0, and halfwords at odd addresses. 2,000 random functions now give the same registers, flags and memory as the plain handlers.

The engine needs the CRC-32 of the whole game and looks for the names of the libraries for saving in it, which decides how the game saves. It did that after the file had been read. Now a thread of the menu does both (`ppc/rom_look.S`, 5 instructions for a byte) while the main thread waits for the drive. In Dolphin the work after reading a 32 MB game went from 327 to 8 ms. `tests/cores/rom_look.py` compares the assembly with zlib.

Games that the menu plays itself are also read ahead: in the games list the one that has been selected for a quarter of a second, and on the home screen the favorite (`Play_Ahead()` in `play.c`). They go where they are played later, 128 KB at a time, after the covers and everything else the menu has to do, and A only reads what is still missing. If the favorite is a GameCube or Wii game, its program and data stay in memory and only the first 6 MB of the other game are read ahead. Of an N64 game it is the 1,088 KB that it starts with. In Dolphin a 32 MB game that was selected for a second is loaded about 30 ms after A. `tests/cores/rom_load.py` checks that each byte comes from its place in the file, however much came before.

The menu's FatFs (`fatfs/ff.c`, only in the PowerPC build) asked the drive for one cluster after the other, so for 32 KB at most on most cards and 16 KB on a 32 GB drive. `f_read()` now goes on while the next cluster lies right behind, up to 64 KB, which libfat also reads at once. In a test on a PC with files in pieces, FAT16 and FAT32, and random reads, writes and jumps, the data was the same as before, with 40% fewer requests for 32 KB clusters and 65% fewer for 16 KB. How much time that saves depends on the drive and has not been measured on a Wii.

`cores/gba/tiles.S` mixes lines with blending, fades and windows. A background has one priority for the whole line, so the layers are sorted once and the first opaque pixel is the front one. The pixel behind it is only looked for when it is needed. `tests/cores/gba_mix.py` compares random lines with a plain C version.

In Dolphin a test program with four layers, 128 sprites and its own mixer took 12.7 ms per picture instead of all of the 16.7 ms there are. Not measured on a Wii.

## Covers

The games page reads each cover with one read of 34 KB. Before, each took about three reads and 92 KB, because every piece went through cache pages of 32 KB that pushed out the folder and the FAT. In Dolphin 100 covers took 66 ms instead of 124 ms, without the time of a real SD card. A cover in several pieces on the drive is read as before. Reads of 32 KB and more no longer go through the cache pages in general.

## What ships

Run `python tools/assembly/inventory.py 00a41c2 --list-asm` from the repository root to reproduce this update 36 baseline. Omit the revision for the latest commit. The script reads Git objects without changing the checkout. It requires Python 3 and Git.

| Source in this repository | Physical lines | Runtime role |
| --- | ---: | --- |
| `nintendont/cores/nes` | 68,761 | FCEUX via FCE Ultra GX |
| `nintendont/cores/snes` | 4,492 | Afterglow SNES engine, built through `snes.c` |
| `nintendont/cores/gba` | 42,893 | VBA-M via VBA GX, including GB and GBC |
| `nintendont/cores/n64` | 68,497 | Wii64 CPU, glN64 GX graphics and RSP audio |
| `nintendont/cores/include` | 88 | Shared menu and engine interface |
| `nintendont/start-menu.patch` | 54,401 added | Menu, controller, graphics, sound, storage, network and launcher changes |
| `menu/afterglow-menu.patch`, `nintendont/game-transition.patch`, `nintendont/launch-video.patch` | 7,822 added | Games list, Wii launch and HOME menu changes |

Counts cover C, C++, includes and standalone assembler. They include blanks, comments, tables and unused source. Patch counts include subsequent edits to earlier additions and omit unchanged upstream lines. Inline assembly counts under its containing language. Standalone assembler also includes data directives. These numbers describe source scope, not runtime cost or a percentage translated.

The [build script](../nintendont/build-menu.sh) fetches Slippi Nintendont at `bea169e` and WiiFlow Lite at `69c0d4d`. A standalone checkout lacks the unmodified portions of those trees, WiiFlow's prebuilt archives, the devkitPro toolchains and libogc. Reproducing the release also needs the pinned assets and the [workflow container](../.github/workflows/menu.yml). The build copies the launch animation header from the patched menu into WiiFlow. Change it at the source.

## Boundaries to preserve

- The menu and four engines target 32-bit big-endian PowerPC. The Nintendont kernel also built upstream targets big-endian ARM926EJ-S. Its ARM code requires a separate assembler and ABI. Wii and GameCube titles run through loaders, outside the four emulator cores.
- The update ships `boot.dol`, `games.dol`, `bins/ext_booter.bin`, four `.core` files and Nintendont's `boot.dol` for GameCube games other than Melee. The menu and engines link together. Only one engine occupies the overlay at a time. Keep [core.h](../nintendont/cores/include/core.h), constructor handling, small data addressing and the [linker limits](../nintendont/cores/cores.py) intact. The overlay starts at `0x81280000` or `0x80900000` for N64 and ends by `0x817F0000`.
- The GBA engine already contains a PowerPC JIT and [hand-written trampoline](../nintendont/cores/gba/vba/gba/JITTrampoline.S). N64 already generates PowerPC instructions in [its recompiler](../nintendont/cores/n64/r4300/ppc/). Preserve their private register contracts and test the interpreter independently. The standalone assembly listing cannot count generated instructions.
- Power-on, tiles, standalone pages and the separate sound player have their own build paths. Track each separately. PC tools, tests and asset generators run on the host. Preserve [engine attribution](../nintendont/cores/LICENSES.md) when translating.

## Order of work

1. **Establish a baseline.** Build the original and candidate with the same toolchain and card contents. Record binary sizes, memory headroom, cold and warm launch times, frame times and audio underruns. Time storage, decompression, CPU work, graphics and display waits separately.
2. **Translate bounded loops.** Start with framebuffer conversion, fades and sample mixing behind the existing C interfaces. Keep a selectable reference path. Compare output bytes, guard regions, alignment, short tails, saturation and callee-saved registers. Inspect the compiled PowerPC instructions before adding hand-written code.
3. **Move one engine at a time.** Start with SNES rendering and NES palette conversion. Then profile GBA and N64 around existing JIT and graphics paths. Compare deterministic input replays, CPU state, framebuffer and audio output, saves and resets against the reference on homebrew tests. Check switch, pause and resume with all four overlays.
4. **Extend to the rest of the menu and loaders.** Migrate remaining routines per target and maintain an inventory of translated symbols and external calls. Preserve existing library boundaries for OS services, networking and signature verification. Test boot, navigation, game selection, HOME, return, update and recovery before changing defaults.
5. **Validate on a Wii.** Use Dolphin for functional checks. Compare repeated runs on the same console, video mode and storage device. Report sample count, median and 95th percentile for both builds. Record changes in cache pressure and binary size. Keep the reference implementation available when the assembly version regresses or lacks hardware evidence.

## Tracking migration coverage

Run `python tools/assembly/inventory.py --progress` to compare HEAD with Update 36. Supply a revision before the flag to compare another snapshot. The coverage estimate counts original C, C++ and header lines now inside recognized portable fallback branches. It includes patch additions and filters out directives, braces, simple comments and numeric tables. A line counts once even if the assembly replacement is much longer.

At 8bd4d26 the estimate reached 8,441 of 143,125 lines (5.90%), up from 3,290 (2.30%) at 8fc2b58. The script lists edited or deleted lines separately because their replacements can involve unrelated changes. Guarded blocks can include shared logic or declarations. Unguarded rewrites and changes in external dependencies can escape detection. This is a source coverage estimate. It cannot measure remaining engineering time, hardware validation or performance. Standalone assembly share is listed separately and excludes headers and inline assembly from the assembly count.
