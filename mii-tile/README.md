# Create a Mii

A tile for the games list that opens the Mii Channel already installed on the Wii. It writes nothing and contains nothing from the channel. Leaving the channel ends in the Wii Menu.

`main.c` is one program for libogc. Compile it like the pages in `pages/` (`ai-helper/build.py` shows how) and link with `-lwiiuse -lbte -logc -lm`. On the card it goes in `/menu_apps/Create a Mii/boot.dol`.

It has not been tried with a real Mii Channel yet.
