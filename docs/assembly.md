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
| Integer | 2,275,215 | 1,452,614 |
| Loads and stores | 12,684,164 | 6,312,049 |
| Floating point | 2,340,372 | 1,381,709 |
| COP0 | 1,111,857 | 719,838 |
| Branches | 9,092,138 | 4,735,870 |
| Mixed | 9,966,322 | 5,140,390 |

These instructions run when a game reaches code for the first time or again after it was dropped. They do not run on every frame, so they affect hitches and not the steady frame rate.

Seven corrections apply to both versions:

- A run of accesses ends at the end of the function instead of reading past it.
- Runs at negative offsets are merged, and a run no longer continues from `0x7ffc` to `0x8000`.
- `SC` writes 0 to its register when the link was lost.
- `DDIV` stores the corrected sign of the remainder.
- The upper half of a register whose lower half was only read comes from memory. It was made up from the sign before, which is wrong for a 64-bit value.
- When a game's thread uses the floating-point unit for the first time, it goes on at the right instruction. After a run of loads or stores that are converted as one, all but the last were lost.
- A branch that is not taken steps over its delay slot if that is converted a second time for other branches. The distance was taken from the first time, and it was wrong whenever the second one came out longer or shorter.

The dispatcher keeps up to 4,096 recent entry points with their code address, also from one picture to the next. A function return that cannot be linked then skips the page's function tree. Freeing or compiling any function drops all entries. In `tests/cores/n64_dispatch.py`, 1,500 returns into 24 functions take 410,600 instructions instead of 534,522, including the modeled guest code. When six pages compete for the same entries it is 411,619 instead of 468,767. A return without an interrupt, a pending link or a changed page runs the recent entry directly. The entries use 64 KiB of memory.

`n64.core` shrinks from 499,232 to 479,392 bytes. None of this has been measured on a Wii.

### Translated game code

A few things that translated code does all the time are shorter now. Both converters write the same new code, and both builds use the two assembly files that go with it.

- After a store to RAM, one byte per 4 KiB page (`code_pages`) says whether compiled code may be near. Only then does `ag_store_watch` in `store_watch.S` look for a function that was written over. It keeps all registers, so loads and stores no longer empty the register cache.
- `r17` holds `Count - next_interrupt - ((pc & 0xfff) >> 2) * count_per_op`. Straight code does not change that, and a jump adds a constant. A taken branch inside a function needs 4 instructions for time and interrupts instead of 17, and no memory access. `Count` and `last_pc` in memory are old while translated code runs. Every call from translated code to C that may look at them **has to go through `guest_clock.S`**, which brings them up to date first and works out `r17` again afterwards.
- A jump to another function takes 5 instructions once it is linked, where it took 12 before. What the dispatcher needs until then comes after the link and is no longer run. `r15` is the time stamp that a linked jump leaves in the function it goes to. It is as old as the last pass through the dispatcher, which is exact enough to choose what to drop from the code cache.
- `JR` and `JALR` go to `ag_return` in `dispatch.S`. It takes the table of recent entries and jumps there without returning to the dispatcher first. It looks at nothing else, so **anything that makes an entry unusable has to call `ag_forget_entries()`**.
- The address for `JR` and `JALR` stays in its register while the delay slot runs. Only if the slot may write that register is it saved in memory first.
- The check whether the floating-point unit is on is one branch on `cr7`, which `guest_clock.S` and the dispatcher set from Status. C code does not keep `cr7`, so a direct call to C has to be followed by setting it again. Dolphin does not copy the summary overflow bit in compares, so no scheme may rely on that bit.
- `arithmetic.S` takes the root of a single from the Wii's estimate in 30 instructions and keeps the guest's registers, where the C library's function goes bit by bit and made the converter store and reload everything. `tests/cores/n64_arithmetic.py` checks that the results are exact, also with an estimate as bad as the processor may give. Roots of doubles still use the library. `ag_divide` is the library's 64-bit division with the N64's answer for division by zero. `DIV` and `DIVU` check for zero behind the division.
- A loop that reads the current line of the picture (`VI_CURRENT`) goes on when the next line starts (`update_vi_current()`, `tests/cores/n64_vi_wait.py`).
- PeterLemon's free processor tests (`CPUTest` in github.com/PeterLemon/N64) show PASS and FAIL for each instruction. In Dolphin all its arithmetic, shift, load, store and floating-point tests pass, as far as they fit on the screen. Tests of exact timing, of `LL` and of several exception details (a few register values, misaligned addresses, traps) show FAIL, the same ones as in Update 45.
- `guest_clock.S` handles two kinds of calls without C. Nearly every game switches interrupts off and on around its system calls by writing Status; only an interrupt that is due or waiting, or a change of FR, needs `dyna_cop0_status`. Single words from the registers in `ag_plain_registers` (interrupt flags and mask, and the states of SP, DP, PI and SI) are read directly. A loop that waits for PI or SI goes on at the next interrupt. Loops that wait for anything else run as they are, because some count how long they have waited. `tests/cores/n64_clock.py` compares both ways.
- A base register that is used more than once gets its host address in `r23`, `r24` or `r25` (`genHostAccess`). Later loads and stores through it are one instruction plus a branch on the first check's result, which stays in `cr2` or `cr3`. `r14` holds the size of RDRAM. Displacements can lead out of RDRAM by up to 32 KiB, so `n64.c` leaves that much room on both sides. A pointer is forgotten whenever a known constant would be: when its register is written, and wherever a branch can come in.
- Registers stay mapped where a conditional branch is not taken. They are written back on the way the branch takes, and in rare code when an interrupt is due. That code is also the entry for going on afterwards: it loads the registers again, so the function need not be translated a second time. Such an entry relies on what was known before the branch. It is marked by bit 0 of its address in `code_addr`, and the dispatcher takes it only if the last exception returned to that very instruction (`ag_resume_pc`).
- The result of a floating-point comparison stays in `cr4`, and a branch that follows within two instructions uses it there (`known_compare` in `Recompile.c`). `NOP` is translated to nothing.
- Registers hold 64 bits, but nearly all games use 32. The upper half of a register in memory is only kept up to date if the register has a bit in `ag_wide_regs` (HI and LO share bit 0), otherwise it counts as the sign of the lower half. A bit is set for good, and everything translated again, when translation meets an instruction that can need more (`ag_wide_wanted`), when `LD` or `LWU` loads more (`genNarrowCheck`, `ag_widen`), or when the interpreter leaves more. `LD` and `SD` that only save and restore registers set none. **C code that reads the upper halves needs `ag_upper_halves` first**; the dispatcher calls it before it returns, and looks at all registers when it starts (`ag_registers_in`).
- Five N64 registers (`sp`, `ra`, `v0`, `a0` and `a1`) live in Wii registers that C functions keep, across all translated functions. `pins.inc` and `ag_pins` in `Register-Cache.c` list them. Their places in memory are out of date while translated code runs. `guest_clock.S` and the dispatcher store them before anything in C may look and load them again after. Only lower halves are held this way, so a register with a bit in `ag_wide_regs` loses its place and is handled like the others.
- What rarely happens (calls to `dyna_mem`, `0xA0000000` addresses, mapped pages, stores near code, a floating-point unit that is off) is collected and put behind the function (`begin_rare` and `place_rare` in `Recompile.c`). Long functions get it in several places, because a conditional branch reaches only 32 KiB.

`tests/cores/n64_run.py` runs 1,500 translated functions next to a model of the N64's processor. Calls to C destroy every register that C may change and move `Count`, and interrupts fall due at random branches. Some jumps out are linked first, others go to an address in any register. A quarter of the functions use mapped pages, whose neighbors can lie elsewhere in RDRAM.

In Dolphin, one picture of Goose 64 takes 49% less work than in Update 45 (sound and graphics below included), and the translated code itself about half. The program with 100 turning cubes, which spends most of its time on graphics, takes 49% less.

### N64 sound

`mixer.S` mixes, resamples and applies envelopes to two samples at a time as paired singles. `psq_l` and `psq_st` convert from and to 16 bits and clip by themselves, with the quantization registers that `n64.c` sets (`GQR7` is signed 16 bits without scaling). Moves and clears go by 16 bytes, loads and saves by doublewords. ADPCM stays in integers because each sample is made from the ones before and has to be exact.

A paired result can round the other way than the C code. In `tests/cores/n64_mixer.py` a sample differs by at most 1 in mixing and resampling, 2 in ramps and 6 in the envelopes of Zelda's sound format, out of 32,768. After whole lists of commands it is at most 4 (`n64_audio_commands.py`). Buffers that overlap partly or lie at odd addresses still take the integer loops, sample by sample.

| One block in the tests | Instructions before | After |
|---|---:|---:|
| Envelope | 10,651 | 1,617 |
| Envelope, Zelda format | 14,872 (C) | 2,337 |
| Resampling | 4,313 | 1,960 |

### Triangles and the texture hash

Each texture is found again by a hash of its data. `glN64_GX/hash.S` takes four instructions for each word and no multiplication, where lookup3 took eight. It goes over all rows of a texture in one call. In a test with pairs of changed pixels, filled rectangles and random bits, different textures got the same value as rarely as 32 random bits would. The values are only compared with each other while a game runs. The C++ version in `CRC.cpp` gives the same values.

Adding a triangle is one function, `ag_add_triangle`. It reads the same state as `OGL_AddTriangle()` and hands over to that function before it writes anything if the state has changed, the projection has to be switched or a framebuffer texture repeats.

`triangle.S` computes both coordinates of a texture at once as paired singles. The checksum of a color palette reads one word per entry pair in TMEM (`ag_hash_palette` in `hash.S`), instead of going through the generic row checksum.

`ag_tmem_block` copies whole texture rows, eight bytes at a time where the order stays.

`lights.S` lights vertices two at a time as paired singles. `ag_light_vertices` is for directional lights, `ag_mirror_vertices` for texture coordinates from the normals, and `ag_point_vertices` for lights with a position, as in both Zelda games. Vertices with such lights now go through the batch path too. In a test program with 2,400 lit vertices in each picture (Dolphin), the work went from 1,838 to 1,655 microseconds with two directional lights and from 5,374 to 2,053 with two standing ones. A normal of length 0 gets the ambient color. The fall of a light by distance no longer rounds the distance down first. `tests/cores/n64_lights.py` compares all three with the formulas.

Changes to textures used to stay marked while the combiner uses none. Each untextured triangle then set up the blending, the depth test and two empty textures again. `OGL_UpdateStates()` now remembers in `textureWaits` that textures are due, and looks at them as soon as a combiner needs one.

Rectangles draw text and score displays, often many in a row. Each used to set up the projection, viewport, culling, scissor and vertex layout for itself and then put the scene's back. Now the setup stays until something else draws (`OGL_rects`, `enterRects()` and `OGL_LeaveRects()` in `OpenGL.cpp`). **Code that changes one of these without `OGL_ClearVtxDesc()` or `OGL_UpdateStates()` has to call `OGL_LeaveRects()` first.** `tests/cores/n64_rects.py` compares the state at each draw in random lists with a run that leaves after every rectangle. A screen clear in the N64's memory now drops the cached lines once instead of writing them back first and dropping them after.

`triangle.S` also decides whether a triangle uses the game's own projection and sends the finished vertices to the graphics chip. The projection test stops at the first vertex that settles it. `OGL_DrawTriangles()` sets the vertex layout only after something else has changed it, so any other code that sets a layout has to call `OGL_ClearVtxDesc()` first. `tests/cores/n64_draw.py` checks that, the hash and the order of everything that reaches the chip.

| Input | C++ instructions | Assembly instructions |
|---|---:|---:|
| 255 vertices with the game's projection, both textures | 35,147 | 5,120 |
| 255 vertices without it, both textures | 38,475 | 8,183 |
| 128 triangles added, both textures | 84,171 | 35,914 |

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
