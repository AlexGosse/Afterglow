# Afterglow updates

A Wii with Afterglow 23 or newer loads its updates from here: Settings, Updates, "Get an update from GitHub". `afterglow.txt` is the signed list, and the Wii checks the signature and every file before it changes anything.

**Update 26** (folder `26`):

- All of Melee's settings are in one place: press X on Melee in Games. The tile in Settings and the "Melee Settings" entry are gone.
- New for Melee: a flash for L-cancels, white when one worked and red when it was missed. It is off until you turn it on.
- X on Slippi Online opens its settings.

It has only been tested in an emulator, **not on a real Wii**. Melee can't run in that emulator, and this update changes the program that starts it, so **Melee's start and the L-cancel flash are untested**. "Remote order" in the HOME menu of Wii games is untested on a real Wii too, so save your game before you try it. "Undo the last change" brings the version from before back.

The flash is based on "Flash Red on Failed L-Cancel" by Achilles1515 and Fizzi, from [slippi-ssbm-asm](https://github.com/project-slippi/slippi-ssbm-asm).

The source code is on the branch `main`. Update 26 was built from commit [`0089ba9`](https://github.com/AlexGosse/Afterglow/tree/0089ba9c4a61491d6aa4df3b64c844f73bec8396). Licenses are in [LICENSES.md](https://github.com/AlexGosse/Afterglow/blob/0089ba9c4a61491d6aa4df3b64c844f73bec8396/LICENSES.md).

This is a fan project, not affiliated with or endorsed by Nintendo or Project Slippi.
