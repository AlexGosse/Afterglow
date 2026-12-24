# Power-on screen

Replaces BootMii's `/bootmii/ppcboot.elf`. It only reads the SD card, and never writes to the card or to the Wii's internal memory. Controls: a GameCube controller, or POWER to step and RESET to select.

Build with `make`, which makes `menu.elf`. Keep the original `ppcboot.elf` on the card as `/bootmii/ppcorig.elf`: the Tools tile opens it. Try `menu.elf` from BootMii's SD browser before replacing anything.

Optional `/bootmii/games.cfg`:

    homebrew=LULZ
    games=DWFA
    autostart=5

Channel IDs are four characters or eight hex digits. `autostart` starts Games after that many seconds (1 to 60) unless a button is pressed. It is off by default.
