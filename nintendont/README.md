# Nintendont changes

Each patch is separate. Apply one per clean copy, with `git apply`.

| Patch | Applies to | What it does |
|---|---|---|
| `start-menu.patch` | Slippi Nintendont v1.13.3, `bea169ecd170f9b49b73c49e831189afd0dc8c9b` | The Afterglow menu: home screen, games list, Settings, Wi-Fi and Updates pages, the emulators' pause menu, music, screen saver. It reads the favorite game into memory while it is on screen |
| `melee-fast-start.patch` | the same | Faster start up to character select, for Melee NTSC 1.02. The normal read speed limit applies after that. A tap of the console's power button goes back to the menu. The PDF + 1/2F lag code no longer forces 480p |
| `melee-settings.patch` | the same | Opens the settings screen and keeps auto boot on for Melee |
| `gamecube-fast-start.patch` | Nintendont, `7a183459939653cb7bcf59ab137c2758a9f9fae0` | Faster starts for other GameCube games, and the same power button |
| `slippi-online/slippi-online.patch` | [SlippWii](https://github.com/2gifts/SlippWii) v1.9.1, `5b9f8e34d61bdf01c3ee403c8c884816455c0d02` | Slippi Online as a part of Afterglow, see [its notes](../docs/slippi-online.md). `background.py` and `cover.py` draw its pictures |
| `arm/patch-scan.patch` | `kernel/` of both, after the patches above and with plain line ends in `kernel/Patch.c` | Finds the places to patch in a GameCube game with the ARM assembly in `arm/`. Copy the other files of that folder into `kernel/` and add `PatchScan.o PatchScanAsm.o` to its Makefile |
| `booter/game-scan.patch` | WiiFlow's `resources/wiiflow_game_booter`, after `launch-video.patch` | The same for Wii games, with `booter/GameScan.S` |

[build-menu.sh](build-menu.sh) does all of this for the menu, the Wii game starter, the Nintendont for other GameCube games and Slippi Online.

The start menu also needs these files in `loader/data/`:

- everything in `start-menu-data/`. `booter.bin` is built from `loader/booter/` in the patch.
- `menu_stub.bin`, which is `data/wfstub.bin` from WiiFlow Lite
- `pointer1.png` to `pointer4.png`, which are `data/images/player1_point.png` to `player4_point.png` from WiiFlow Lite

The emulators' engines are in `cores/`. Copy that folder into the clone too, so that it lies beside `loader/`, and build it before the rest:

    make -C cores -j4

Commit everything and add the tag `v1.13.3-afterglow<update number>` before `make`: the build reads its version from git. Use `git add -Af`, because some of the `.bin` files are ignored otherwise. `make` gives `loader/loader.dol` and one file for each engine in `loader/cores-out/`. An engine works only with the `loader.dol` of the same build.

On the card, `loader.dol` is `/apps/wiiflow/boot.dol`, and the engines go in `/apps/wiiflow/cores/`. It was built with devkitPPC r47.1, devkitARM r66 and libogc 2.13.0.

The music is read from `sd:/wiiflow/sounds/music.agband`, see `sound/`.

## Updates from GitHub

When changing the menu, increment the integer `UPDATE_NUMBER` in `start-menu.patch` in the same commit. Keep the patch hunk lengths accurate and test it against the pinned upstream revision. Push the tested changes to `main`. The [menu workflow](../.github/workflows/menu.yml) builds the menu, four matching cores, the games list, the Wii game starter, the Nintendont for GameCube games other than Melee, and Slippi Online. Changes to other applications require their own build steps.

The publish job uses the repository signing secret and verifies the result against the menu's public key. It publishes a new numbered folder and `afterglow-v2.txt` together on `updates`. It refuses reused numbers. Leave the original `afterglow.txt` and the update 28 folder intact for older installations. Check the build and publish jobs before announcing an update. Never commit signing credentials.
