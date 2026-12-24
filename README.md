# Afterglow

A home menu for a Wii that can already run homebrew. It puts Wii, GameCube, NES, SNES, N64 and GBA games, the disc drive, Wi-Fi and homebrew behind one screen, works with GameCube controllers and Wii Remotes, and starts Melee quickly.

![Home screen](screenshots/home.png)

**In development.** This is source code for one specific setup, not an installer, and there are no ready-made downloads. Parts of it have run on only one Wii, and some parts have not run on a Wii yet.

## What is here

| Folder | What it is | Based on |
|---|---|---|
| `menu/` | The home screen, game shelf, favorite and Wi-Fi signal, as a patch | [WiiFlow Lite](https://github.com/Fledge68/WiiFlow_Lite) `69c0d4d` |
| `nintendont/` | The fast start menu, and faster starts for Melee and other GameCube games, as patches | [Slippi Nintendont](https://github.com/project-slippi/Nintendont) v1.13.3 and [Nintendont](https://github.com/FIX94/Nintendont) |
| `power-on/` | The first screen after power-on, in place of BootMii's | gumboot, ppcskel and mini |
| `wii-menu-gamecube/` | Starts the original Wii Menu with GameCube controller support, changing it only in memory | [gc-wiimenu-cursor](https://github.com/Zeldocto/gc-wiimenu-cursor), Priiloader |
| `wifi-page/` | Wi-Fi status, connection test, file sharing and online play setting | libogc, WiiFlow |
| `file-receiver/` | Receives files from a PC onto the SD card, each one checked | libogc |
| `slippi-tile/` | Starts Melee in SlippWii with one press | [SlippWii](https://github.com/2gifts/SlippWii) |
| `art/` | Scripts that draw the pictures and a matching WiiFlow theme | |

`menu/` and `nintendont/` have their own notes on applying the patches.

## Building

- **Power-on screen:** `make` in `power-on/`. Needs `gcc-powerpc-linux-gnu`, Python, Pillow and NumPy.
- **Everything else for the Wii:** [devkitPPC](https://devkitpro.org) with libogc and libfat. `wii-menu-gamecube/build.sh` and `slippi-tile/Makefile` build those two. `wifi-page/` and `file-receiver/` have no build script here yet.
- **Pictures:** `art/make.sh`. The results are already in `menu/images/`.

## Before you try it

- Make a BootMii backup first. Replacing `/bootmii/ppcboot.elf` changes what the Wii shows at power-on, so keep the original file.
- File sharing on the Wi-Fi page and the file receiver send their password without encryption. Use them only on a home network you trust.

## Not included

No games, box art, Nintendo software, keys, logins or passwords. You need your own copies of your games. `nintendont/start-menu-images/cover_melee.png` is a plain drawn placeholder.

This is a fan project. It is not affiliated with or endorsed by Nintendo, Project Slippi or the projects it builds on. Names of games and consoles belong to their owners.

## License

See [LICENSES.md](LICENSES.md). In short: the GNU GPL, with a few parts under other open licenses.

Made with help from [Claude Code](https://claude.ai/code).
