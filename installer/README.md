# The Afterglow installer

A Windows program that puts Afterglow on other people's SD cards. It explains what a Wii needs, prepares drives, installs and takes off Afterglow, and adds games. It never writes to the Wii's internal memory.

| File | What it does |
|---|---|
| `src/window.rs`, `look.rs`, `scene.rs`, `texts.rs` | The window: pages, style, the moving evening, what the pages explain |
| `src/drives.rs`, `windows.rs` | Lists SD cards and USB drives, never the PC's own, and formats them |
| `src/fat32.rs` | The FAT32 formatter, because the one in Windows stops at 32 GB on many PCs |
| `src/reformat.rs` | Copies a drive's files to the PC, formats it and puts them back |
| `src/games.rs` | Tells what a file is, and copies or converts it |
| `src/mods.rs` | Project+ and Project M: unpacks the makers' .zip, tells Afterglow about its codes, keeps saves and the version before |
| `src/slippi.rs` | Finds the Slippi login and hands it to the Wii over the home network, after six digits from the TV. Protocol and reasons are at its top |
| `src/package.rs`, `install.rs` | Gets the newest signed update from the branch `updates`, installs it, takes it off |
| `src/extras.rs` | SysCheck, the d2x cIOS installer, the HackMii Installer and Priiloader, from their makers' sites, with a fixed hash for each file |
| `starter/` | What Priiloader starts: loads `sd:/apps/wiiflow/boot.dol`, or goes to the Wii Menu without a card |
| `card/` | What a new card needs besides an update. `slippi_nincfg.bin` turns on Melee's "Competitive standard"; without it Melee would start with no codes at all |
| `art.py`, `licenses.py` | Make `assets/` and `THIRD-PARTY.txt` |

Only formatting needs an administrator's rights. For that, the program starts a second copy of itself, which looks at the drive again and stops if it isn't the one that was shown.

Build: `make` in `starter/` with devkitPPC, then `cargo build --release`. GitHub does both (`.github/workflows/installer.yml`), formats a real virtual drive on Windows and takes pictures of the window.

Tests: `cargo test`. `cargo test --test online -- --ignored` downloads everything once. `AFTERGLOW_TEST_ISO=disc.iso cargo test --test convert` converts a Wii disc from every format and checks the results with `wit`.

With `tests/signin/host.c` on port 4500, `AFTERGLOW_TEST_TV=its-output.txt` also tries the sign-in against the Wii's own code.

`AFTERGLOW_TRY_DRIVES="sd|NAME|FAT32|32000000000|/folder;usb|..."` shows made-up drives.

`afterglow-installer --make-zip` writes the plain .zip for people without a Windows PC.
