# Slippi Online

Online Melee from the games list. It comes right after Melee as soon as an original Melee (NTSC, `GALE01`) is on the SD card or the USB drive.

It is a program of its own, `/apps/wiiflow/bins/slippi-online.dol`, made from [SlippWii](https://github.com/2gifts/SlippWii) 1.9.1, an unofficial Slippi client for the Wii. Melee without Slippi Online uses none of it and plays as before. Neither SlippWii nor Afterglow is made or endorsed by Project Slippi.

**State:** built and tested on a computer only. It has not been on a real Wii.

## What it needs

- A USB LAN adapter and a cable. Nintendo's RVL-015 works by itself. Apple's A1277 needs the one-time change that SlippWii's notes describe. It doesn't use Wi-Fi.
- Melee NTSC 1.02, your own copy.
- Your own Slippi account, signed in once, see below.

The first start loads about 2 MB of Slippi's own files from SlippWii's release on GitHub, checks them against fixed checksums, and puts them in `/afterglow/slippwii/`. They aren't in this repository or in Afterglow's updates. Without them it offers to start without online play.

## Signing in

On the Wii, press X on Slippi Online (1 on a Wii Remote). The first line is **Account**: choose **Sign in** and press A. On a PC in the same network, the Afterglow installer's "Sign in on my Wii" (under "What you need", "Slippi Online") takes the login that the Slippi Launcher has there, or opens Slippi's own sign-in page. The TV shows six digits, which you type on the PC. The login comes encrypted, and the PC sends it only if the digits are right. Another account that was signed in before stays in the list of accounts.

By hand: copy the Slippi Launcher's `user.json` to `/slippwii/user.json` on the SD card. **That file works like a password.** Don't send it to anyone.

To sign out: **Account**, **Switch or sign out**, then X. The login stays saved on the card, so that several people can switch. Y there deletes an account's login from the card. Do that before the card or the Wii goes to somebody else.

## Using it

- A starts Melee straight away. X on it (1 on a Wii Remote) opens its settings. **Switch or sign out** there opens SlippWii's own page for the accounts, and B goes on to its menu.
- To leave, tap the console's power button. That ends the match, and the console restarts into Afterglow.
- A Wii with the separate SlippWii app keeps its entry, its picture and its settings. The entry then starts the program above. The app itself isn't changed and can stay.
- Accounts, codes and logs stay in `/slippwii`, the settings in `/slippwii_nincfg.bin`, as in SlippWii. Replays are off at first. When on, they go in the folder `Slippi` on the drive that the game is not on.

New versions come with Afterglow's updates, not from SlippWii's updater. When Slippi stops accepting the version in here, online play waits for an Afterglow update.

## For developers

`nintendont/slippi-online/slippi-online.patch` holds the changes, and the last part of `nintendont/build-menu.sh` builds them. The menu's side is `addOnline()` in `loader/source/shelf.c` of `start-menu.patch`. The menu starts the program with `afterglow=<Melee's path>`, with `accounts` for the page with the accounts, or with `menu` for its own menu.

Signing in is `pages/up_signin.c`, and `up_signin.h` describes what a PC has to send to port 4500 while that page is open. `tests/signin/run.py` runs it against a PC's side in Python, with made-up logins.

The entry is made each time the list is read and never saved in `shelf.txt`, so an older Afterglow finds its own list there after an undo. `tests/find/run.py` checks that.

To move to a newer SlippWii: change the commit in `build-menu.sh`, make the patch fit, and change the address, size, SHA-256 and `SLIPPWII_MANIFEST_CRC` of the release in the patch together.
