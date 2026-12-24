# The main menu

`afterglow-menu.patch` applies to WiiFlow Lite at commit `69c0d4d61984f4ed6fca51b4520320cadfac960d`:

    git clone https://github.com/Fledge68/WiiFlow_Lite && cd WiiFlow_Lite
    git checkout 69c0d4d61984f4ed6fca51b4520320cadfac960d
    git apply ../afterglow-menu.patch
    cp ../images/*.png data/images/

Then build WiiFlow Lite as its own notes say. The commands assume that the clone is inside this folder.

New files: `source/menu/home.cpp` draws the screens and reads the controllers, `menu_homescreen.cpp` loads the list and starts what was picked, `wifi_signal.cpp` reads the signal strength, and `boot_times.cpp` logs start-up times.
