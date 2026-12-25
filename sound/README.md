# Music and sound effects

The music is original. `files/music.agband` holds single recorded notes and the score, and `source/agband.c` plays it on the Wii. It has four rounds of about two minutes. `files/intro.agband` is the opening, and the six `.agsnd` files are the effects.

- On the card the music is `/wiiflow/sounds/music.agband`.
- `source/score.py` has every note, and `source/intro.py` those of the opening.
- `source/bank.py` makes the files. It needs FluidSynth and the MuseScore_General soundfont (Debian package `musescore-general-soundfont`), which isn't included here.
- `source/agsound.c` and `agsound.h` are what a program calls. Link with `-lm`.

The recorded notes come from MuseScore_General, under the MIT License. See `instruments-license.txt`, and keep it with the files.
