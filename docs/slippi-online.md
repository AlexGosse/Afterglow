# Slippi Online

Online Melee from the games list. It comes right after Melee as soon as an original Melee (NTSC, `GALE01`) is on the SD card or the USB drive.

It is a program of its own, `/apps/wiiflow/bins/slippi-online.dol`, made from [SlippWii](https://github.com/2gifts/SlippWii) 1.9.1, an unofficial Slippi client for the Wii. Melee without Slippi Online uses none of it and plays as before. Neither SlippWii nor Afterglow is made or endorsed by Project Slippi.

**State:** built and tested on a computer only. It has not been on a real Wii.

## What it needs

- A USB LAN adapter and a cable. Nintendo's RVL-015 works by itself. Apple's A1277 needs the one-time change that SlippWii's notes describe. It doesn't use Wi-Fi.
- Melee NTSC 1.02, your own copy.
- Your own Slippi account. Sign in once on a computer in the Slippi Launcher, and copy the `user.json` it makes to `/slippwii/user.json` on the SD card. **That file works like a password.** Don't send it to anyone.

The first start loads about 2 MB of Slippi's own files from SlippWii's release on GitHub, checks them against fixed checksums, and puts them in `/afterglow/slippwii/`. They aren't in this repository or in Afterglow's updates. Without them it offers to start without online play.

## Using it

- A starts Melee straight away. X on it (1 on a Wii Remote) opens its settings. **Accounts and more** there opens SlippWii's own menu, with the accounts.
- To leave, tap the console's power button. That ends the match, and the console restarts into Afterglow.
- A Wii with the separate SlippWii app keeps its entry, its picture and its settings. The entry then starts the program above. The app itself isn't changed and can stay.
- Accounts, codes and logs stay in `/slippwii`, the settings in `/slippwii_nincfg.bin`, as in SlippWii. Replays are off at first. When on, they go in the folder `Slippi` on the drive that the game is not on.

New versions come with Afterglow's updates, not from SlippWii's updater. When Slippi stops accepting the version in here, online play waits for an Afterglow update.

## For developers

`nintendont/slippi-online/slippi-online.patch` holds the changes, and the last part of `nintendont/build-menu.sh` builds them. The menu's side is `addOnline()` in `loader/source/shelf.c` of `start-menu.patch`. The menu starts the program with `afterglow=<Melee's path>`, or with `menu` for its own menu.

The entry is made each time the list is read and never saved in `shelf.txt`, so an older Afterglow finds its own list there after an undo. `tests/find/run.py` checks that.

To move to a newer SlippWii: change the commit in `build-menu.sh`, make the patch fit, and change the address, size, SHA-256 and `SLIPPWII_MANIFEST_CRC` of the release in the patch together.
