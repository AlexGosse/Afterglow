# Wii Menu with GameCube controller support

Build with `build.sh`, put `out/boot.dol` and `meta.xml` in `apps/wiimenu-gc` on the SD card, and start it from the Homebrew Channel (it needs full hardware access, given by `ahb_access` in meta.xml).

- First start: shows the menu version, whether Priiloader is installed, and whether the menu is supported. A or RESET starts it, B goes back.
- Later starts go straight to the menu. Delete `ready.txt` to see the details again. `report.txt` holds the last result.
- Supports menu 4.3U, 4.3E, 4.3J, and altered 4.3U menus whose needed parts are untouched. Any other menu is left alone.
- It opens internal memory only for reading. The change lasts until the next restart, or until a game or channel is started.

Tested in Dolphin with 4.3U: start, channel screen, stick, D-pad, A, HOME. Not testable there: switching to the menu's own IOS with hardware access and ES_Identify. Those need the real Wii.

The main program and loader are GPL version 2, with start-up code from Priiloader by DacoTaco. The add-on is by Zeldocto (gc-wiimenu-cursor, MIT License).
