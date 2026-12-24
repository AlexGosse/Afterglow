#!/bin/sh
# Draws the home screen pictures into out/. Needs Python with Pillow and NumPy.
set -e
cd "$(dirname "$0")"; mkdir -p out
for s in art_home art_home3 art_home4; do python3 $s.py ../power-on/art.py ../power-on/Outfit.ttf out out/home_art.h; done
python3 art_logo.py ../power-on/art.py ../power-on/Outfit.ttf out
