#!/bin/sh
# Draws the home screen pictures into out/. Needs Python with Pillow and NumPy.
set -e
cd "$(dirname "$0")"; mkdir -p out
A="../power-on/art.py ../power-on/Outfit.ttf"
python3 art_home.py $A out out/home_art.h   # letters, glow, shadow
python3 art_logo.py $A out                  # name for the loading screen
rm out/home_*.png out/shelf_bg.png
python3 home_art.py $A out out/home_art.h   # home screen and screen saver logo
