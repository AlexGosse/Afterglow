# Afterglow

A home menu for a Wii that can already run homebrew. It puts Wii, GameCube, NES, SNES, N64 and GBA games, the disc drive, Wi-Fi and homebrew behind one screen, works with GameCube controllers and Wii Remotes, and starts Melee quickly. NES, SNES, N64 and Game Boy games run inside the menu itself.

![Home screen](screenshots/home.png)

**In development.** The source is at update 29. This update has not been tested on a real Wii. Melee can't be tested in the emulator at all, and update 26 changed the program that starts it, so Melee's start and the new L-cancel flash are untested. "Remote order" (HOME menu of Wii games) is untested on a real Wii too: the one in update 22, made in a different way, could freeze the console, so don't use update 22.

## Updates

**Update 29 changes the release signing key.** Wiis on update 28 need a [one-time transfer from a PC](local-testing/README.md#one-time-update-from-28-to-29). Earlier versions can use Settings → Updates → Get an update from GitHub to reach 28 first. The original signed update list remains available for those consoles.

From update 29 onward, use Settings → Updates → Get an update from GitHub. The Wii checks the signature and each file from the [updates branch](../../tree/updates). After installing 29, use Settings → Covers → Look again now to retry previously missed box art.

Box art isn't part of this repository or of an update. While Games is open and Wi-Fi is set up, the Wii loads the covers that are missing on its card: for Wii and GameCube games from [GameTDB](https://www.gametdb.com), for older games from [libretro-thumbnails](https://github.com/libretro-thumbnails). Settings, Covers turns that off. The branch `updates` holds lists of the pictures' names in `covers/`, so that the Wii finds the right one.

There is no installer for a Wii without Afterglow yet. An update holds only the programs, not everything a new card needs.

## What is here

| Folder | What it is | Based on |
|---|---|---|
| `nintendont/` | The menu itself: home screen, games list, Settings, Wi-Fi and Updates pages, and the emulators' engines in `cores/`. Also faster starts for Melee and other GameCube games. As patches | [Slippi Nintendont](https://github.com/project-slippi/Nintendont) v1.13.3 and [Nintendont](https://github.com/FIX94/Nintendont) |
| `menu/` | The program behind the list: game options, settings, discs and Wii games, as a patch | [WiiFlow Lite](https://github.com/Fledge68/WiiFlow_Lite) `69c0d4d` |
| `mii-tile/` | Opens the Mii Channel that is already on the Wii, from the games list | libogc |
| `power-on/` | The first screen after power-on, in place of BootMii's | gumboot, ppcskel and mini |
| `pages/` | Wi-Fi, undoing updates and AI as separate spare programs | libogc, WiiFlow |
| `ai-helper/` | The PC side of Afterglow AI: wish for a change on the Wii, and Claude Code or Codex makes it | |
| `sound/` | Original music and sound effects, and their player | [MuseScore_General](sound/instruments-license.txt) instruments |
| `wii-menu-gamecube/` | Starts the original Wii Menu with GameCube controller support, changing it only in memory | [gc-wiimenu-cursor](https://github.com/Zeldocto/gc-wiimenu-cursor), Priiloader |
| `slippi-tile/` | Starts Melee in SlippWii with one press | [SlippWii](https://github.com/2gifts/SlippWii) |
| `art/` | Scripts that draw the pictures and a matching WiiFlow theme | |

Most folders have their own notes.

![Updates page](screenshots/updates-page.png)

## Building

- **Power-on screen:** `make` in `power-on/`. Needs `gcc-powerpc-linux-gnu`, Python, Pillow and NumPy.
- **Everything else for the Wii:** [devkitPPC](https://devkitpro.org) with libogc and libfat. See the notes in `nintendont/`, `menu/`, `pages/`, `mii-tile/` and `wii-menu-gamecube/`, and `slippi-tile/Makefile`.
- **Pictures:** `art/make.sh`. The results are already in `menu/images/` and `nintendont/start-menu-data/`.

## Before you try it

- Make a BootMii backup first. Replacing `/bootmii/ppcboot.elf` changes what the Wii shows at power-on, so keep the original file.
- Updates from GitHub are protected by a signature. File sharing, and updates from a PC, send their password or code without encryption. Use them only on a home network you trust.

## Not included

No games, box art, Nintendo software, keys, logins or passwords. You need your own copies of your games. The game cover in the pictures here is a plain drawn placeholder.

This is a fan project. It is not affiliated with or endorsed by Nintendo, Project Slippi or the projects it builds on. Names of games and consoles belong to their owners.

## License

See [LICENSES.md](LICENSES.md). In short: the GNU GPL, with a few parts under other open licenses.

Made with help from [Claude Code](https://claude.ai/code).
