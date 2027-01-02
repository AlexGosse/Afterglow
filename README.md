# Afterglow

A home menu for a Wii that can already run homebrew. It puts Wii, GameCube, NES, SNES, N64 and GBA games, the disc drive, Wi-Fi and homebrew behind one screen, works with GameCube controllers and Wii Remotes, and starts Melee quickly. NES, SNES, N64 and Game Boy games run inside the menu itself.

![Home screen](screenshots/home.png)

**Update 52** keeps the background and the dots moving behind a Wii game's cover until the game has the screen, as with the other types. The picture stands still for about half a second in between. It was tried in an emulator with a stand-in game. It still needs physical Wii testing.

**Update 51** makes the start shorter: one opening from power-on to the menu, which no longer waits for the favorite, and no second loading screen before it. It changes the picture and the waiting time in an installed Afterglow power-on screen, see the [startup guide](power-on/README.md). It also fixes Restart in the HOME menu of Wii games. It still needs physical Wii testing.

**Update 50** signs in to Slippi Online from a PC in the same network, without touching the SD card.

**Update 49** adds Slippi Online to the games list: Melee against other people, without a separate app. It has not been on a real Wii yet. See [Slippi Online](docs/slippi-online.md) for what it needs.

**Update 48** finds games in any folder of the SD card and the USB drive, adds them to the list and starts them from where they are. It also brings a large cleanup of unused code, which changes nothing on screen. It was tried in an emulator, with the USB drive only simulated. It still needs physical Wii testing.

## Using Update 52

- The main screen highlights **Games** on startup. The Wi-Fi icon blinks while connecting. Game loading screens show a rotating tip without waiting for it to be read.
- Press **HOME** on the main screen (or X on a GameCube controller) to open **Controllers**. Select a remote and press A to turn it off. To assign players for the built-in emulators, select **Change player order**, press A on each controller in order, then press A again on a joined controller to finish. Four players finish automatically. B cancels.
- In Wii titles with Afterglow's HOME overlay, aim at a quadrant to highlight its tile and press A to select. Use the D-pad if the game does not supply pointer data. **Remote order** changes the assignment for that game. Original game menus and physical ports are unchanged.
- The built-in emulator pause menus use the existing Afterglow sounds. The small Wii overlay pauses game audio and stays silent.

- To resize an emulator picture, pause and select **Size**. Left and right change it by 2% from 50% through 100%. A restores 100%. Use **Shape** to choose original proportions or fill the screen. Size is saved separately for NES, SNES, N64, Game Boy, Game Boy Color and Game Boy Advance. Each starts with your previous size. Shape and smoothing remain shared.
- Afterglow disconnects Wii Remotes on entry to GameCube and emulator games. Press a button to reconnect for a built-in emulator. The launcher checks for a physical console button signal before honoring a system power event. Wii titles and separate programs handle their own input.
- **Settings → Startup → Open Afterglow** controls the SD-card startup program on supported BootMii installations. Press A to review, then A to confirm or B to cancel. Installing an update never switches this. See the [startup guide](power-on/README.md) before switching.
- Games can be in any folder of the SD card or USB drive (FAT32, or exFAT for everything but Wii games). Afterglow looks through both in the background and adds what it finds. **Settings → Games → Look for games again** starts that by hand. See [Finding games](docs/finding-games.md).

- **Slippi Online** is in the games list right after Melee. It needs a wired USB LAN adapter and your own Slippi account. Its settings (X on it, or 1 on a Wii Remote) are its own: Melee without Slippi Online plays as before. See [Slippi Online](docs/slippi-online.md).

## Updates

**Update 29 changes the release signing key.** Wiis on update 28 need a [one-time transfer from a PC](local-testing/README.md#one-time-update-from-28-to-29). Earlier versions can use Settings → Updates → Get an update from GitHub to reach 28 first. The original signed update list remains available for those consoles.

From update 29 onward, use Settings → Updates → Get an update from GitHub. The Wii checks the signature and each file from the [updates branch](../../tree/updates). After installing 29, use Settings → Games → Look for covers again to retry previously missed box art.

Box art isn't part of this repository or of an update. While Games is open and Wi-Fi is set up, the Wii loads the covers that are missing on its card: for Wii and GameCube games from [GameTDB](https://www.gametdb.com), for older games from [libretro-thumbnails](https://github.com/libretro-thumbnails). Settings, Games turns that off. The branch `updates` holds lists of the pictures' names in `covers/`, so that the Wii finds the right one.

There is no installer for a Wii without Afterglow yet. An update holds only the programs, not everything a new card needs.

## What is here

| Folder | What it is | Based on |
|---|---|---|
| `nintendont/` | The menu itself: home screen, games list, Settings, Wi-Fi and Updates pages, and the emulators' engines in `cores/`. Also faster starts for Melee and other GameCube games. As patches | [Slippi Nintendont](https://github.com/project-slippi/Nintendont) v1.13.3 and [Nintendont](https://github.com/FIX94/Nintendont) |
| `nintendont/slippi-online/` | Slippi Online, as a patch | [SlippWii](https://github.com/2gifts/SlippWii) 1.9.1 |
| `menu/` | The program behind the list: game options, settings, discs and Wii games, as a patch | [WiiFlow Lite](https://github.com/Fledge68/WiiFlow_Lite) `69c0d4d` |
| `mii-tile/` | Opens the Mii Channel that is already on the Wii, from the games list | libogc |
| `power-on/` | The first screen after power-on, in place of BootMii's | gumboot, ppcskel and mini |
| `pages/` | Wi-Fi, undoing updates and AI as separate spare programs | libogc, WiiFlow |
| `ai-helper/` | The PC side of Afterglow AI: wish for a change on the Wii, and Claude Code or Codex makes it | |
| `sound/` | Original music and sound effects, and their player | [MuseScore_General](sound/instruments-license.txt) instruments |
| `wii-menu-gamecube/` | Starts the original Wii Menu with GameCube controller support, changing it only in memory | [gc-wiimenu-cursor](https://github.com/Zeldocto/gc-wiimenu-cursor), Priiloader |
| `slippi-tile/` | Starts Melee in the separate SlippWii with one press. Not needed since update 49 | [SlippWii](https://github.com/2gifts/SlippWii) |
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

No games, box art, files of Project Slippi, Nintendo software, keys, logins or passwords. You need your own copies of your games. The game cover in the pictures here is a plain drawn placeholder.

This is a fan project. It is not affiliated with or endorsed by Nintendo, Project Slippi or the projects it builds on. Names of games and consoles belong to their owners.

## License

See [LICENSES.md](LICENSES.md). In short: the GNU GPL, with a few parts under other open licenses.

Made with help from [Claude Code](https://claude.ai/code).
