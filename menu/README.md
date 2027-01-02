# The games program

It makes the games list, and handles game options, settings, discs and the start of Wii games. `afterglow-menu.patch` applies to WiiFlow Lite at commit `69c0d4d61984f4ed6fca51b4520320cadfac960d`:

    git clone https://github.com/Fledge68/WiiFlow_Lite && cd WiiFlow_Lite
    git checkout 69c0d4d61984f4ed6fca51b4520320cadfac960d
    git apply ../afterglow-menu.patch
    cp ../images/*.png data/images/
    mkdir -p data/effects && cp ../effects/* data/effects/

Then build WiiFlow Lite as its own notes say. The commands assume that the clone is inside this folder.

`resources/wiiflow_game_booter/` starts the Wii games and holds Afterglow's menu for the HOME button in them. Its result goes to `/apps/wiiflow/bins/ext_booter.bin`.

**Restart** in that menu can't leave word in memory: the Wii clears it when it starts the menu again. What lasts is the file in which the game itself notes how it was left (`state.dat` in the Wii's internal memory). At each start this program puts the game's path and a number from 64 to 127 on the card (`/wiiflow/wii_again.txt`). Restart lets the game leave with that number in place of 0, and the start menu (`loader/source/again.c`) starts the game again when both agree. It only reads the file; the Wii Menu takes such a number for 0. Every start gets another number, so switching the Wii off doesn't lead to a restart later. With the whole internal memory redirected to the SD card or USB drive (full NAND emulation) the game's note goes there, and Restart opens Afterglow. `tests/cores/restart.py` covers it.

**The background behind a cover that waits** goes on moving until a Wii game has the screen. Three programs take turns there: the start menu, this one and the Wii game starter. Each draws the sky itself with the graphics chip, in a thread of its own (`waitsky.c` and `waitsky.h`, which `start-menu.patch` adds to `loader/`). The start menu keeps what is in front of the sky as two pictures, its colors and how much of the sky shows through. They stay in MEM2 from `0x90A00000`, 3.2 MB, with the time of the sky and the two pictures for the TV. This program leaves that part out of its heap. The last picture stands still for a moment while one program ends and the next begins. A game that loads something into that part gets a black screen first. Games with an old way of starting, and discs, don't have it. To build this program by hand, copy both files and `sky.h`, `calm.h` and `pipes.h` from there into `source/menu/`, and `waitsky.*`, `sky.h` and `waitdots.h` into the starter's `source/`, as `nintendont/build-menu.sh` does.

On the card this program is `/apps/wiiflow/games.dol`, and the start menu from `nintendont/` is `/apps/wiiflow/boot.dol`.
