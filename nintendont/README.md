# Nintendont changes

Each patch is separate. Apply one per clean copy, with `git apply`.

| Patch | Applies to | What it does |
|---|---|---|
| `start-menu.patch` | Slippi Nintendont v1.13.3, `bea169ecd170f9b49b73c49e831189afd0dc8c9b` | The Afterglow menu: home screen, games list, Wi-Fi and Updates pages, music, screen saver. It reads the favorite game into memory while it is on screen |
| `melee-fast-start.patch` | the same | Faster start up to character select, for Melee NTSC 1.02. The normal read speed limit applies after that. A tap of the console's power button goes back to the menu |
| `melee-settings.patch` | the same | Opens the settings screen and keeps auto boot on for Melee |
| `gamecube-fast-start.patch` | Nintendont, `7a183459939653cb7bcf59ab137c2758a9f9fae0` | Faster starts for other GameCube games, and the same power button |

The start menu also needs these files in `loader/data/`:

- everything in `start-menu-data/`. `cover_melee.png` is a drawn placeholder. `booter.bin` is built from `loader/booter/` in the patch.
- `menu_stub.bin`, which is `data/wfstub.bin` from WiiFlow Lite
- `pointer1.png` to `pointer4.png`, which are `data/images/player1_point.png` to `player4_point.png` from WiiFlow Lite

Commit everything and add the tag `v1.13.3-afterglow26` before `make`: the build reads its version from git. Use `git add -Af`, because some of the `.bin` files are ignored otherwise. It was built with devkitPPC r47.1, devkitARM r66 and libogc 2.13.0.

The music is read from `sd:/wiiflow/sounds/music.agband`, see `sound/`.
