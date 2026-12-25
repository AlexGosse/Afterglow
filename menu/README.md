# The games program

It makes the games list, and handles game options, settings, discs and the start of Wii games. `afterglow-menu.patch` applies to WiiFlow Lite at commit `69c0d4d61984f4ed6fca51b4520320cadfac960d`:

    git clone https://github.com/Fledge68/WiiFlow_Lite && cd WiiFlow_Lite
    git checkout 69c0d4d61984f4ed6fca51b4520320cadfac960d
    git apply ../afterglow-menu.patch
    cp ../images/*.png data/images/
    mkdir -p data/effects && cp ../effects/* data/effects/

Then build WiiFlow Lite as its own notes say. The commands assume that the clone is inside this folder.

On the card this program is `/apps/wiiflow/games.dol`, and the start menu from `nintendont/` is `/apps/wiiflow/boot.dol`.
