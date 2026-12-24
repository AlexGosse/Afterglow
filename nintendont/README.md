# Nintendont changes

Each patch is separate. Apply one per clean copy, with `git apply`.

| Patch | Applies to | What it does |
|---|---|---|
| `start-menu.patch` | Slippi Nintendont v1.13.3, `bea169ecd170f9b49b73c49e831189afd0dc8c9b` | The Afterglow start menu, which reads the favorite game into memory while it is on screen |
| `melee-fast-start.patch` | the same | Faster start up to character select, for Melee NTSC 1.02. The normal read speed limit applies after that |
| `melee-settings.patch` | the same | Opens the settings screen and keeps auto boot on for Melee |
| `gamecube-fast-start.patch` | Nintendont, `7a183459939653cb7bcf59ab137c2758a9f9fae0` | Faster starts for other GameCube games |

The start menu also needs these files in `loader/data/`:

- everything in `start-menu-images/` (`cover_melee.png` is a placeholder)
- `menu_stub.bin`, which is `data/wfstub.bin` from WiiFlow Lite

Not tested on a Wii yet: starting other programs from the start menu.
