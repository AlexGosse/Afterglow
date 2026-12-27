# Nintendont changes

Each patch is separate. Apply one per clean copy, with `git apply`.

| Patch | Applies to | What it does |
|---|---|---|
| `start-menu.patch` | Slippi Nintendont v1.13.3, `bea169ecd170f9b49b73c49e831189afd0dc8c9b` | The Afterglow menu: home screen, games list, Settings, Wi-Fi and Updates pages, the emulators' pause menu, music, screen saver. It reads the favorite game into memory while it is on screen |
| `melee-fast-start.patch` | the same | Faster start up to character select, for Melee NTSC 1.02. The normal read speed limit applies after that. A tap of the console's power button goes back to the menu. The PDF + 1/2F lag code no longer forces 480p |
| `melee-settings.patch` | the same | Opens the settings screen and keeps auto boot on for Melee |
| `gamecube-fast-start.patch` | Nintendont, `7a183459939653cb7bcf59ab137c2758a9f9fae0` | Faster starts for other GameCube games, and the same power button |

The start menu also needs these files in `loader/data/`:

- everything in `start-menu-data/`. `cover_melee.png` is a drawn placeholder. `booter.bin` is built from `loader/booter/` in the patch. The one of update 22 was still built from update 21's `booter.c`, which is in this repository's commit `dbb80fb`.
- `menu_stub.bin`, which is `data/wfstub.bin` from WiiFlow Lite
- `pointer1.png` to `pointer4.png`, which are `data/images/player1_point.png` to `player4_point.png` from WiiFlow Lite

The emulators' engines are in `cores/`. Copy that folder into the clone too, so that it lies beside `loader/`, and build it before the rest:

    make -C cores -j4

Commit everything and add the tag `v1.13.3-afterglow27` before `make`: the build reads its version from git. Use `git add -Af`, because some of the `.bin` files are ignored otherwise. `make` gives `loader/loader.dol` and one file for each engine in `loader/cores-out/`. An engine works only with the `loader.dol` of the same build.

On the card, `loader.dol` is `/apps/wiiflow/boot.dol`, and the engines go in `/apps/wiiflow/cores/`. It was built with devkitPPC r47.1, devkitARM r66 and libogc 2.13.0.

The music is read from `sd:/wiiflow/sounds/music.agband`, see `sound/`.

## Updates from GitHub

The Updates page reads a signed list, `afterglow.txt`, in the newest release of this repository. It loads only the files that differ and checks each one before anything is replaced. `make-release.py` makes that list. The public key is in `loader/pages/up_github_key.h` of the patch. If you publish your own version, put your own key there and your own address in `up_github.c`.
