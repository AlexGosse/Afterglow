# Finding games

Games can lie in any folder of the SD card or the USB drive. Nothing is moved or renamed, and they start from where they are.

The usual folders (`/wbfs`, `/games`, `/roms/...`) work as before. The menu also walks through both drives, USB first, in pieces of a few milliseconds while nothing else is going on. That starts after the home screen is up and begins anew at every start, so a game in a folder that never had one is found as well. **Settings → Games → Look for games again** does the same at once and shows how far it is.

Only names and the first bytes of a file are read. `sd:/wiiflow/found.txt` holds the folders that had games, and where a walk was cut short, so that the next start goes on from there. At the next start these folders are compared with a signature at the end of `shelf.txt`, like the usual ones. Another USB drive, known by its serial number, starts with no folders.

What counts as a game:

- Wii: `.wbfs` and `.iso`. GameCube: `.iso`, `.gcm`, `.ciso` and `.cso`. The start of the file decides which one it is, so a film in `.iso` isn't listed. The name comes from the file or its folder, and from the disc if it is only an ID.
- NES, SNES, N64, Game Boy, Color and Advance: the usual endings, also in a `.zip`.
- The second disc of a GameCube game is an entry of its own, "(Disc 2)", unless the two are called `game.iso` and `disc2.iso`, which Nintendont changes by itself.
- A second copy of a game is hidden while the first is there.

Limits: the drives have to be FAT32 or exFAT. Wii games can't start from exFAT. 3,000 entries, 96 folders besides the usual ones, 12 folders deep. Folders of the system, of saves and of the menu itself are left out. `.7z`, `.rvz` and Wii games in `.ciso` aren't read.

Files: `find.c` (the walk), `shelffix.c` (what is a game, and the new list), `shelf.c`, all in `nintendont/start-menu.patch`; `menu_homescreen.cpp` in `menu/afterglow-menu.patch` keeps what was found when the games program writes the list.

`tests/find/run.py` runs that code on made-up drives on a computer. It takes the Nintendont sources with `start-menu.patch` applied:

    python3 tests/find/run.py path/to/Nintendont
