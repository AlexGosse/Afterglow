# Power-on screen

Replaces BootMii's `/bootmii/ppcboot.elf`. It only reads the SD card, and never writes to the card or to the Wii's internal memory. Controls: a GameCube controller, or POWER to step and RESET to select.

Build with `make`, which makes `menu.elf`. Keep the original `ppcboot.elf` on the card as `/bootmii/ppcorig.elf`: the Tools tile opens it. Try `menu.elf` from BootMii's SD browser before replacing anything.

Optional `/bootmii/games.cfg`:

    homebrew=LULZ
    games=DWFA
    autostart=5

Channel IDs are four characters or eight hex digits. `autostart` starts Games after that many half seconds (1 to 60) unless a button is pressed. It is off by default. The Afterglow menu lowers 2 to 9 to 1 once, because nothing loads during that time. A value you set afterwards stays.

While it counts, the screen stays black: the menu's opening is the only loading picture. Tap a button repeatedly while the Wii starts to get the full screen. Versions built before Update 51 showed the name and a circle and counted whole seconds. The menu changes exactly those bytes in an installed `ppcboot.elf` of the two known older builds (`quietPowerOn()` in `back.c`), once, and leaves any other program alone. Undoing a menu update does not bring the circle back.

## Switching startup in Afterglow

First check that you can launch Afterglow manually from the Homebrew Channel. Keep a copy of the SD card's bootmii folder on your computer. The switch is under **Settings → Startup → Open Afterglow**. Review with A, then confirm with A or cancel with B. Keep the Wii on and the SD card inserted until the operation finishes.

Off activates a checked copy of the original `ppcorig.elf` and parks Afterglow as `agmenu.elf`. Your previous BootMii configuration decides what opens. To turn it back on, launch Afterglow manually and use the same switch. On parks the original's copy as `agstock.elf` and reactivates Afterglow. The backup, BootMii settings, Priiloader and internal storage stay untouched. GameCube games that return by restarting the Wii also follow the selected startup.

Unavailable means the program could not identify this layout, the backup is missing or a parking file conflicts. No change is made. The switch checks ELF structure and identifying strings. These checks cannot authenticate a backup. A power loss between SD-card renames may leave the active slot empty. If Afterglow shows Recover, review and confirm to restore the original. Otherwise restore the saved bootmii folder from your computer. Undoing a menu update does not undo startup changes.
