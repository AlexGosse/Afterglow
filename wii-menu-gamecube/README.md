# Wii Menu with GameCube controller support

Starts the original Wii Menu so that a GameCube controller works in it. The controller takes the first player that has no Wii Remote, so both can be used. It opens internal memory only for reading, and the change lasts until the next restart, or until a game or channel is started.

- Supports menu 4.3U, 4.3E, 4.3J, and altered 4.3U menus whose needed parts are untouched. Any other menu is left alone.
- Build with `build.sh`, then put `out/boot.dol` and `meta.xml` in a folder in `/apps` on the card. It needs full hardware access, which `ahb_access` in meta.xml gives.
- `addon/` is the changed source of the add-on. Its `tools/build.py`, then `scripts/mkini.py` and `scripts/gen.py`, make `source/patches_gen.h`. `gen.py` needs a copy of the menu program from your own Wii, which isn't included.

The main program and loader are GPL version 2, with start-up code from Priiloader by DacoTaco. The add-on is based on gc-wiimenu-cursor by Zeldocto (MIT License).
