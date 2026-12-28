# Afterglow updates

A Wii with Afterglow 23 or newer loads its updates from here: Settings, Updates, "Get an update from GitHub". `afterglow.txt` is the signed list, and the Wii checks the signature and every file before it changes anything.

**Update 28** (folder `28`):

- Missing covers load by themselves while Games is open and Wi-Fi is set up. They come from [GameTDB](https://www.gametdb.com) for Wii and GameCube games, and from [libretro-thumbnails](https://github.com/libretro-thumbnails) for older ones. Settings, Covers turns that off.
- "Create a Mii" has its own cover.

Also in it, from updates 26 and 27:

- Wii Remotes switch off when the Wii is turned off in Afterglow.
- All of Melee's settings are in one place: press X on Melee in Games.
- A flash for L-cancels in Melee, white when one worked and red when it was missed. It is off until you turn it on.
- X on Slippi Online opens its settings.

It has only been tested in an emulator, **not on a real Wii**. Melee can't run in that emulator, and update 26 changed the program that starts it, so **Melee's start and the L-cancel flash are untested**. "Remote order" in the HOME menu of Wii games is untested on a real Wii too, so save your game before you try it. "Undo the last change" brings the version from before back.

The flash is based on "Flash Red on Failed L-Cancel" by Achilles1515 and Fizzi, from [slippi-ssbm-asm](https://github.com/project-slippi/slippi-ssbm-asm).

The folder `covers` holds only names of pictures, no box art. The Wii looks up there which picture belongs to a game.

The source code is on the branch `main`. Update 28 was built from commit [`9ecc708`](https://github.com/AlexGosse/Afterglow/tree/9ecc708799faa69ad4e4f0130c7c8a9834035e48). Licenses are in [LICENSES.md](https://github.com/AlexGosse/Afterglow/blob/9ecc708799faa69ad4e4f0130c7c8a9834035e48/LICENSES.md).

This is a fan project, not affiliated with or endorsed by Nintendo or Project Slippi.
